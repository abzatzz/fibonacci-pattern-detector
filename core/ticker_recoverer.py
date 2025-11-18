"""
Fiba Tracker - Ticker Recoverer

Recovers ticker state from database and historical data.
Smart recovery strategy:
- If no active fibas in DB → load INITIAL_CANDLES_COUNT
- If active fibas exist → load from earliest fiba start_time (with MAX_RECOVERY_CANDLES limit)
"""

import logging
import time
from collections import deque
from typing import Optional

from models.ticker_info import TickerInfo
from models.ticker_dynamic import TickerDynamic
from models.fiba import Fiba
from models.candle import Candle
from models.enums import Direction, FibaStatus, TickerStatus, BadPattern, ExitReason
from database.db_manager import DBManager
from core.historical_data_loader import HistoricalDataLoader
from core.fiba_updater import FibaUpdater


class TickerRecoverer:
    """
    Recovers ticker state from database and historical candles

    Smart recovery strategy:
    1. Load active fibas from DB
    2. If no fibas → fetch INITIAL_CANDLES_COUNT (200)
    3. If fibas exist → fetch from earliest start_time (limited by MAX_RECOVERY_CANDLES)
    4. Process all candles via FibaUpdater
    5. Return recovered TickerDynamic
    """

    def __init__(
        self,
        db_manager: DBManager,
        historical_loader: HistoricalDataLoader,
        logger: logging.Logger,
        initial_candles_count: int = 200,
        max_recovery_candles: int = 200,
        max_open_fiba_age_candles: int = 900
    ):
        """
        Initialize recoverer

        Args:
            db_manager: Database manager
            historical_loader: Historical data loader
            logger: Logger instance
            initial_candles_count: Candles to load on first start (no fibas in DB)
            max_recovery_candles: Maximum candles to load on recovery
            max_open_fiba_age_candles: Maximum age for open fibas (close if older)
        """
        self.db_manager = db_manager
        self.historical_loader = historical_loader
        self.logger = logger
        self.initial_candles_count = initial_candles_count
        self.max_recovery_candles = max_recovery_candles
        self.max_open_fiba_age_candles = max_open_fiba_age_candles

    async def recover_ticker(
        self,
        ticker_info: TickerInfo,
        ticker_logger: logging.Logger,
        fiba_updater: FibaUpdater  # Pass ticker-specific FibaUpdater
    ) -> TickerDynamic:
        """
        Recover ticker state

        Strategy:
        1. Load active fibas from DB (if exist)
        2. Determine which candles to fetch:
           - No fibas → fetch INITIAL_CANDLES_COUNT (200)
           - Fibas exist → fetch from earliest start_time (limited by MAX_RECOVERY_CANDLES)
        3. Create TickerDynamic with loaded/new fibas
        4. Process all candles via FibaUpdater
        5. Mark as synced

        Args:
            ticker_info: Ticker information
            fiba_updater: Ticker-specific FibaUpdater instance (with ticker logger + db_manager)

        Returns:
            Recovered TickerDynamic
        """
        symbol = ticker_info.symbol

        ticker_logger.info(f"Starting recovery")

        # =====================================================================
        # 1. LOAD LATEST FIBAS FROM DB (OPEN OR CLOSED)
        # =====================================================================

        long_fiba, short_fiba = await self.db_manager.load_latest_fibas(symbol)

        if long_fiba:
            status_str = "open" if long_fiba.end_time is None else f"closed at {long_fiba.end_time}"
            ticker_logger.info(
                f"Loaded LONG fiba from DB: {long_fiba.fiba_id} "
                f"(status={long_fiba.status.value}, {status_str}, bars={long_fiba.bars_count})"
            )

        if short_fiba:
            status_str = "open" if short_fiba.end_time is None else f"closed at {short_fiba.end_time}"
            ticker_logger.info(
                f"Loaded SHORT fiba from DB: {short_fiba.fiba_id} "
                f"(status={short_fiba.status.value}, {status_str}, bars={short_fiba.bars_count})"
            )

        # =====================================================================
        # 2. DETERMINE WHICH CANDLES TO FETCH & GET FIBAS TO CLOSE
        # =====================================================================

        candles, fibas_to_close = await self._fetch_candles_for_recovery(
            symbol,
            long_fiba,
            short_fiba,
            ticker_logger,
        )

        # =====================================================================
        # 2.5. CLOSE OLD OPEN FIBAS (if any)
        # =====================================================================

        for fiba in fibas_to_close:
            ticker_logger.warning(
                f"Closing old {fiba.direction.value} fiba "
                f"{fiba.fiba_id} with TIMEOUT"
            )
            await self.db_manager.close_fiba(
                fiba_id=fiba.fiba_id,
                reason=ExitReason.TIMEOUT
            )

            # Mark as closed so we don't use it in TickerDynamic
            if fiba.direction == Direction.LONG:
                long_fiba = None
            else:
                short_fiba = None

        # =====================================================================
        # 3. CREATE TICKER DYNAMIC
        # =====================================================================

        ticker_dynamic = self._create_ticker_dynamic(
            ticker_info,
            long_fiba,
            short_fiba,
            candles,
            ticker_logger
        )

        # =====================================================================
        # 4. PROCESS ALL CANDLES VIA FIBA UPDATER
        # =====================================================================

        ticker_logger.info(
            f"Processing {len(candles)} historical candles"
        )

        for i, candle in enumerate(candles):
            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle,
                ticker_info
            )

            # Log progress every 50 candles
            if (i + 1) % 50 == 0:
                ticker_logger.debug(
                    f"Processed {i+1}/{len(candles)} candles"
                )

        # =====================================================================
        # 5. MARK AS SYNCED
        # =====================================================================

        ticker_dynamic.mark_synced()

        ticker_logger.info(
            f"Recovery complete - "
            f"LONG: {ticker_dynamic.long_fiba.status.value} "
            f"({ticker_dynamic.long_fiba.percentage:.2f}%), "
            f"SHORT: {ticker_dynamic.short_fiba.status.value} "
            f"({ticker_dynamic.short_fiba.percentage:.2f}%)"
        )

        return ticker_dynamic

    async def _fetch_candles_for_recovery(
        self,
        symbol: str,
        long_fiba: Optional[Fiba],
        short_fiba: Optional[Fiba],
        ticker_logger: logging.Logger
    ) -> tuple[list[Candle], list[Fiba]]:
        """
        Determine which candles to fetch based on latest fibas (open or closed)

        Logic:
        1. If no fibas in DB → fetch INITIAL_CANDLES_COUNT (200)
        2. If fibas exist:
           a) For OPEN fibas → check age, close if too old
           b) For CLOSED fibas → fetch from close_bar_time (with MAX_RECOVERY_CANDLES limit)

        Args:
            symbol: Trading pair
            long_fiba: Latest LONG fiba from DB (open or closed, or None)
            short_fiba: Latest SHORT fiba from DB (open or closed, or None)

        Returns:
            Tuple of (candles, fibas_to_close)
            - candles: List of historical candles
            - fibas_to_close: List of Fiba objects that need to be closed with TIMEOUT
        """
        # Case 1: No fibas in DB (first start)
        if not long_fiba and not short_fiba:
            ticker_logger.info(
                f"No fibas in DB, "
                f"fetching {self.initial_candles_count} initial candles"
            )

            candles = await self.historical_loader.fetch_candles(
                symbol=symbol,
                interval="1h",
                limit=self.initial_candles_count
            )

            return candles, []

        # Case 2: Fibas exist - determine earliest fetch point
        fetch_start_time, fibas_to_close = self._calculate_fetch_start_time(
            symbol,
            long_fiba,
            short_fiba,
            ticker_logger
        )

        # Calculate how many candles needed (1h intervals)
        now = int(time.time() * 1000)
        time_diff_ms = now - fetch_start_time
        candles_needed = time_diff_ms // (3600 * 1000) + 1  # +1 for current candle

        ticker_logger.info(
            f"Fetching {candles_needed} candles from {fetch_start_time}"
        )

        # Fetch from calculated start time
        candles = await self.historical_loader.fetch_candles_since(
            symbol=symbol,
            start_time=fetch_start_time,
            interval="1h",
            max_candles=self.max_recovery_candles
        )

        return candles, fibas_to_close

    def _calculate_fetch_start_time(
        self,
        symbol: str,
        long_fiba: Optional[Fiba],
        short_fiba: Optional[Fiba],
        ticker_logger: logging.Logger
    ) -> tuple[int, list[Fiba]]:
        """
        Calculate start time for fetching historical candles

        Logic for each fiba:
        - If OPEN (end_time is None):
          → Check age: if > MAX_OPEN_FIBA_AGE_CANDLES → mark for closing
          → Otherwise use start_time

        - If CLOSED (end_time is set):
          → Use bar where fiba closed (floor_to_hour(end_time))
          → But respect MAX_RECOVERY_CANDLES limit

        Returns:
            Tuple of (earliest_time, fibas_to_close)
            - earliest_time: Start time in milliseconds
            - fibas_to_close: List of Fiba objects to close with TIMEOUT

        Args:
            symbol: Trading pair
            long_fiba: Latest LONG fiba (or None)
            short_fiba: Latest SHORT fiba (or None)
        """
        now = int(time.time() * 1000)
        times = []
        fibas_to_close = []

        # Process LONG fiba
        if long_fiba:
            if long_fiba.end_time is None:
                # OPEN fiba → check age
                age_bars = (now - long_fiba.start_time) // (3600 * 1000)

                if age_bars > self.max_open_fiba_age_candles:
                    # Too old → mark for closing
                    ticker_logger.warning(
                        f"LONG fiba is {age_bars} bars old "
                        f"(> {self.max_open_fiba_age_candles}), will close with TIMEOUT"
                    )

                    fibas_to_close.append(long_fiba)

                    # Use recent MAX_OPEN_FIBA_AGE_CANDLES
                    limited_time = now - (self.max_open_fiba_age_candles * 3600 * 1000)
                    times.append(limited_time)

                else:
                    # Young enough → use start_time
                    times.append(long_fiba.start_time)
                    ticker_logger.info(
                        f"LONG fiba is OPEN ({age_bars} bars old), "
                        f"fetching from start_time={long_fiba.start_time}"
                    )
            else:
                # CLOSED fiba → start from close bar (with limit)
                close_bar_time = self._floor_to_hour(long_fiba.end_time)
                bars_ago = (now - close_bar_time) // (3600 * 1000)

                if bars_ago <= self.max_recovery_candles:
                    # Within limit → use close bar time
                    times.append(close_bar_time)
                    ticker_logger.info(
                        f"LONG fiba closed {bars_ago} bars ago, "
                        f"fetching from close_bar_time={close_bar_time}"
                    )
                else:
                    # Too old → use recent MAX_RECOVERY_CANDLES
                    limited_time = now - (self.max_recovery_candles * 3600 * 1000)
                    times.append(limited_time)
                    ticker_logger.info(
                        f"LONG fiba closed {bars_ago} bars ago (> limit), "
                        f"fetching recent {self.max_recovery_candles} candles"
                    )

        # Process SHORT fiba
        if short_fiba:
            if short_fiba.end_time is None:
                # OPEN fiba → check age
                age_bars = (now - short_fiba.start_time) // (3600 * 1000)

                if age_bars > self.max_open_fiba_age_candles:
                    # Too old → mark for closing
                    ticker_logger.warning(
                        f"SHORT fiba is {age_bars} bars old "
                        f"(> {self.max_open_fiba_age_candles}), will close with TIMEOUT"
                    )

                    fibas_to_close.append(short_fiba)

                    # Use recent MAX_OPEN_FIBA_AGE_CANDLES
                    limited_time = now - (self.max_open_fiba_age_candles * 3600 * 1000)
                    times.append(limited_time)

                else:
                    # Young enough → use start_time
                    times.append(short_fiba.start_time)
                    ticker_logger.info(
                        f"SHORT fiba is OPEN ({age_bars} bars old), "
                        f"fetching from start_time={short_fiba.start_time}"
                    )
            else:
                # CLOSED fiba → start from close bar (with limit)
                close_bar_time = self._floor_to_hour(short_fiba.end_time)
                bars_ago = (now - close_bar_time) // (3600 * 1000)

                if bars_ago <= self.max_recovery_candles:
                    # Within limit → use close bar time
                    times.append(close_bar_time)
                    ticker_logger.info(
                        f"SHORT fiba closed {bars_ago} bars ago, "
                        f"fetching from close_bar_time={close_bar_time}"
                    )
                else:
                    # Too old → use recent MAX_RECOVERY_CANDLES
                    limited_time = now - (self.max_recovery_candles * 3600 * 1000)
                    times.append(limited_time)
                    ticker_logger.info(
                        f"SHORT fiba closed {bars_ago} bars ago (> limit), "
                        f"fetching recent {self.max_recovery_candles} candles"
                    )

        # Return earliest time and list of fibas to close
        return min(times), fibas_to_close

    @staticmethod
    def _floor_to_hour(timestamp_ms: int) -> int:
        """
        Floor timestamp to start of hour

        Args:
            timestamp_ms: Timestamp in milliseconds

        Returns:
            Timestamp of hour start in milliseconds

        Example:
            Input:  1699123456789 (12:34:56)
            Output: 1699120800000 (12:00:00)
        """
        # Convert to seconds, floor to hour, convert back to ms
        timestamp_sec = timestamp_ms // 1000
        hour_start_sec = (timestamp_sec // 3600) * 3600
        return hour_start_sec * 1000

    def _create_ticker_dynamic(
        self,
        ticker_info: TickerInfo,
        long_fiba: Optional[Fiba],
        short_fiba: Optional[Fiba],
        candles: list[Candle],
        ticker_logger: logging.Logger
    ) -> TickerDynamic:
        """
        Create TickerDynamic with loaded/new fibas

        Important: Only use OPEN fibas (end_time is None)
        If fiba is CLOSED → create new FORMING fiba instead

        Args:
            ticker_info: Ticker information
            long_fiba: Latest LONG fiba from DB (open or closed, or None)
            short_fiba: Latest SHORT fiba from DB (open or closed, or None)
            candles: Historical candles to fill recent_candles

        Returns:
            TickerDynamic ready for processing
        """
        current_time = int(time.time() * 1000)

        # LONG fiba: use if OPEN, create new if CLOSED or None
        if long_fiba and long_fiba.end_time is None:
            # Use open fiba from DB
            ticker_logger.info(f"Using OPEN LONG fiba from DB")
        else:
            # Create new FORMING fiba
            if long_fiba:
                ticker_logger.info(
                    f"LONG fiba is closed, creating new FORMING fiba"
                )
            else:
                ticker_logger.info(
                    f"No LONG fiba in DB, creating new FORMING fiba"
                )

            long_fiba = Fiba(
                fiba_id=f"{ticker_info.symbol}_LONG_{current_time}",
                symbol=ticker_info.symbol,
                direction=Direction.LONG,
                status=FibaStatus.FORMING,
                bad_pattern=BadPattern.NONE,
                start_price=0.0,
                extremum_price=0.0,
                percentage=0.0,
                current_lvl=0,
                lowest_lvl=0,
                start_time=current_time,
                extremum_time=current_time,
                bars_count=0,
                bars_since_extremum=0,
                created_at=current_time,
                updated_at=current_time
            )

        # SHORT fiba: use if OPEN, create new if CLOSED or None
        if short_fiba and short_fiba.end_time is None:
            # Use open fiba from DB
            ticker_logger.info(f"Using OPEN SHORT fiba from DB")
        else:
            # Create new FORMING fiba
            if short_fiba:
                ticker_logger.info(
                    f"SHORT fiba is closed, creating new FORMING fiba"
                )
            else:
                ticker_logger.info(
                    f"No SHORT fiba in DB, creating new FORMING fiba"
                )

            short_fiba = Fiba(
                fiba_id=f"{ticker_info.symbol}_SHORT_{current_time}",
                symbol=ticker_info.symbol,
                direction=Direction.SHORT,
                status=FibaStatus.FORMING,
                bad_pattern=BadPattern.NONE,
                start_price=0.0,
                extremum_price=0.0,
                percentage=0.0,
                current_lvl=0,
                lowest_lvl=0,
                start_time=current_time,
                extremum_time=current_time,
                bars_count=0,
                bars_since_extremum=0,
                created_at=current_time,
                updated_at=current_time
            )

        # Create recent_candles and fill with historical data
        recent_candles = deque(maxlen=300)
        for candle in candles:
            recent_candles.append(candle)

        # Create TickerDynamic
        ticker_dynamic = TickerDynamic(
            symbol=ticker_info.symbol,
            status=TickerStatus.RECOVERING,
            long_fiba=long_fiba,
            short_fiba=short_fiba,
            recent_candles=recent_candles,
            is_synced=False,
            last_sync_time=0,
            processing_errors_count=0,
            updated_at=current_time
        )

        return ticker_dynamic
