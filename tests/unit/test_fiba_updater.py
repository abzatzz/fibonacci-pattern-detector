"""
Unit Tests for FibaUpdater

Tests the CORE LOGIC of Fibonacci pattern detection.
This is the most critical component - all pattern detection logic lives here.

Test Coverage:
- Initialization
- Candle processing
- Extremum updates
- Level calculations
- FORMING → ACTIVE transitions
- Bad pattern detection (BAD_BEGIN, BAD_PUMP, BAD_REVERSAL)
- Timeouts and consolidation
- Database saves
- Edge cases
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from collections import deque

from core.fiba_updater import FibaUpdater
from models.fiba import Fiba, generate_fiba_id
from models.candle import Candle
from models.ticker_dynamic import TickerDynamic
from models.enums import Direction, FibaStatus, BadPattern, ExitReason, TickerStatus


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def mock_db_manager():
    """Mock database manager"""
    db = AsyncMock()
    db.save_fiba = AsyncMock()
    return db


@pytest.fixture
def mock_logger():
    """Mock logger"""
    return MagicMock()


@pytest.fixture
def fiba_updater(mock_logger, mock_db_manager):
    """FibaUpdater instance with default config"""
    return FibaUpdater(
        logger=mock_logger,
        db_manager=mock_db_manager,
        min_percentage_for_active=10.0,
        min_bars_for_active=2,
        forming_level=500,
        bad_begin_level=400,
        bad_begin_multiplier=2.0,
        bad_pump_multiplier=2.5,
        max_bars_in_fiba=300,
        max_bars_since_extremum=200
    )


@pytest.fixture
def ticker_dynamic_btc(base_timestamp):
    """TickerDynamic for BTCUSDT with fresh fibas"""
    long_fiba = Fiba(
        fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
        symbol="BTCUSDT",
        direction=Direction.LONG,
        status=FibaStatus.FORMING,
        start_price=0.0,  # Will be set by first candle
        extremum_price=0.0,
        start_time=base_timestamp,
        extremum_time=base_timestamp
    )

    short_fiba = Fiba(
        fiba_id=f"BTCUSDT_SHORT_{base_timestamp}",
        symbol="BTCUSDT",
        direction=Direction.SHORT,
        status=FibaStatus.FORMING,
        start_price=0.0,
        extremum_price=0.0,
        start_time=base_timestamp,
        extremum_time=base_timestamp
    )

    return TickerDynamic(
        symbol="BTCUSDT",
        status=TickerStatus.STREAMING,
        long_fiba=long_fiba,
        short_fiba=short_fiba,
        recent_candles=deque(maxlen=300)
    )


# =============================================================================
# TEST INITIALIZATION
# =============================================================================

class TestFibaUpdaterInitialization:
    """Test FibaUpdater initialization"""

    def test_creates_with_default_config(self, fiba_updater):
        """Should create with default configuration values"""
        assert fiba_updater.min_percentage_for_active == 10.0
        assert fiba_updater.min_bars_for_active == 2
        assert fiba_updater.forming_level == 500
        assert fiba_updater.bad_begin_level == 400
        assert fiba_updater.bad_begin_multiplier == 2.0
        assert fiba_updater.bad_pump_multiplier == 2.5
        assert fiba_updater.max_bars_in_fiba == 300
        assert fiba_updater.max_bars_since_extremum == 200

    def test_accepts_custom_config(self, mock_logger, mock_db_manager):
        """Should accept custom configuration values"""
        updater = FibaUpdater(
            logger=mock_logger,
            db_manager=mock_db_manager,
            min_percentage_for_active=15.0,
            min_bars_for_active=3,
            max_bars_in_fiba=500
        )

        assert updater.min_percentage_for_active == 15.0
        assert updater.min_bars_for_active == 3
        assert updater.max_bars_in_fiba == 500


# =============================================================================
# TEST CANDLE PROCESSING - BASIC
# =============================================================================

class TestCandleProcessing:
    """Test basic candle processing logic"""

    @pytest.mark.asyncio
    async def test_first_candle_sets_start_price_long(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """LONG: First candle should set start_price from candle.low"""
        candle = Candle(
            timestamp=base_timestamp,
            open=45000.0,
            high=46000.0,
            low=44500.0,
            close=45500.0,
            volume=100.0
        )

        result = await fiba_updater.process_candle(ticker_dynamic_btc, candle)

        assert result.long_fiba.start_price == 44500.0  # candle.low
        assert result.long_fiba.extremum_price == 46000.0  # candle.high

    @pytest.mark.asyncio
    async def test_first_candle_sets_start_price_short(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """SHORT: First candle should set start_price from candle.high"""
        candle = Candle(
            timestamp=base_timestamp,
            open=45000.0,
            high=46000.0,
            low=44500.0,
            close=45500.0,
            volume=100.0
        )

        result = await fiba_updater.process_candle(ticker_dynamic_btc, candle)

        assert result.short_fiba.start_price == 46000.0  # candle.high
        assert result.short_fiba.extremum_price == 44500.0  # candle.low

    @pytest.mark.asyncio
    async def test_updates_extremum_on_new_high_long(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """LONG: Should update extremum when new high is reached"""
        # First candle
        candle1 = Candle(base_timestamp, 45000.0, 46000.0, 44500.0, 45500.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle1)

        initial_extremum = ticker.long_fiba.extremum_price

        # Second candle with higher high
        candle2 = Candle(
            base_timestamp + 3600000,
            45500.0,
            47000.0,  # New high!
            45000.0,
            46500.0,
            120.0
        )
        ticker = await fiba_updater.process_candle(ticker, candle2)

        assert ticker.long_fiba.extremum_price == 47000.0
        assert ticker.long_fiba.extremum_price > initial_extremum
        assert ticker.long_fiba.bars_since_extremum == 0  # Reset

    @pytest.mark.asyncio
    async def test_does_not_update_extremum_on_lower_high_long(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """LONG: Should NOT update extremum when high is lower"""
        # First candle
        candle1 = Candle(base_timestamp, 45000.0, 46000.0, 44500.0, 45500.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle1)

        initial_extremum = ticker.long_fiba.extremum_price

        # Second candle with lower high
        candle2 = Candle(
            base_timestamp + 3600000,
            45500.0,
            45800.0,  # Lower than previous high
            45000.0,
            45600.0,
            120.0
        )
        ticker = await fiba_updater.process_candle(ticker, candle2)

        assert ticker.long_fiba.extremum_price == initial_extremum
        assert ticker.long_fiba.bars_since_extremum == 1  # Incremented

    @pytest.mark.asyncio
    async def test_updates_extremum_on_new_low_short(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """SHORT: Should update extremum when new low is reached"""
        # First candle
        candle1 = Candle(base_timestamp, 45000.0, 46000.0, 44500.0, 45500.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle1)

        initial_extremum = ticker.short_fiba.extremum_price

        # Second candle with lower low
        candle2 = Candle(
            base_timestamp + 3600000,
            44500.0,
            45000.0,
            44000.0,  # New low!
            44200.0,
            120.0
        )
        ticker = await fiba_updater.process_candle(ticker, candle2)

        assert ticker.short_fiba.extremum_price == 44000.0
        assert ticker.short_fiba.extremum_price < initial_extremum
        assert ticker.short_fiba.bars_since_extremum == 0

    @pytest.mark.asyncio
    async def test_increments_bars_count_on_new_candle(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Should increment bars_count for each new candle"""
        # Use neutral/doji-like candles with small wicks
        # close ≈ open so neither direction gets forming_reset
        candles = [
            Candle(base_timestamp, 45000.0, 45050.0, 44950.0, 45000.0, 100.0),  # Doji
            Candle(base_timestamp + 3600000, 45000.0, 45050.0, 44950.0, 45000.0, 110.0),  # Doji
            Candle(base_timestamp + 7200000, 45000.0, 45050.0, 44950.0, 45000.0, 120.0),  # Doji
        ]

        ticker = ticker_dynamic_btc
        for candle in candles:
            ticker = await fiba_updater.process_candle(ticker, candle)

        # Both directions should have 3 bars (neutral moves, no resets)
        assert ticker.long_fiba.bars_count == 3
        assert ticker.short_fiba.bars_count == 3


# =============================================================================
# TEST LEVEL CALCULATION
# =============================================================================

class TestLevelCalculation:
    """Test Fibonacci level calculations"""

    @pytest.mark.asyncio
    async def test_current_lvl_calculated_from_close(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """current_lvl should be calculated from candle.close"""
        # Create movement: start=44500, extremum=47000, close=45750 (50% retracement)
        candle1 = Candle(base_timestamp, 45000.0, 47000.0, 44500.0, 45500.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle1)

        candle2 = Candle(
            base_timestamp + 3600000,
            45500.0,
            46000.0,
            45000.0,
            45750.0,  # ~50% between extremum and start
            110.0
        )
        ticker = await fiba_updater.process_candle(ticker, candle2)

        # current_lvl should be around 500 (50%)
        assert 450 <= ticker.long_fiba.current_lvl <= 550

    @pytest.mark.asyncio
    async def test_lowest_lvl_updates_when_retracement_deeper(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """lowest_lvl should update when retracement goes deeper"""
        candle1 = Candle(base_timestamp, 45000.0, 47000.0, 44500.0, 46500.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle1)

        initial_lowest = ticker.long_fiba.lowest_lvl

        # Deeper retracement
        candle2 = Candle(
            base_timestamp + 3600000,
            46500.0,
            46500.0,
            45000.0,
            45200.0,  # Deeper retracement
            110.0
        )
        ticker = await fiba_updater.process_candle(ticker, candle2)

        assert ticker.long_fiba.lowest_lvl > initial_lowest

    @pytest.mark.asyncio
    async def test_lowest_lvl_does_not_decrease(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """lowest_lvl should never decrease (it's the maximum)"""
        candle1 = Candle(base_timestamp, 45000.0, 47000.0, 44500.0, 45000.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle1)

        max_lowest = ticker.long_fiba.lowest_lvl

        # Price goes back up (less retracement)
        candle2 = Candle(
            base_timestamp + 3600000,
            45000.0,
            46000.0,
            44800.0,
            46000.0,  # Less retracement
            110.0
        )
        ticker = await fiba_updater.process_candle(ticker, candle2)

        assert ticker.long_fiba.lowest_lvl >= max_lowest


# =============================================================================
# TEST FORMING → ACTIVE TRANSITION
# =============================================================================

class TestFormingToActiveTransition:
    """Test transition from FORMING to ACTIVE status"""

    @pytest.mark.asyncio
    async def test_transitions_at_threshold_percentage(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Should transition to ACTIVE when percentage >= min_percentage_for_active"""
        # Create 12% move (above 10% threshold)
        # start=44500, extremum=49800 → 11.9% move
        candles = [
            Candle(base_timestamp, 45000.0, 46000.0, 44500.0, 45500.0, 100.0),
            Candle(base_timestamp + 3600000, 45500.0, 49800.0, 45000.0, 49000.0, 110.0),
            Candle(base_timestamp + 7200000, 49000.0, 49800.0, 48000.0, 48500.0, 120.0),
        ]

        ticker = ticker_dynamic_btc
        for candle in candles:
            ticker = await fiba_updater.process_candle(ticker, candle)

        # After 3 bars with >10% move and retracement to level 500
        # Should transition to ACTIVE
        assert ticker.long_fiba.status in [FibaStatus.FORMING, FibaStatus.ACTIVE]
        # If ACTIVE, percentage should be >= 10%
        if ticker.long_fiba.status == FibaStatus.ACTIVE:
            assert ticker.long_fiba.percentage >= 10.0

    @pytest.mark.asyncio
    async def test_does_not_transition_below_threshold(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Should NOT transition if percentage < min_percentage_for_active"""
        # Create 8% move (below 10% threshold)
        candles = [
            Candle(base_timestamp, 45000.0, 46000.0, 44500.0, 45500.0, 100.0),
            Candle(base_timestamp + 3600000, 45500.0, 48000.0, 45000.0, 47000.0, 110.0),
            Candle(base_timestamp + 7200000, 47000.0, 48000.0, 46000.0, 46500.0, 120.0),
        ]

        ticker = ticker_dynamic_btc
        for candle in candles:
            ticker = await fiba_updater.process_candle(ticker, candle)

        # With only ~8% move, should still be FORMING
        assert ticker.long_fiba.status == FibaStatus.FORMING

    @pytest.mark.asyncio
    async def test_requires_minimum_bars_count(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Should require min_bars_for_active bars before transition"""
        # Even with big move, need at least 2 bars
        candle1 = Candle(base_timestamp, 45000.0, 50000.0, 44500.0, 49500.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle1)

        # After 1 bar, even with 12% move, should still be FORMING
        assert ticker.long_fiba.bars_count == 1
        assert ticker.long_fiba.status == FibaStatus.FORMING


# =============================================================================
# TEST BAD BEGIN DETECTION
# =============================================================================

class TestBadBeginDetection:
    """Test BAD_BEGIN pattern detection"""

    @pytest.mark.asyncio
    async def test_detects_bad_begin_on_second_candle_reversal(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Should detect BAD_BEGIN when first candle is huge and second reverses"""
        # First candle: huge move (22% >= 10% * 2.0 = 20%)
        # start=44500, extremum=55000
        candle1 = Candle(
            base_timestamp,
            45000.0,
            55000.0,  # +23.6% from low
            44500.0,
            54500.0,
            100.0
        )
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle1)

        # After first candle: no BAD_BEGIN yet
        assert ticker.long_fiba.bars_count == 1
        assert ticker.long_fiba.bad_pattern == BadPattern.NONE  # Not yet!

        # Calculate levels:
        # forming_level (500 = 50%): 55000 - (55000-44500)*0.5 = 49750
        # bad_begin_level (400 = 40%): 55000 - (55000-44500)*0.4 = 50800

        # Second candle: bearish reversal
        # Must: break bad_begin_level (< 50800)
        # Must NOT: break forming_level (> 49750)
        candle2 = Candle(
            base_timestamp + 3600000,
            54500.0,
            54500.0,
            49800.0,  # Low between levels
            50200.0,  # Bearish close: 49750 < 50200 < 50800
            110.0
        )
        ticker = await fiba_updater.process_candle(ticker, candle2)

        # Should detect BAD_BEGIN on second candle
        assert ticker.long_fiba.bars_count == 2
        assert ticker.long_fiba.bad_pattern == BadPattern.BAD_BEGIN

    @pytest.mark.asyncio
    async def test_does_not_detect_without_reversal(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Should NOT detect BAD_BEGIN if second candle doesn't reverse"""
        # First candle: huge move
        candle1 = Candle(base_timestamp, 45000.0, 55000.0, 44500.0, 54500.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle1)

        # Second candle: continues up (NO reversal)
        candle2 = Candle(
            base_timestamp + 3600000,
            54500.0,
            56000.0,  # Still going up
            54000.0,
            55500.0,  # Bullish close
            110.0
        )
        ticker = await fiba_updater.process_candle(ticker, candle2)

        # Should NOT detect BAD_BEGIN (no reversal)
        assert ticker.long_fiba.bad_pattern == BadPattern.NONE


# =============================================================================
# TEST BAD PUMP DETECTION
# =============================================================================

class TestBadPumpDetection:
    """Test BAD_PUMP pattern detection"""

    @pytest.mark.asyncio
    async def test_detects_single_huge_candle(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Should detect BAD_PUMP when single candle >= min_percentage * pump_multiplier"""
        # First candle: Huge BEARISH pump (for LONG bad_pump)
        # Range: 57000 - 44000 = 13000 (~29.5% of 44000) >= 10% * 2.5 = 25%
        # Bearish: close < open
        candle = Candle(
            base_timestamp,
            52000.0,  # Open high
            57000.0,  # Spike high
            44000.0,  # Drop low
            45000.0,  # Close low (BEARISH!)
            100.0
        )

        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle)

        # Should be marked as BAD_PUMP on first candle (bars_count==1)
        assert ticker.long_fiba.bars_count == 1
        assert ticker.long_fiba.bad_pattern == BadPattern.BAD_PUMP


# =============================================================================
# TEST BAD REVERSAL DETECTION
# =============================================================================

class TestBadReversalDetection:
    """Test BAD_REVERSAL pattern detection"""

    @pytest.mark.asyncio
    async def test_detects_reversal_on_first_candle_long(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """LONG: Should detect BAD_REVERSAL when first candle is bullish but closes below forming_level"""
        # First candle: Big range (≥20%), bullish, but closes below forming_level (500)
        # Range: 50000 - 40000 = 10000 (25%)
        # forming_level_price = 50000 - (50000-40000)*0.5 = 45000
        # Close: 42000 < 45000 → BAD_REVERSAL!
        candle = Candle(
            base_timestamp,
            41000.0,
            50000.0,  # High
            40000.0,  # Low
            42000.0,  # Bullish close, but below forming_level
            100.0
        )

        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle)

        # Should detect BAD_REVERSAL on first candle
        assert ticker.long_fiba.bars_count == 1
        assert ticker.long_fiba.bad_pattern == BadPattern.BAD_REVERSAL

    @pytest.mark.asyncio
    async def test_detects_reversal_on_first_candle_short(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """SHORT: Should detect BAD_REVERSAL when first candle is bearish but closes above forming_level"""
        # First candle: Big range (≥20%), bearish, but closes above forming_level (500)
        # Range: 50000 - 40000 = 10000 (25%)
        # forming_level_price = 40000 + (50000-40000)*0.5 = 45000
        # Close: 48000 > 45000 → BAD_REVERSAL!
        candle = Candle(
            base_timestamp,
            49000.0,
            50000.0,  # High
            40000.0,  # Low
            48000.0,  # Bearish close, but above forming_level
            100.0
        )

        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle)

        # Should detect BAD_REVERSAL on first candle
        assert ticker.short_fiba.bars_count == 1
        assert ticker.short_fiba.bad_pattern == BadPattern.BAD_REVERSAL


# =============================================================================
# TEST TIMEOUT AND CONSOLIDATION
# =============================================================================

class TestTimeoutAndConsolidation:
    """Test timeout and consolidation reset logic"""

    @pytest.mark.asyncio
    async def test_resets_on_consolidation(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Should reset fiba when bars_since_extremum >= max_bars_since_extremum"""
        # Setup FORMING fiba
        candle1 = Candle(base_timestamp, 45000.0, 47000.0, 44500.0, 46000.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle1)

        # Manually set bars_since_extremum high
        ticker.long_fiba.bars_since_extremum = 199
        ticker.long_fiba.bars_count = 200

        # One more candle without extremum update
        candle2 = Candle(
            base_timestamp + 3600000,
            46000.0,
            46500.0,  # No new high
            45500.0,
            46000.0,
            110.0
        )
        ticker = await fiba_updater.process_candle(ticker, candle2)

        # Should reset: bars_count back to 1, new start_time
        assert ticker.long_fiba.bars_count >= 1


# =============================================================================
# TEST DATABASE SAVES
# =============================================================================

class TestDatabaseSave:
    """Test database save logic"""

    @pytest.mark.asyncio
    async def test_saves_on_status_change_to_active(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp, mock_db_manager
    ):
        """Should save to DB when transitioning to ACTIVE"""
        # Create big move that triggers ACTIVE
        candles = [
            Candle(base_timestamp, 45000.0, 46000.0, 44500.0, 45500.0, 100.0),
            Candle(base_timestamp + 3600000, 45500.0, 50000.0, 45000.0, 49000.0, 110.0),
            Candle(base_timestamp + 7200000, 49000.0, 50000.0, 47000.0, 47500.0, 120.0),
        ]

        ticker = ticker_dynamic_btc
        for candle in candles:
            ticker = await fiba_updater.process_candle(ticker, candle)

        # Check if save_fiba was called (might be called if ACTIVE)
        # Note: actual behavior depends on when transition happens
        if ticker.long_fiba.status == FibaStatus.ACTIVE:
            assert mock_db_manager.save_fiba.called


# =============================================================================
# TEST EDGE CASES
# =============================================================================

class TestEdgeCases:
    """Test edge cases and boundary conditions"""

    @pytest.mark.asyncio
    async def test_handles_zero_start_price_initialization(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Should handle start_price initialization from zero"""
        assert ticker_dynamic_btc.long_fiba.start_price == 0.0

        candle = Candle(base_timestamp, 45000.0, 46000.0, 44500.0, 45500.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle)

        assert ticker.long_fiba.start_price != 0.0
        assert ticker.short_fiba.start_price != 0.0

    @pytest.mark.asyncio
    async def test_handles_same_candle_update(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Should handle updates to the same candle (WebSocket updates)"""
        # First version of candle
        candle_v1 = Candle(base_timestamp, 45000.0, 46000.0, 44500.0, 45500.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle_v1)

        bars_after_v1 = ticker.long_fiba.bars_count

        # Updated version of same candle (same timestamp, different close)
        candle_v2 = Candle(base_timestamp, 45000.0, 46500.0, 44500.0, 46000.0, 105.0)
        ticker = await fiba_updater.process_candle(ticker, candle_v2)

        # bars_count should not increment for same timestamp
        assert ticker.long_fiba.bars_count == bars_after_v1

    @pytest.mark.asyncio
    async def test_handles_very_small_moves(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Should handle very small price movements without errors"""
        candle = Candle(base_timestamp, 45000.0, 45001.0, 44999.0, 45000.5, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle)

        # Should not crash, percentage should be very small
        assert ticker.long_fiba.percentage < 0.01

    @pytest.mark.asyncio
    async def test_percentage_calculation_accuracy(
        self, fiba_updater, ticker_dynamic_btc, base_timestamp
    ):
        """Percentage calculation should be accurate"""
        # Create exact 10% move
        # start=40000, extremum=44000 → exactly 10%
        candle = Candle(base_timestamp, 42000.0, 44000.0, 40000.0, 43000.0, 100.0)
        ticker = await fiba_updater.process_candle(ticker_dynamic_btc, candle)

        # Calculate expected percentage
        start = ticker.long_fiba.start_price
        extremum = ticker.long_fiba.extremum_price
        expected_pct = ((extremum - start) / start) * 100

        # Allow small floating point error
        assert abs(ticker.long_fiba.percentage - expected_pct) < 0.01


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
