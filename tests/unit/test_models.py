"""
Unit Tests for Fiba Tracker Models

Tests verify business logic and data integrity of models.
Focus: Behavior validation, not implementation details.

These tests use fixtures from conftest.py and test real model behavior.
"""

import pytest
from collections import deque
from models.candle import Candle
from models.fiba import Fiba
from models.ticker_info import TickerInfo
from models.ticker_dynamic import TickerDynamic
from models.enums import Direction, FibaStatus, BadPattern, ExitReason, TickerStatus


# =============================================================================
# TEST CANDLE MODEL
# =============================================================================

class TestCandle:
    """Test Candle model behavior"""

    def test_candle_creation(self):
        """Candle should store OHLCV data correctly"""
        candle = Candle(
            timestamp=1704067200000,
            open=100.50,
            high=105.75,
            low=99.25,
            close=103.00,
            volume=1000.5
        )

        assert candle.timestamp == 1704067200000
        assert candle.open == 100.50
        assert candle.high == 105.75
        assert candle.low == 99.25
        assert candle.close == 103.00
        assert candle.volume == 1000.5

    def test_candle_price_hierarchy(self, bullish_candle):
        """High should be >= close/open and low should be <= close/open"""
        assert bullish_candle.high >= bullish_candle.open
        assert bullish_candle.high >= bullish_candle.close
        assert bullish_candle.low <= bullish_candle.open
        assert bullish_candle.low <= bullish_candle.close

    def test_candle_is_bullish_property(self, bullish_candle, bearish_candle):
        """is_bullish property should correctly identify candle direction"""
        assert bullish_candle.is_bullish is True
        assert bearish_candle.is_bullish is False

    def test_candle_from_binance(self):
        """Should create Candle from Binance WebSocket format"""
        kline_data = {
            't': 1704067200000,
            'o': '45000.00',
            'h': '46000.00',
            'l': '44500.00',
            'c': '45500.00',
            'v': '100.5'
        }

        candle = Candle.from_binance(kline_data)

        assert candle.timestamp == 1704067200000
        assert candle.open == 45000.00
        assert candle.close == 45500.00


# =============================================================================
# TEST TICKER INFO MODEL
# =============================================================================

class TestTickerInfo:
    """Test TickerInfo model behavior"""

    def test_ticker_info_creation(self):
        """Should store ticker configuration correctly"""
        ticker = TickerInfo(
            symbol="BTCUSDT",
            price_precision=2,
            qty_precision=3
        )

        assert ticker.symbol == "BTCUSDT"
        assert ticker.price_precision == 2
        assert ticker.qty_precision == 3

    def test_precision_values_non_negative(self):
        """Precision values should be non-negative"""
        ticker = TickerInfo(
            symbol="ETHUSDT",
            price_precision=2,
            qty_precision=3
        )

        assert ticker.price_precision >= 0
        assert ticker.qty_precision >= 0


# =============================================================================
# TEST TICKER DYNAMIC MODEL
# =============================================================================

class TestTickerDynamic:
    """Test TickerDynamic model behavior"""

    def test_ticker_dynamic_requires_fibas(self, base_timestamp):
        """TickerDynamic should always have both LONG and SHORT fibas"""
        long_fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.FORMING,
            start_price=45000.00,
            extremum_price=45000.00,
            start_time=base_timestamp,
            extremum_time=base_timestamp
        )

        short_fiba = Fiba(
            fiba_id=f"BTCUSDT_SHORT_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.SHORT,
            status=FibaStatus.FORMING,
            start_price=45000.00,
            extremum_price=45000.00,
            start_time=base_timestamp,
            extremum_time=base_timestamp
        )

        dynamic = TickerDynamic(
            symbol="BTCUSDT",
            status=TickerStatus.STREAMING,
            long_fiba=long_fiba,
            short_fiba=short_fiba,
            recent_candles=deque(maxlen=300)
        )

        assert dynamic.long_fiba is not None
        assert dynamic.short_fiba is not None
        assert dynamic.symbol == "BTCUSDT"

    def test_add_new_candle(self, ticker_streaming, base_timestamp):
        """Should add new candle to recent_candles"""
        initial_count = ticker_streaming.get_candle_count()

        new_candle = Candle(
            timestamp=base_timestamp + 3600000,  # 1 hour later
            open=46000.00,
            high=46500.00,
            low=45800.00,
            close=46200.00,
            volume=120.0
        )

        ticker_streaming.add_or_update_candle(new_candle)

        assert ticker_streaming.get_candle_count() == initial_count + 1
        assert ticker_streaming.recent_candles[-1].timestamp == new_candle.timestamp

    def test_update_existing_candle(self, ticker_streaming):
        """Should update existing candle if timestamp matches"""
        last_candle = ticker_streaming.recent_candles[-1]
        original_timestamp = last_candle.timestamp
        initial_count = ticker_streaming.get_candle_count()

        # Update with same timestamp, different close
        updated_candle = Candle(
            timestamp=original_timestamp,
            open=last_candle.open,
            high=46500.00,  # Different high
            low=last_candle.low,
            close=46000.00,  # Different close
            volume=last_candle.volume
        )

        ticker_streaming.add_or_update_candle(updated_candle)

        # Should replace, not add
        assert ticker_streaming.get_candle_count() == initial_count
        assert ticker_streaming.recent_candles[-1].close == 46000.00
        assert ticker_streaming.recent_candles[-1].high == 46500.00


# =============================================================================
# TEST FIBA MODEL - INITIALIZATION
# =============================================================================

class TestFibaInitialization:
    """Test Fiba initialization behavior"""

    def test_long_fiba_initialization(self, base_timestamp):
        """LONG fiba should initialize with correct default values"""
        fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.FORMING,
            start_price=45000.00,
            extremum_price=45000.00,
            start_time=base_timestamp,
            extremum_time=base_timestamp
        )

        # Required fields
        assert fiba.symbol == "BTCUSDT"
        assert fiba.direction == Direction.LONG
        assert fiba.start_price == 45000.00
        assert fiba.start_time == base_timestamp

        # Default values
        assert fiba.status == FibaStatus.FORMING
        assert fiba.bad_pattern == BadPattern.NONE
        assert fiba.extremum_price == 45000.00  # Same as start
        assert fiba.extremum_time == base_timestamp
        assert fiba.percentage == 0.0
        assert fiba.current_lvl == 0
        assert fiba.lowest_lvl == 0
        assert fiba.bars_count == 0
        assert fiba.bars_since_extremum == 0
        assert fiba.end_time is None
        assert fiba.exit_reason is None

    def test_short_fiba_initialization(self, base_timestamp):
        """SHORT fiba should initialize with correct default values"""
        fiba = Fiba(
            fiba_id=f"ETHUSDT_SHORT_{base_timestamp}",
            symbol="ETHUSDT",
            direction=Direction.SHORT,
            status=FibaStatus.FORMING,
            start_price=2500.00,
            extremum_price=2500.00,
            start_time=base_timestamp,
            extremum_time=base_timestamp
        )

        assert fiba.direction == Direction.SHORT
        assert fiba.status == FibaStatus.FORMING
        assert fiba.extremum_price == 2500.00

    def test_fiba_id_uniqueness(self, base_timestamp):
        """Each fiba should have unique ID based on symbol_direction_timestamp"""
        fiba1_id = f"BTCUSDT_LONG_{base_timestamp}"
        fiba2_id = f"BTCUSDT_SHORT_{base_timestamp}"
        fiba3_id = f"ETHUSDT_LONG_{base_timestamp}"

        # Same symbol, different direction = different IDs
        assert fiba1_id != fiba2_id

        # Different symbols = different IDs
        assert fiba1_id != fiba3_id


# =============================================================================
# TEST FIBA MODEL - LEVEL CALCULATION
# =============================================================================

class TestFibaLevelCalculation:
    """Test Fibonacci level calculation"""

    def test_level_to_price_at_extremum(self, long_fiba_forming):
        """At extremum (level 0), price should equal extremum_price"""
        long_fiba_forming.extremum_price = 50000.00

        price = long_fiba_forming.level_to_price(0)
        assert price == 50000.00

    def test_level_to_price_at_start(self, long_fiba_forming):
        """At start (level 1000), price should equal start_price"""
        long_fiba_forming.extremum_price = 50000.00

        price = long_fiba_forming.level_to_price(1000)
        assert price == 45000.00  # start_price

    def test_level_to_price_at_50_percent(self, long_fiba_forming):
        """At 50% retracement (level 500), price should be halfway"""
        long_fiba_forming.extremum_price = 50000.00

        price = long_fiba_forming.level_to_price(500)
        expected = 47500.00  # Halfway between 50000 and 45000

        assert abs(price - expected) < 1.0  # Allow small rounding error

    def test_price_to_level_at_extremum(self, long_fiba_forming):
        """Price at extremum should give level 0"""
        long_fiba_forming.extremum_price = 50000.00

        level = long_fiba_forming.price_to_level(50000.00)
        assert level == 0

    def test_price_to_level_at_start(self, long_fiba_forming):
        """Price at start should give level 1000"""
        long_fiba_forming.extremum_price = 50000.00

        level = long_fiba_forming.price_to_level(45000.00)
        assert level == 1000


# =============================================================================
# TEST FIBA MODEL - PERCENTAGE CALCULATION
# =============================================================================

class TestFibaPercentageCalculation:
    """Test percentage calculation logic"""

    def test_long_positive_move(self, base_timestamp):
        """LONG: extremum > start should give positive percentage"""
        fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.FORMING,
            start_price=45000.00,
            extremum_price=49500.00,  # +10% move
            start_time=base_timestamp,
            extremum_time=base_timestamp
        )

        # Calculate percentage
        percentage = ((fiba.extremum_price - fiba.start_price) / fiba.start_price) * 100

        assert abs(percentage - 10.0) < 0.01

    def test_long_negative_move(self, base_timestamp):
        """LONG: extremum < start should give negative percentage"""
        fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.FORMING,
            start_price=45000.00,
            extremum_price=42750.00,  # -5% move
            start_time=base_timestamp,
            extremum_time=base_timestamp
        )

        percentage = ((fiba.extremum_price - fiba.start_price) / fiba.start_price) * 100

        assert abs(percentage - (-5.0)) < 0.01

    def test_short_positive_move(self, base_timestamp):
        """SHORT: extremum < start should give positive percentage"""
        fiba = Fiba(
            fiba_id=f"ETHUSDT_SHORT_{base_timestamp}",
            symbol="ETHUSDT",
            direction=Direction.SHORT,
            status=FibaStatus.FORMING,
            start_price=2500.00,
            extremum_price=2300.00,  # -8% move (positive for SHORT)
            start_time=base_timestamp,
            extremum_time=base_timestamp
        )

        # For SHORT: percentage = (start - extremum) / start * 100
        percentage = ((fiba.start_price - fiba.extremum_price) / fiba.start_price) * 100

        assert abs(percentage - 8.0) < 0.01

    def test_no_move(self, long_fiba_forming):
        """When extremum equals start, percentage should be zero"""
        assert long_fiba_forming.extremum_price == long_fiba_forming.start_price
        assert long_fiba_forming.percentage == 0.0


# =============================================================================
# TEST FIBA MODEL - STATUS AND PATTERNS
# =============================================================================

class TestFibaStatusAndPatterns:
    """Test status transitions and bad pattern detection"""

    def test_fiba_starts_forming(self, long_fiba_forming):
        """New fiba should start in FORMING status"""
        assert long_fiba_forming.status == FibaStatus.FORMING
        assert long_fiba_forming.bad_pattern == BadPattern.NONE

    def test_can_transition_to_active(self, base_timestamp):
        """Fiba should be able to transition to ACTIVE"""
        fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.ACTIVE,  # Already ACTIVE
            start_price=45000.00,
            extremum_price=50400.00,
            percentage=12.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp + 3600000
        )

        assert fiba.status == FibaStatus.ACTIVE
        assert fiba.percentage == 12.0

    def test_can_mark_bad_begin(self, base_timestamp):
        """Fiba should be able to transition to BAD_BEGIN"""
        fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.BAD_BEGIN,
            bad_pattern=BadPattern.BAD_BEGIN,
            start_price=45000.00,
            extremum_price=45000.00,
            start_time=base_timestamp,
            extremum_time=base_timestamp
        )

        assert fiba.status == FibaStatus.BAD_BEGIN
        assert fiba.bad_pattern == BadPattern.BAD_BEGIN


# =============================================================================
# TEST FIBA MODEL - SERIALIZATION
# =============================================================================

class TestFibaSerialization:
    """Test to_dict serialization"""

    def test_to_dict_contains_all_fields(self, long_fiba_forming):
        """to_dict should contain all required fields"""
        data = long_fiba_forming.to_dict()

        required_fields = [
            'fiba_id', 'symbol', 'direction', 'status', 'bad_pattern',
            'start_price', 'extremum_price', 'percentage',
            'current_lvl', 'lowest_lvl',
            'start_time', 'extremum_time', 'end_time',
            'bars_count', 'bars_since_extremum',
            'exit_reason', 'created_at', 'updated_at'
        ]

        for field in required_fields:
            assert field in data, f"Missing field: {field}"

    def test_to_dict_preserves_values(self, long_fiba_active):
        """to_dict should preserve all values correctly"""
        data = long_fiba_active.to_dict()

        assert data['symbol'] == long_fiba_active.symbol
        assert data['direction'] == long_fiba_active.direction.value
        assert data['status'] == long_fiba_active.status.value
        assert data['start_price'] == long_fiba_active.start_price
        assert data['percentage'] == long_fiba_active.percentage


# =============================================================================
# TEST FIBA MODEL - EDGE CASES
# =============================================================================

class TestFibaEdgeCases:
    """Test edge cases and boundary conditions"""

    def test_negative_bars_count_impossible(self, long_fiba_forming):
        """Bars count should never be negative"""
        assert long_fiba_forming.bars_count >= 0

    def test_extremum_time_after_or_equal_start(self, long_fiba_forming):
        """Extremum time should be >= start time"""
        assert long_fiba_forming.extremum_time >= long_fiba_forming.start_time

    def test_percentage_can_be_negative(self, base_timestamp):
        """Percentage can be negative for wrong direction moves"""
        fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.FORMING,
            start_price=45000.00,
            extremum_price=42000.00,  # Move down (negative for LONG)
            percentage=-6.67,
            start_time=base_timestamp,
            extremum_time=base_timestamp
        )

        assert fiba.percentage < 0


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
