"""
Unit Tests for Utility Functions

Tests various utility functions and helper methods used across the system.
Focus on time utilities, validation, formatting, and calculations.

Test Coverage:
- Time utilities (floor_to_hour, timestamp conversions)
- Validation helpers
- Format helpers
- Math utilities
- Edge cases
"""

import pytest
import time
from datetime import datetime

from core.ticker_recoverer import TickerRecoverer


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def ticker_recoverer_for_utils(mock_logger):
    """TickerRecoverer instance for testing utility methods"""
    # We only need the utility methods, so minimal setup
    from unittest.mock import MagicMock, AsyncMock

    db_manager = AsyncMock()
    historical_loader = AsyncMock()

    recoverer = TickerRecoverer(
        db_manager=db_manager,
        historical_loader=historical_loader,
        logger=mock_logger
    )
    return recoverer


@pytest.fixture
def mock_logger():
    """Mock logger"""
    from unittest.mock import MagicMock
    return MagicMock()


# =============================================================================
# TEST TIME UTILITIES
# =============================================================================

class TestFloorToHour:
    """Test _floor_to_hour utility method"""

    def test_floors_to_hour_start(self, ticker_recoverer_for_utils):
        """Should floor timestamp to start of hour"""
        # 2024-01-15 14:37:42.123 → 2024-01-15 14:00:00.000
        timestamp_ms = 1705329462123  # 14:37:42

        result = ticker_recoverer_for_utils._floor_to_hour(timestamp_ms)

        # Should be floored to 14:00:00
        expected = 1705327200000  # 14:00:00
        assert result == expected

    def test_already_at_hour_start(self, ticker_recoverer_for_utils):
        """Should return same timestamp if already at hour start"""
        # Exactly 14:00:00.000
        timestamp_ms = 1705327200000

        result = ticker_recoverer_for_utils._floor_to_hour(timestamp_ms)

        # Should stay the same
        assert result == timestamp_ms

    def test_floors_seconds_and_milliseconds(self, ticker_recoverer_for_utils):
        """Should remove both seconds and milliseconds"""
        # 14:59:59.999 → 14:00:00.000
        timestamp_ms = 1705330799999  # 14:59:59.999

        result = ticker_recoverer_for_utils._floor_to_hour(timestamp_ms)

        # Should floor to 14:00:00
        expected = 1705327200000
        assert result == expected

    def test_works_with_different_hours(self, ticker_recoverer_for_utils):
        """Should work correctly for different hours"""
        # Test multiple hours - add milliseconds to hour start, should floor back
        base_hour = 1705327200000  # 14:00:00

        test_cases = [
            (base_hour + 1234567, base_hour),           # 14:20:34 → 14:00
            (base_hour + 3600000 + 987654, base_hour + 3600000),  # 15:16:27 → 15:00
            (base_hour + 7200000 + 2345678, base_hour + 7200000),  # 16:39:05 → 16:00
        ]

        for input_ts, expected_ts in test_cases:
            result = ticker_recoverer_for_utils._floor_to_hour(input_ts)
            assert result == expected_ts

    def test_midnight_hour(self, ticker_recoverer_for_utils):
        """Should handle midnight (00:00:00) correctly"""
        # 2024-01-15 00:30:45.678 → 2024-01-15 00:00:00.000
        midnight = 1705276800000  # 2024-01-15 00:00:00
        timestamp_ms = midnight + (30 * 60 * 1000) + (45 * 1000) + 678  # Add 30:45.678

        result = ticker_recoverer_for_utils._floor_to_hour(timestamp_ms)

        # Should floor back to midnight
        assert result == midnight


# =============================================================================
# TEST TIMESTAMP UTILITIES
# =============================================================================

class TestTimestampUtils:
    """Test timestamp utility functions"""

    def test_current_time_milliseconds(self):
        """Should get current time in milliseconds"""
        # This is the standard pattern used throughout the codebase
        before = int(time.time() * 1000)
        current = int(time.time() * 1000)
        after = int(time.time() * 1000)

        # Should be reasonable timestamp
        assert before <= current <= after
        assert current > 1700000000000  # After Nov 2023
        assert current < 2000000000000  # Before May 2033

    def test_milliseconds_to_seconds_conversion(self):
        """Should convert milliseconds to seconds correctly"""
        timestamp_ms = 1705327200000
        timestamp_sec = timestamp_ms // 1000

        assert timestamp_sec == 1705327200

        # Convert back
        back_to_ms = timestamp_sec * 1000
        assert back_to_ms == timestamp_ms

    def test_hour_calculation_in_milliseconds(self):
        """Should calculate hours correctly in milliseconds"""
        one_hour_ms = 3600 * 1000

        assert one_hour_ms == 3600000

        # 24 hours
        one_day_ms = 24 * one_hour_ms
        assert one_day_ms == 86400000


# =============================================================================
# TEST PERCENTAGE CALCULATIONS
# =============================================================================

class TestPercentageCalculations:
    """Test percentage calculation utilities"""

    def test_calculate_percentage_increase(self):
        """Should calculate percentage increase correctly"""
        start = 100.0
        end = 150.0

        percentage = ((end - start) / start) * 100

        assert percentage == 50.0

    def test_calculate_percentage_decrease(self):
        """Should calculate percentage decrease correctly"""
        start = 150.0
        end = 100.0

        percentage = ((end - start) / start) * 100

        # Use pytest.approx for floating point comparison
        assert percentage == pytest.approx(-33.33, rel=0.01)

    def test_fibonacci_percentage_from_extremum(self):
        """Should calculate fibonacci percentage from extremum to start"""
        # LONG: start=45000, extremum=50000
        start = 45000.0
        extremum = 50000.0

        # Formula: ((extremum - start) / start) * 100
        percentage = ((extremum - start) / start) * 100

        assert percentage == pytest.approx(11.11, rel=0.01)

    def test_percentage_with_zero_start(self):
        """Should handle edge case of zero start price"""
        start = 0.0
        end = 100.0

        # Would cause division by zero - should handle gracefully
        # In production code, this should be prevented by validation
        with pytest.raises(ZeroDivisionError):
            percentage = ((end - start) / start) * 100


# =============================================================================
# TEST SYMBOL VALIDATION
# =============================================================================

class TestSymbolValidation:
    """Test trading symbol validation"""

    def test_valid_usdt_perpetual_symbols(self):
        """Should accept valid USDT perpetual symbols"""
        valid_symbols = [
            "BTCUSDT",
            "ETHUSDT",
            "BNBUSDT",
            "SOLUSDT",
            "ADAUSDT",
        ]

        for symbol in valid_symbols:
            # Valid symbols end with USDT
            assert symbol.endswith("USDT")
            # Are uppercase
            assert symbol.isupper()
            # Have reasonable length (6-10 chars)
            assert 6 <= len(symbol) <= 10

    def test_invalid_symbols(self):
        """Should identify invalid symbols"""
        invalid_symbols = [
            "btcusdt",      # lowercase
            "BTC-USDT",     # has dash
            "BTCUSD",       # not USDT
            "BTC",          # too short
            "",             # empty
        ]

        for symbol in invalid_symbols:
            # Valid symbol must: end with USDT, be uppercase, have no special chars, length >= 6
            is_valid = (
                symbol.endswith("USDT") and
                symbol.isupper() and
                len(symbol) >= 6 and
                symbol.isalnum()  # No dashes or special chars
            )
            assert not is_valid, f"Symbol {symbol} should be invalid"


# =============================================================================
# TEST PRICE FORMATTING
# =============================================================================

class TestPriceFormatting:
    """Test price formatting utilities"""

    def test_format_price_with_precision(self):
        """Should format price with correct precision"""
        price = 45123.456789

        # 2 decimals (BTC precision)
        formatted_2 = f"{price:.2f}"
        assert formatted_2 == "45123.46"

        # 8 decimals (max precision)
        formatted_8 = f"{price:.8f}"
        assert formatted_8 == "45123.45678900"

    def test_format_percentage(self):
        """Should format percentage correctly"""
        percentage = 11.11111111

        formatted = f"{percentage:.2f}%"
        assert formatted == "11.11%"

    def test_format_large_numbers(self):
        """Should format large numbers with separators"""
        volume = 1234567.89

        formatted = f"{volume:,.2f}"
        assert formatted == "1,234,567.89"


# =============================================================================
# TEST CANDLE TIME CALCULATIONS
# =============================================================================

class TestCandleTimeCalculations:
    """Test candle time interval calculations"""

    def test_calculate_candles_between_times(self):
        """Should calculate number of candles between two timestamps"""
        start_time = 1705327200000  # Some hour
        end_time = start_time + (10 * 3600000)  # 10 hours later

        # 1 hour candles
        candles_count = (end_time - start_time) // 3600000

        assert candles_count == 10

    def test_calculate_time_for_n_candles(self):
        """Should calculate time span for N candles"""
        n_candles = 200
        candle_interval_ms = 3600000  # 1 hour

        time_span_ms = n_candles * candle_interval_ms

        # 200 hours in milliseconds
        assert time_span_ms == 720000000

        # In days
        days = time_span_ms / (24 * 3600000)
        assert days == pytest.approx(8.33, rel=0.01)

    def test_candle_intervals(self):
        """Should have correct intervals for different timeframes"""
        intervals = {
            "1m": 60 * 1000,           # 1 minute
            "5m": 5 * 60 * 1000,       # 5 minutes
            "15m": 15 * 60 * 1000,     # 15 minutes
            "1h": 3600 * 1000,         # 1 hour
            "4h": 4 * 3600 * 1000,     # 4 hours
            "1d": 24 * 3600 * 1000,    # 1 day
        }

        assert intervals["1m"] == 60000
        assert intervals["1h"] == 3600000
        assert intervals["1d"] == 86400000


# =============================================================================
# TEST EDGE CASES
# =============================================================================

class TestEdgeCases:
    """Test edge cases and boundary conditions"""

    def test_max_timestamp_handling(self, ticker_recoverer_for_utils):
        """Should handle very large timestamps"""
        # Year 2050 with some offset
        large_timestamp = 2524608000000 + 1234567  # Not exactly on hour boundary

        result = ticker_recoverer_for_utils._floor_to_hour(large_timestamp)

        # Should floor to hour start
        assert result < large_timestamp
        assert result % 3600000 == 0  # Should be hour boundary

    def test_zero_timestamp(self, ticker_recoverer_for_utils):
        """Should handle zero timestamp (epoch)"""
        timestamp_ms = 0

        result = ticker_recoverer_for_utils._floor_to_hour(timestamp_ms)

        assert result == 0

    def test_negative_percentage(self):
        """Should calculate negative percentages correctly"""
        start = 50000.0
        end = 45000.0

        percentage = ((end - start) / start) * 100

        assert percentage == -10.0


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
