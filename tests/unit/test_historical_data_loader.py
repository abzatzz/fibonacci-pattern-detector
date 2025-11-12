"""
Unit Tests for HistoricalDataLoader

Tests the loading of historical candles from Binance Futures API.
Critical for recovery phase - must be reliable and handle errors gracefully.

Test Coverage:
- Initialization
- fetch_candles() - load N recent candles
- fetch_candles_since() - load from specific time
- Parsing Binance data format
- Error handling
- Edge cases
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from core.historical_data_loader import HistoricalDataLoader
from models.candle import Candle


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def mock_binance_client():
    """Mock Binance HTTP client"""
    client = AsyncMock()
    client.futures_klines = AsyncMock()
    return client


@pytest.fixture
def mock_logger():
    """Mock logger"""
    return MagicMock()


@pytest.fixture
def loader(mock_binance_client, mock_logger):
    """HistoricalDataLoader instance"""
    return HistoricalDataLoader(
        binance_client=mock_binance_client,
        logger=mock_logger,
        timeout=10
    )


@pytest.fixture
def sample_binance_klines(base_timestamp):
    """Sample Binance klines response (5 candles)"""
    klines = []
    for i in range(5):
        timestamp = base_timestamp + (i * 3600000)  # 1 hour apart
        klines.append([
            timestamp,                  # 0: Open time
            "45000.00",                # 1: Open
            "45500.00",                # 2: High
            "44500.00",                # 3: Low
            "45250.00",                # 4: Close
            "100.5",                   # 5: Volume
            timestamp + 3599999,       # 6: Close time
            "4525000.00",              # 7: Quote volume
            308,                       # 8: Trades
            "50.25",                   # 9: Taker buy base
            "2262500.00",              # 10: Taker buy quote
            "0"                        # 11: Ignore
        ])
    return klines


# =============================================================================
# TEST INITIALIZATION
# =============================================================================

class TestHistoricalDataLoaderInitialization:
    """Test HistoricalDataLoader initialization"""

    def test_initializes_with_correct_config(self, loader, mock_binance_client):
        """Should initialize with correct configuration"""
        assert loader.binance_client is mock_binance_client
        assert loader.timeout == 10

    def test_accepts_custom_timeout(self, mock_binance_client, mock_logger):
        """Should accept custom timeout"""
        loader = HistoricalDataLoader(
            binance_client=mock_binance_client,
            logger=mock_logger,
            timeout=30
        )

        assert loader.timeout == 30


# =============================================================================
# TEST fetch_candles
# =============================================================================

class TestFetchCandles:
    """Test fetch_candles() method"""

    @pytest.mark.asyncio
    async def test_fetches_requested_number_of_candles(
        self,
        loader,
        mock_binance_client,
        sample_binance_klines
    ):
        """Should fetch requested number of candles"""
        # Setup mock to return sample data
        mock_binance_client.futures_klines.return_value = sample_binance_klines

        # Fetch candles
        candles = await loader.fetch_candles(
            symbol="BTCUSDT",
            interval="1h",
            limit=5
        )

        # Should call API with correct params
        mock_binance_client.futures_klines.assert_called_once_with(
            symbol="BTCUSDT",
            interval="1h",
            limit=5
        )

        # Should return correct number of candles
        assert len(candles) == 5

        # All should be Candle objects
        assert all(isinstance(c, Candle) for c in candles)

    @pytest.mark.asyncio
    async def test_converts_binance_format_correctly(
        self,
        loader,
        mock_binance_client,
        base_timestamp
    ):
        """Should correctly convert Binance kline format to Candle"""
        # Single candle response
        kline = [
            base_timestamp,      # Open time
            "45000.00",         # Open
            "46000.00",         # High
            "44500.00",         # Low
            "45500.00",         # Close
            "123.45",           # Volume
            base_timestamp + 3599999,
            "5616750.00",
            500,
            "61.725",
            "2808375.00",
            "0"
        ]

        mock_binance_client.futures_klines.return_value = [kline]

        candles = await loader.fetch_candles("BTCUSDT", limit=1)

        # Should have 1 candle
        assert len(candles) == 1

        candle = candles[0]

        # Verify all fields
        assert candle.timestamp == base_timestamp
        assert candle.open == 45000.00
        assert candle.high == 46000.00
        assert candle.low == 44500.00
        assert candle.close == 45500.00
        assert candle.volume == 123.45

    @pytest.mark.asyncio
    async def test_returns_candles_sorted_by_timestamp(
        self,
        loader,
        mock_binance_client,
        sample_binance_klines
    ):
        """Should return candles in chronological order"""
        mock_binance_client.futures_klines.return_value = sample_binance_klines

        candles = await loader.fetch_candles("BTCUSDT", limit=5)

        # Should be sorted oldest to newest
        timestamps = [c.timestamp for c in candles]
        assert timestamps == sorted(timestamps)

    @pytest.mark.asyncio
    async def test_handles_api_error(
        self,
        loader,
        mock_binance_client
    ):
        """Should propagate API errors"""
        # Make API fail
        mock_binance_client.futures_klines.side_effect = Exception("API Error")

        # Should raise
        with pytest.raises(Exception, match="API Error"):
            await loader.fetch_candles("BTCUSDT", limit=100)


# =============================================================================
# TEST fetch_candles_since
# =============================================================================

class TestFetchCandlesSince:
    """Test fetch_candles_since() method"""

    @pytest.mark.asyncio
    async def test_fetches_from_start_time(
        self,
        loader,
        mock_binance_client,
        sample_binance_klines,
        base_timestamp
    ):
        """Should fetch candles from specified start time"""
        mock_binance_client.futures_klines.return_value = sample_binance_klines

        candles = await loader.fetch_candles_since(
            symbol="BTCUSDT",
            start_time=base_timestamp,
            interval="1h"
        )

        # Should call API with start_time
        mock_binance_client.futures_klines.assert_called_once_with(
            symbol="BTCUSDT",
            interval="1h",
            start_time=base_timestamp
        )

        # Should return candles
        assert len(candles) == 5

    @pytest.mark.asyncio
    async def test_respects_max_candles_limit(
        self,
        loader,
        mock_binance_client,
        base_timestamp
    ):
        """Should trim results if exceeding max_candles"""
        # Create 300 candles
        many_klines = []
        for i in range(300):
            timestamp = base_timestamp + (i * 3600000)
            many_klines.append([
                timestamp,
                "45000.00", "45500.00", "44500.00", "45250.00", "100.0",
                timestamp + 3599999, "4525000.00", 308, "50.0", "2262500.00", "0"
            ])

        mock_binance_client.futures_klines.return_value = many_klines

        # Fetch with max_candles=200
        candles = await loader.fetch_candles_since(
            symbol="BTCUSDT",
            start_time=base_timestamp,
            max_candles=200
        )

        # Should trim to 200
        assert len(candles) == 200

        # Should keep most recent (last 200)
        # First candle should be candle #100 (0-indexed)
        assert candles[0].timestamp == base_timestamp + (100 * 3600000)

    @pytest.mark.asyncio
    async def test_handles_empty_response(
        self,
        loader,
        mock_binance_client,
        base_timestamp
    ):
        """Should handle empty response gracefully"""
        # API returns empty list
        mock_binance_client.futures_klines.return_value = []

        candles = await loader.fetch_candles_since(
            symbol="BTCUSDT",
            start_time=base_timestamp
        )

        # Should return empty list
        assert candles == []

    @pytest.mark.asyncio
    async def test_handles_api_error(
        self,
        loader,
        mock_binance_client,
        base_timestamp
    ):
        """Should propagate API errors"""
        mock_binance_client.futures_klines.side_effect = Exception("Network error")

        with pytest.raises(Exception, match="Network error"):
            await loader.fetch_candles_since(
                symbol="BTCUSDT",
                start_time=base_timestamp
            )


# =============================================================================
# TEST PARSING
# =============================================================================

class TestKlineParsing:
    """Test _parse_kline() method"""

    def test_parses_valid_kline(self, base_timestamp):
        """Should parse valid kline correctly"""
        kline = [
            base_timestamp,
            "50000.00",  # open
            "51000.00",  # high
            "49000.00",  # low
            "50500.00",  # close
            "200.5",     # volume
            base_timestamp + 3599999,
            "10100000.00",
            1000,
            "100.25",
            "5050000.00",
            "0"
        ]

        # Call as static method
        candle = HistoricalDataLoader._parse_kline(kline)

        assert candle.timestamp == base_timestamp
        assert candle.open == 50000.00
        assert candle.high == 51000.00
        assert candle.low == 49000.00
        assert candle.close == 50500.00
        assert candle.volume == 200.5

    def test_converts_string_prices_to_float(self, base_timestamp):
        """Should convert string prices to float"""
        kline = [
            base_timestamp,
            "45123.456",    # String with decimals
            "45200.789",
            "45000.123",
            "45150.000",
            "99.999",
            base_timestamp + 3599999,
            "4515000.00", 308, "50.0", "2262500.00", "0"
        ]

        # Call as static method
        candle = HistoricalDataLoader._parse_kline(kline)

        # Should be exact floats
        assert candle.open == 45123.456
        assert candle.high == 45200.789
        assert candle.low == 45000.123
        assert candle.close == 45150.000
        assert candle.volume == 99.999


# =============================================================================
# TEST EDGE CASES
# =============================================================================

class TestEdgeCases:
    """Test edge cases and boundary conditions"""

    @pytest.mark.asyncio
    async def test_handles_single_candle(
        self,
        loader,
        mock_binance_client,
        base_timestamp
    ):
        """Should handle single candle response"""
        single_kline = [[
            base_timestamp,
            "45000.00", "45500.00", "44500.00", "45250.00", "100.0",
            base_timestamp + 3599999, "4525000.00", 308, "50.0", "2262500.00", "0"
        ]]

        mock_binance_client.futures_klines.return_value = single_kline

        candles = await loader.fetch_candles("BTCUSDT", limit=1)

        assert len(candles) == 1
        assert candles[0].close == 45250.00

    @pytest.mark.asyncio
    async def test_handles_max_limit(
        self,
        loader,
        mock_binance_client,
        base_timestamp
    ):
        """Should handle maximum Binance limit (1500)"""
        # Create 1500 candles
        max_klines = []
        for i in range(1500):
            timestamp = base_timestamp + (i * 3600000)
            max_klines.append([
                timestamp,
                "45000.00", "45500.00", "44500.00", "45250.00", "100.0",
                timestamp + 3599999, "4525000.00", 308, "50.0", "2262500.00", "0"
            ])

        mock_binance_client.futures_klines.return_value = max_klines

        candles = await loader.fetch_candles("BTCUSDT", limit=1500)

        # Should handle all 1500
        assert len(candles) == 1500

    @pytest.mark.asyncio
    async def test_different_intervals(
        self,
        loader,
        mock_binance_client,
        sample_binance_klines
    ):
        """Should work with different intervals"""
        mock_binance_client.futures_klines.return_value = sample_binance_klines

        # Test 1m interval
        await loader.fetch_candles("BTCUSDT", interval="1m", limit=5)

        # Should pass interval to API
        call_kwargs = mock_binance_client.futures_klines.call_args[1]
        assert call_kwargs['interval'] == "1m"

        # Test 1d interval
        mock_binance_client.futures_klines.reset_mock()
        await loader.fetch_candles("BTCUSDT", interval="1d", limit=5)

        call_kwargs = mock_binance_client.futures_klines.call_args[1]
        assert call_kwargs['interval'] == "1d"

    @pytest.mark.asyncio
    async def test_different_symbols(
        self,
        loader,
        mock_binance_client,
        sample_binance_klines
    ):
        """Should work with different trading symbols"""
        mock_binance_client.futures_klines.return_value = sample_binance_klines

        # Test ETHUSDT
        await loader.fetch_candles("ETHUSDT", limit=5)

        call_kwargs = mock_binance_client.futures_klines.call_args[1]
        assert call_kwargs['symbol'] == "ETHUSDT"


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
