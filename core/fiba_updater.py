"""
Fiba Tracker - Fiba Updater

Real-time fiba processing for streaming candles.
Unified logic for both historical and real-time processing.
Handles DB persistence for fiba state changes.
"""

import time
from collections import deque
from typing import Optional
import logging

from models.ticker_dynamic import TickerDynamic
from models.fiba import Fiba, generate_fiba_id
from models.candle import Candle
from models.enums import Direction, FibaStatus, ExitReason, BadPattern, TickerStatus
from database.db_manager import DBManager
from models.ticker_info import TickerInfo
from utils.time_utils import format_bar_time


class FibaUpdater:
    """
    Unified fiba processing (works for both historical and real-time)
    Processes one candle at a time and saves significant changes to DB
    """

    def __init__(
        self,
        logger: logging.Logger,
        db_manager: DBManager,
        detailed_logging: bool = False,
        min_percentage_for_active: float = 10.0,
        min_bars_for_active: int = 2,
        forming_level: int = 500,
        bad_begin_level: int = 400,
        bad_begin_multiplier: float = 2.0,
        bad_pump_multiplier: float = 2.5,
        max_bars_in_fiba: int = 300,
        max_bars_since_extremum: int = 200
    ):
        """
        Initialize FibaUpdater

        Args:
            logger: Ticker-specific logger
            db_manager: Database manager for persistence
            min_percentage_for_active: Minimum % move for FORMING → ACTIVE
            min_bars_for_active: Minimum bars for ACTIVE status
            forming_level: Fibonacci level for forming checks (500 = 50%)
            bad_begin_level: Level for bad begin filter (400 = 40%)
            bad_begin_multiplier: Multiplier for bad begin detection
            bad_pump_multiplier: Multiplier for pump detection
            max_bars_in_fiba: Maximum bars before ACTIVE timeout
            max_bars_since_extremum: Maximum bars without extremum update
        """
        self.logger = logger
        self.db_manager = db_manager
        self.detailed_logging = detailed_logging
        self.min_percentage_for_active = min_percentage_for_active
        self.min_bars_for_active = min_bars_for_active
        self.forming_level = forming_level
        self.bad_begin_level = bad_begin_level
        self.bad_begin_multiplier = bad_begin_multiplier
        self.bad_pump_multiplier = bad_pump_multiplier
        self.max_bars_in_fiba = max_bars_in_fiba
        self.max_bars_since_extremum = max_bars_since_extremum

    # =========================================================================
    # PUBLIC API
    # =========================================================================

    async def process_candle(
        self,
        ticker_dynamic: TickerDynamic,
        candle: Candle,
        ticker_info: 'TickerInfo'
    ) -> TickerDynamic:
        """
        Process one candle and update ticker state

        Works for both historical (RECOVERING) and real-time (STREAMING).
        Saves significant changes to database.

        Args:
            ticker_dynamic: Current ticker state
            candle: Candle to process

        Returns:
            Updated TickerDynamic
        """
        # Determine if we should use current time for extremum updates
        # STREAMING mode = use current time (real-time updates)
        # RECOVERING mode = use candle timestamp (historical data)
        use_current_time = (ticker_dynamic.status == TickerStatus.STREAMING)

        # Get last candle timestamp for is_new_candle detection
        last_candle_ts = ticker_dynamic.get_last_candle_timestamp()

        # Add or update candle in history
        ticker_dynamic.add_or_update_candle(candle)

        # Detailed logging (if enabled)
        if self.detailed_logging:
            self._log_candle_processing(
                candle=candle,
                long_fiba=ticker_dynamic.long_fiba,
                short_fiba=ticker_dynamic.short_fiba,
                price_precision=ticker_info.price_precision
            )

        # Process LONG direction
        new_long_fiba = await self._process_direction(
            fiba=ticker_dynamic.long_fiba,
            candle=candle,
            last_candle_ts=last_candle_ts,
            recent_candles=ticker_dynamic.recent_candles,
            direction=Direction.LONG,
            symbol=ticker_dynamic.symbol,
            ticker_status=ticker_dynamic.status,
            price_precision=ticker_info.price_precision,
            use_current_time=use_current_time
        )

        # Only update if fiba was returned (not None)
        if new_long_fiba is not None:
            ticker_dynamic.long_fiba = new_long_fiba

        # Process SHORT direction
        new_short_fiba = await self._process_direction(
            fiba=ticker_dynamic.short_fiba,
            candle=candle,
            last_candle_ts=last_candle_ts,
            recent_candles=ticker_dynamic.recent_candles,
            direction=Direction.SHORT,
            symbol=ticker_dynamic.symbol,
            ticker_status=ticker_dynamic.status,
            price_precision=ticker_info.price_precision,
            use_current_time=use_current_time
        )

        # Only update if fiba was returned
        if new_short_fiba is not None:
            ticker_dynamic.short_fiba = new_short_fiba

        # Update timestamp
        ticker_dynamic.update_timestamp()

        return ticker_dynamic

    # =========================================================================
    # DIRECTION PROCESSING
    # =========================================================================

    async def _process_direction(
        self,
        fiba: Fiba,
        candle: Candle,
        last_candle_ts: int,
        recent_candles: deque,
        direction: Direction,
        symbol: str,
        ticker_status: TickerStatus,
        price_precision: int,
        use_current_time: bool = False
    ) -> Optional[Fiba]:
        """
        Process one direction (LONG or SHORT)

        Order of operations:
        1. UPDATE extremum (always first!)
        2. UPDATE current_lvl and lowest_lvl
        3. CHECK forming_reset (with updated extremum, bars >= 2)
        4. CHECK timeout/consolidation (ACTIVE only)
        5. INCREMENT bars (if new candle)
        6. CHECK bad_patterns (if bad_pattern == NONE)
        7. CHECK forming_to_active (if FORMING and bars >= 2)
        8. CHECK level_500 (if ACTIVE)
        9. SAVE TO DB if needs_save

        Args:
            fiba: Current fiba for this direction
            candle: Current candle
            last_candle_ts: Timestamp of last candle from ticker_dynamic
            recent_candles: Recent candles history
            direction: LONG or SHORT
            symbol: Trading pair

        Returns:
            Updated or new Fiba, or None if candle should be skipped
        """
        # Check if fiba needs to be created (shouldn't happen in normal flow)
        if fiba is None:
            self.logger.warning(f"{symbol} {direction.value}: Creating fiba from None state")
            return self._create_new_fiba(candle, direction, symbol)

        # Detect if this is a new candle
        is_new_candle = (candle.timestamp != last_candle_ts)

        # Track if we need to save to DB
        needs_save = False
        old_status = fiba.status
        extremum_updated = False

        # =====================================================================
        # 1. CHECK FORMING RESET
        # =====================================================================

        if fiba.status == FibaStatus.FORMING:
            forming_level_price = fiba.level_to_price(self.forming_level)
            is_recovering = (ticker_status == TickerStatus.RECOVERING)
            should_reset = False

            # Never check on first bar
            is_first_bar = (fiba.start_time == candle.timestamp)
            should_check = not is_first_bar and (is_recovering or fiba.bars_count >= 2)

            if should_check:
                if direction == Direction.LONG:
                    if is_recovering:
                        should_reset = candle.low <= forming_level_price
                    else:
                        should_reset = candle.close <= forming_level_price
                else:  # SHORT
                    if is_recovering:
                        should_reset = candle.high >= forming_level_price
                    else:
                        should_reset = candle.close >= forming_level_price

            if should_reset:
                self.logger.info(
                    f"{symbol} {direction.value} [{fiba.fiba_id}]: "
                    f"FORMING reset (forming_level broken at {candle.timestamp})"
                )

                # No need to close FORMING fiba (not saved to DB)
                return self._create_new_fiba(candle, direction, symbol)

        # =====================================================================
        # 2. UPDATE EXTREMUM
        # =====================================================================

        if direction == Direction.LONG:
            # Update start_price (once)
            if fiba.start_price == 0:
                fiba.start_price = candle.low

            # Update extremum
            if candle.high > fiba.extremum_price:
                fiba.extremum_price = candle.high
                fiba.extremum_time = (
                    int(time.time() * 1000) if use_current_time
                    else candle.timestamp
                )
                fiba.bars_since_extremum = 0
                extremum_updated = True

                if self.detailed_logging:
                    self.logger.debug(
                        f"{direction.value} [{fiba.fiba_id}]: "
                        f"Extremum updated to {round(fiba.extremum_price, price_precision)}, "
                        f"bars={fiba.bars_count}"
                    )
            else:
                if is_new_candle:
                    fiba.bars_since_extremum += 1

        else:  # SHORT
            # Update start_price (once)
            if fiba.start_price == 0:
                fiba.start_price = candle.high

            # Update extremum
            if fiba.extremum_price == 0 or candle.low < fiba.extremum_price:
                fiba.extremum_price = candle.low
                fiba.extremum_time = (
                    int(time.time() * 1000) if use_current_time
                    else candle.timestamp
                )
                fiba.bars_since_extremum = 0
                extremum_updated = True

                if self.detailed_logging:
                    self.logger.debug(
                        f"{direction.value} [{fiba.fiba_id}]: "
                        f"Extremum updated to {round(fiba.extremum_price, price_precision)}, "
                        f"bars={fiba.bars_count}"
                    )
            else:
                if is_new_candle:
                    fiba.bars_since_extremum += 1

        # Update percentage
        self._calculate_percentage(fiba)

        # =====================================================================
        # 3. UPDATE CURRENT_LVL AND LOWEST_LVL
        # =====================================================================

        # Calculate current level from close price
        fiba.current_lvl = fiba.price_to_level(candle.close)

        # Update lowest_lvl (maximum current_lvl value = deepest retracement)
        if fiba.current_lvl > fiba.lowest_lvl:
            fiba.lowest_lvl = fiba.current_lvl

            self.logger.debug(
                f"{symbol} {direction.value} [{fiba.fiba_id}]: "
                f"Lowest level updated to {fiba.lowest_lvl} "
                f"(close={round(candle.close, price_precision)})"
            )



        # =====================================================================
        # 4. CHECK ACTIVE TIMEOUT & CONSOLIDATION
        # =====================================================================

        if fiba.status != FibaStatus.FORMING:
            # Check timeout
            if fiba.bars_count >= self.max_bars_in_fiba:
                self.logger.info(
                    f"{symbol} {direction.value} [{fiba.fiba_id}]: "
                    f"ACTIVE timeout ({fiba.bars_count} bars)"
                )

                # Close old fiba
                await self.db_manager.close_fiba(fiba.fiba_id, ExitReason.RESET)

                return self._create_new_fiba(candle, direction, symbol)

            # Check consolidation
            if fiba.bars_since_extremum >= self.max_bars_since_extremum:
                self.logger.info(
                    f"{symbol} {direction.value} [{fiba.fiba_id}]: "
                    f"ACTIVE consolidation ({fiba.bars_since_extremum} bars without extremum update)"
                )

                # Close old fiba
                await self.db_manager.close_fiba(fiba.fiba_id, ExitReason.RESET)

                return self._create_new_fiba(candle, direction, symbol)

        # =====================================================================
        # 5. INCREMENT BARS (only if new candle)
        # =====================================================================

        if is_new_candle:
            fiba.bars_count += 1

        # =====================================================================
        # 6. CHECK BAD PATTERNS (only if bad_pattern == NONE)
        # =====================================================================

        if fiba.bad_pattern == BadPattern.NONE:
            # Check bad_pump (bars == 1)
            if fiba.bars_count == 1:
                if self._check_bad_pump(candle, direction):
                    fiba.bad_pattern = BadPattern.BAD_PUMP
                    self.logger.info(
                        f"{symbol} {direction.value} [{fiba.fiba_id}]: "
                        f"BAD_PUMP pattern detected"
                    )
                elif self._check_bad_reversal(candle, direction):
                    fiba.bad_pattern = BadPattern.BAD_REVERSAL
                    self.logger.info(
                        f"{symbol} {direction.value} [{fiba.fiba_id}]: "
                        f"BAD_REVERSAL pattern detected"
                    )

            # Check bad_begin (bars == 2)
            if fiba.bars_count == 2:
                if self._check_bad_begin(fiba, candle, recent_candles):
                    fiba.bad_pattern = BadPattern.BAD_BEGIN
                    self.logger.info(
                        f"{symbol} {direction.value} [{fiba.fiba_id}]: "
                        f"BAD_BEGIN pattern detected"
                    )

        # =====================================================================
        # 7. CHECK FORMING → ACTIVE TRANSITION
        # =====================================================================

        if fiba.status == FibaStatus.FORMING:
            if (fiba.bars_count >= self.min_bars_for_active and
                fiba.percentage >= self.min_percentage_for_active):

                # Apply bad_pattern to status
                if fiba.bad_pattern == BadPattern.BAD_BEGIN:
                    fiba.status = FibaStatus.BAD_BEGIN
                elif fiba.bad_pattern == BadPattern.BAD_PUMP:
                    fiba.status = FibaStatus.BAD_PUMP
                elif fiba.bad_pattern == BadPattern.BAD_REVERSAL:
                    fiba.status = FibaStatus.BAD_REVERSAL
                else:
                    fiba.status = FibaStatus.ACTIVE

                needs_save = True  # First save when becoming ACTIVE

                self.logger.info(
                    f"{symbol} {direction.value} [{fiba.fiba_id}]: "
                    f"FORMING → {fiba.status.value.upper()} "
                    f"(pct={fiba.percentage:.2f}%, bars={fiba.bars_count})"
                )

        # =====================================================================
        # 8. CHECK LEVEL 500 (ACTIVE reset)
        # =====================================================================

        if fiba.status != FibaStatus.FORMING:
            if self._check_level_500_reached(fiba, candle):
                self.logger.info(
                    f"{symbol} {direction.value} [{fiba.fiba_id}]: "
                    f"Level 500 reached, resetting ACTIVE fiba"
                )

                # Close old fiba
                await self.db_manager.close_fiba(fiba.fiba_id, ExitReason.RESET)

                return self._create_new_fiba(candle, direction, symbol)

        # =====================================================================
        # 9. DETERMINE IF WE NEED TO SAVE
        # =====================================================================

        # Mark for save on significant changes (only if NOT FORMING)
        if extremum_updated and fiba.status != FibaStatus.FORMING:
            needs_save = True

        # Status changed - save if NEW status is not FORMING
        if fiba.status != old_status:
            if fiba.status != FibaStatus.FORMING:
                needs_save = True  # Became ACTIVE or BAD_*

        if is_new_candle and fiba.status != FibaStatus.FORMING:
            needs_save = True  # Save on every new bar for ACTIVE fibas

        # =====================================================================
        # 10. SAVE TO DB IF NEEDED
        # =====================================================================

        if needs_save and fiba.should_save_to_db():
            fiba.updated_at = int(time.time() * 1000)
            await self.db_manager.save_fiba(fiba)

            self.logger.debug(
                f"{symbol} {direction.value} [{fiba.fiba_id}]: "
                f"Saved to DB (status={fiba.status.value}, pct={fiba.percentage:.2f}%, "
                f"bars={fiba.bars_count}, current_lvl={fiba.current_lvl}, "
                f"lowest_lvl={fiba.lowest_lvl})"
            )

        return fiba

    # =========================================================================
    # FIBA CREATION
    # =========================================================================

    def _create_new_fiba(
        self,
        candle: Candle,
        direction: Direction,
        symbol: str
    ) -> Optional[Fiba]:
        """
        Create new FORMING fiba from candle

        Args:
            candle: First candle of new fiba
            direction: LONG or SHORT
            symbol: Trading pair

        Returns:
            New Fiba in FORMING status, or None if candle should be skipped
        """
        fiba_id = generate_fiba_id(symbol, direction, candle.timestamp)
        current_time = int(time.time() * 1000)

        if direction == Direction.LONG:
            start_price = candle.low
            extremum_price = candle.high
        else:  # SHORT
            start_price = candle.high
            extremum_price = candle.low

        if self.detailed_logging:
            self.logger.info(
                f"DEBUG: Creating new {direction.value} fiba from candle {candle.timestamp}: "
                f"start={start_price:.5f}, extremum={extremum_price:.5f}"
            )

        # Calculate percentage immediately
        if start_price > 0:
            percentage = abs(extremum_price - start_price) / start_price * 100
        else:
            percentage = 0.0

        fiba = Fiba(
            fiba_id=fiba_id,
            symbol=symbol,
            direction=direction,
            status=FibaStatus.FORMING,
            bad_pattern=BadPattern.NONE,  # Always clean start
            start_price=start_price,
            extremum_price=extremum_price,
            percentage=percentage,
            start_time=candle.timestamp,
            extremum_time=candle.timestamp,
            bars_count=1,
            bars_since_extremum=0,
            created_at=current_time,
            updated_at=current_time
        )

        self.logger.debug(
            f"{symbol} {direction.value} [{fiba.fiba_id}]: Created new FORMING fiba "
            f"at {candle.timestamp}, start={start_price:.5f}, extremum={extremum_price:.5f}, "
            f"pct={percentage:.2f}%"
        )

        return fiba

    # =========================================================================
    # PRICE CALCULATIONS
    # =========================================================================

    def _calculate_percentage(self, fiba: Fiba):
        """Calculate percentage move from start to extremum"""
        if fiba.start_price == 0:
            fiba.percentage = 0.0
            return

        price_diff = abs(fiba.extremum_price - fiba.start_price)
        fiba.percentage = (price_diff / fiba.start_price) * 100

    # =========================================================================
    # CHECKS
    # =========================================================================

    def _check_bad_begin(
        self,
        fiba: Fiba,
        candle: Candle,
        recent_candles: deque
    ) -> bool:
        """
        Check bad begin condition (second candle reverses)

        Checked only at bars_count == 2.

        Conditions:
        - First candle created move >= min_pct * bad_begin_multiplier
        - Second candle is reversal
        - Second candle breaks bad_begin_level
        """
        if fiba.bars_count != 2:
            return False

        # Check if first candle created enough movement
        threshold = self.min_percentage_for_active * self.bad_begin_multiplier
        if fiba.percentage < threshold:
            return False

        # Get bad_begin_level price
        bad_begin_price = fiba.level_to_price(self.bad_begin_level)

        # Check reversal and level break
        if fiba.direction == Direction.LONG:
            # LONG: bearish candle breaks bad_begin_level
            is_reversal = not candle.is_bullish
            breaks_level = candle.close < bad_begin_price
            return is_reversal and breaks_level
        else:  # SHORT
            # SHORT: bullish candle breaks bad_begin_level
            is_reversal = candle.is_bullish
            breaks_level = candle.close > bad_begin_price
            return is_reversal and breaks_level

    def _check_bad_pump(self, candle: Candle, direction: Direction) -> bool:
        """
        Check if candle is a pump (single candle too large against direction)

        Conditions:
        - Candle range >= min_pct * bad_pump_multiplier
        - Candle closes against direction
        """
        candle_range = abs(candle.high - candle.low)
        candle_range_pct = (candle_range / candle.low) * 100

        threshold = self.min_percentage_for_active * self.bad_pump_multiplier

        if candle_range_pct < threshold:
            return False

        # Check direction
        if direction == Direction.LONG:
            # LONG: skip bearish pumps
            return not candle.is_bullish
        else:  # SHORT
            # SHORT: skip bullish pumps
            return candle.is_bullish

    def _check_bad_reversal(self, candle: Candle, direction: Direction) -> bool:
        """
        Check if first candle has bad reversal (large candle with reversal close)

        Conditions:
        - Candle range >= min_pct * bad_begin_multiplier
        - Close is below forming_level (for LONG) or above (for SHORT)
        """
        candle_range = abs(candle.high - candle.low)
        candle_range_pct = (candle_range / candle.low) * 100

        threshold = self.min_percentage_for_active * self.bad_begin_multiplier

        if candle_range_pct < threshold:
            return False

        # Calculate forming_level for this potential fiba
        if direction == Direction.LONG:
            start_price = candle.low
            extremum_price = candle.high
            forming_level_price = extremum_price - (extremum_price - start_price) * (self.forming_level / 1000)

            # Check: bullish candle but close below forming_level
            return candle.is_bullish and candle.close < forming_level_price
        else:  # SHORT
            start_price = candle.high
            extremum_price = candle.low
            forming_level_price = extremum_price + (start_price - extremum_price) * (self.forming_level / 1000)

            # Check: bearish candle but close above forming_level
            return not candle.is_bullish and candle.close > forming_level_price

    def _check_level_500_reached(self, fiba: Fiba, candle: Candle) -> bool:
        """
        Check if price has reached level 500 (50% retracement)

        This triggers ACTIVE fiba reset.

        Conditions:
        - status != FORMING
        - Price reaches or crosses level 500
        """
        if fiba.status == FibaStatus.FORMING:
            return False

        level_500_price = fiba.level_to_price(self.forming_level)

        if fiba.direction == Direction.LONG:
            # LONG: check if price dropped to level 500
            return candle.low <= level_500_price
        else:  # SHORT
            # SHORT: check if price rose to level 500
            return candle.high >= level_500_price

    def _log_candle_processing(
            self,
            candle: Candle,
            long_fiba: Fiba,
            short_fiba: Fiba,
            price_precision: int
    ):
        """
        Log detailed candle processing information

        Outputs:
            [BAR 1763024753926 / 15 ноя 15:00] Processing candle:
              O: 154.23  H: 156.87  L: 153.45  C: 155.12
              LONG extremum: 158.90 (bar 1763020000000 / 15 ноя 14:00)
              SHORT extremum: 148.32 (bar 1763016400000 / 15 ноя 13:00)

        Args:
            candle: Current candle being processed
            long_fiba: Current LONG fiba
            short_fiba: Current SHORT fiba
        """
        bar_time = format_bar_time(candle.timestamp)

        log_msg = f"\n[BAR {candle.timestamp} / {bar_time}] Processing candle:\n"
        log_msg += f"  O: {round(candle.open, price_precision)}  H: {round(candle.high, price_precision)}  "
        log_msg += f"L: {round(candle.low, price_precision)}  C: {round(candle.close, price_precision)}\n"

        # LONG extremum
        if long_fiba.extremum_price > 0:
            start_time = format_bar_time(long_fiba.start_time)
            ext_time = format_bar_time(long_fiba.extremum_time)
            lvl500_price = long_fiba.level_to_price(500)
            log_msg += f"  LONG start: {round(long_fiba.start_price, price_precision)} ({start_time}) | "
            log_msg += f"extremum: {round(long_fiba.extremum_price, price_precision)} ({ext_time}) | "
            log_msg += f"bars: {long_fiba.bars_count} | "
            log_msg += f"lvl500: {round(lvl500_price, price_precision)}\n"

        # SHORT extremum
        if short_fiba.extremum_price > 0:
            start_time = format_bar_time(short_fiba.start_time)
            ext_time = format_bar_time(short_fiba.extremum_time)
            lvl500_price = short_fiba.level_to_price(500)
            log_msg += f"  SHORT start: {round(short_fiba.start_price, price_precision)} ({start_time}) | "
            log_msg += f"extremum: {round(short_fiba.extremum_price, price_precision)} ({ext_time}) | "
            log_msg += f"bars: {short_fiba.bars_count} | "
            log_msg += f"lvl500: {round(lvl500_price, price_precision)}"

        self.logger.debug(log_msg)

