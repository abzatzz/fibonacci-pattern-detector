"""
Unit Tests for BinanceStreamFactory

Tests Binance WebSocket stream factory.
Critical for real-time data streaming.

Test Coverage:
- Initialization
- create_kline_stream() - WebSocket stream creation
- Stream configuration
- Error handling
- Edge cases
"""

import pytest
from unittest.mock import MagicMock, AsyncMock, patch, call

from services.binance_stream_factory import BinanceStreamFactory


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def mock_binance_client():
    """Mock Binance client"""
    return MagicMock()


@pytest.fixture
def mock_logger():
    """Mock logger"""
    return MagicMock()


@pytest.fixture
def stream_factory(mock_binance_client, mock_logger):
    """BinanceStreamFactory instance with mocks"""
    return BinanceStreamFactory(
        binance_client=mock_binance_client,
        logger=mock_logger
    )


@pytest.fixture
def mock_socket_manager():
    """Mock BinanceSocketManager"""
    mock_bsm = MagicMock()
    mock_bsm.futures_klines = MagicMock()
    return mock_bsm


# =============================================================================
# TEST INITIALIZATION
# =============================================================================

class TestBinanceStreamFactoryInitialization:
    """Test BinanceStreamFactory initialization"""

    def test_initializes_with_client_and_logger(
        self,
        mock_binance_client,
        mock_logger
    ):
        """Should initialize with binance client and logger"""
        factory = BinanceStreamFactory(
            binance_client=mock_binance_client,
            logger=mock_logger
        )

        assert factory.binance_client is mock_binance_client
        assert factory.logger is mock_logger

    def test_repr_returns_string(self, stream_factory):
        """Should return string representation"""
        result = repr(stream_factory)

        assert "BinanceStreamFactory" in result
        assert "client=" in result


# =============================================================================
# TEST CREATE KLINE STREAM
# =============================================================================

class TestCreateKlineStream:
    """Test create_kline_stream() method"""

    def test_creates_stream_with_default_interval(
        self,
        stream_factory
    ):
        """Should create kline stream with default 1h interval"""
        mock_stream = MagicMock()
        mock_socket_manager_instance = MagicMock()
        mock_socket_manager_instance.futures_klines.return_value = mock_stream

        with patch(
            'services.binance_stream_factory.BinanceSocketManager',
            return_value=mock_socket_manager_instance
        ):
            stream = stream_factory.create_kline_stream("BTCUSDT")

            # Should return the stream
            assert stream is mock_stream

            # Should call futures_klines with correct params
            mock_socket_manager_instance.futures_klines.assert_called_once_with(
                symbol="BTCUSDT",
                interval="1h"
            )

    def test_creates_stream_with_custom_interval(
        self,
        stream_factory
    ):
        """Should create kline stream with custom interval"""
        mock_stream = MagicMock()
        mock_socket_manager_instance = MagicMock()
        mock_socket_manager_instance.futures_klines.return_value = mock_stream

        with patch(
            'services.binance_stream_factory.BinanceSocketManager',
            return_value=mock_socket_manager_instance
        ):
            stream = stream_factory.create_kline_stream("ETHUSDT", "15m")

            # Should use custom interval
            mock_socket_manager_instance.futures_klines.assert_called_once_with(
                symbol="ETHUSDT",
                interval="15m"
            )

    def test_supports_different_symbols(
        self,
        stream_factory
    ):
        """Should support different trading symbols"""
        mock_stream = MagicMock()
        mock_socket_manager_instance = MagicMock()
        mock_socket_manager_instance.futures_klines.return_value = mock_stream

        symbols = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]

        with patch(
            'services.binance_stream_factory.BinanceSocketManager',
            return_value=mock_socket_manager_instance
        ):
            for symbol in symbols:
                stream = stream_factory.create_kline_stream(symbol)
                assert stream is mock_stream

            # Should have called for each symbol
            assert mock_socket_manager_instance.futures_klines.call_count == len(symbols)

    def test_supports_different_intervals(
        self,
        stream_factory
    ):
        """Should support different kline intervals"""
        mock_stream = MagicMock()
        mock_socket_manager_instance = MagicMock()
        mock_socket_manager_instance.futures_klines.return_value = mock_stream

        intervals = ["1m", "5m", "15m", "1h", "4h", "1d"]

        with patch(
            'services.binance_stream_factory.BinanceSocketManager',
            return_value=mock_socket_manager_instance
        ):
            for interval in intervals:
                stream = stream_factory.create_kline_stream("BTCUSDT", interval)
                assert stream is mock_stream

            # Should have called for each interval
            assert mock_socket_manager_instance.futures_klines.call_count == len(intervals)

    def test_logs_stream_creation(
        self,
        stream_factory,
        mock_logger,
        mock_socket_manager
    ):
        """Should log stream creation"""
        mock_stream = MagicMock()
        mock_socket_manager.futures_klines.return_value = mock_stream

        with patch(
            'services.binance_stream_factory.BinanceSocketManager',
            return_value=mock_socket_manager
        ):
            stream = stream_factory.create_kline_stream("BTCUSDT", "1h")

            # Should log creation
            assert mock_logger.debug.call_count >= 1

            # Check log messages
            log_calls = [str(call) for call in mock_logger.debug.call_args_list]
            log_text = " ".join(log_calls)

            assert "BTCUSDT" in log_text
            assert "1h" in log_text or "kline" in log_text.lower()


# =============================================================================
# TEST STREAM LIFECYCLE
# =============================================================================

class TestStreamLifecycle:
    """Test stream lifecycle and context manager"""

    def test_returns_async_context_manager(
        self,
        stream_factory
    ):
        """Should return async context manager"""
        mock_stream = MagicMock()
        mock_socket_manager_instance = MagicMock()
        mock_socket_manager_instance.futures_klines.return_value = mock_stream

        with patch(
            'services.binance_stream_factory.BinanceSocketManager',
            return_value=mock_socket_manager_instance
        ):
            stream = stream_factory.create_kline_stream("BTCUSDT")

            # Should return the stream (context manager)
            assert stream is mock_stream

    def test_creates_new_socket_manager_each_time(
        self,
        stream_factory
    ):
        """Should create new BinanceSocketManager for each call"""
        with patch(
            'services.binance_stream_factory.BinanceSocketManager'
        ) as mock_bsm_class:
            # Create multiple streams
            stream_factory.create_kline_stream("BTCUSDT")
            stream_factory.create_kline_stream("ETHUSDT")
            stream_factory.create_kline_stream("BNBUSDT")

            # Should create new manager each time
            assert mock_bsm_class.call_count == 3


# =============================================================================
# TEST ERROR HANDLING
# =============================================================================

class TestErrorHandling:
    """Test error handling"""

    def test_handles_socket_creation_error(
        self,
        stream_factory,
        mock_socket_manager
    ):
        """Should propagate errors from socket creation"""
        # Make futures_klines raise exception
        mock_socket_manager.futures_klines.side_effect = Exception("Connection error")

        with patch(
            'services.binance_stream_factory.BinanceSocketManager',
            return_value=mock_socket_manager
        ):
            # Should raise exception
            with pytest.raises(Exception, match="Connection error"):
                stream_factory.create_kline_stream("BTCUSDT")

    def test_handles_invalid_binance_client(self, mock_logger):
        """Should handle initialization with invalid client"""
        # Create factory with None client
        factory = BinanceStreamFactory(
            binance_client=None,
            logger=mock_logger
        )

        # Should initialize but fail when trying to create stream
        assert factory.binance_client is None


# =============================================================================
# TEST EDGE CASES
# =============================================================================

class TestEdgeCases:
    """Test edge cases and boundary conditions"""

    def test_handles_unusual_symbols(
        self,
        stream_factory,
        mock_socket_manager
    ):
        """Should handle unusual but valid symbols"""
        mock_stream = MagicMock()
        mock_socket_manager.futures_klines.return_value = mock_stream

        unusual_symbols = [
            "1000SHIBUSDT",  # Has number prefix
            "YGGUSDT",       # Short symbol
            "PEOPLEUSDT",    # Longer symbol
        ]

        with patch(
            'services.binance_stream_factory.BinanceSocketManager',
            return_value=mock_socket_manager
        ):
            for symbol in unusual_symbols:
                stream = stream_factory.create_kline_stream(symbol)
                assert stream is mock_stream

    def test_handles_case_sensitive_symbols(
        self,
        stream_factory,
        mock_socket_manager
    ):
        """Should preserve symbol case"""
        mock_stream = MagicMock()
        mock_socket_manager.futures_klines.return_value = mock_stream

        with patch(
            'services.binance_stream_factory.BinanceSocketManager',
            return_value=mock_socket_manager
        ):
            # Binance expects uppercase
            stream = stream_factory.create_kline_stream("BTCUSDT")

            # Should pass symbol as-is
            mock_socket_manager.futures_klines.assert_called_with(
                symbol="BTCUSDT",
                interval="1h"
            )

    def test_multiple_streams_for_same_symbol(
        self,
        stream_factory,
        mock_socket_manager
    ):
        """Should allow creating multiple streams for same symbol"""
        mock_stream = MagicMock()
        mock_socket_manager.futures_klines.return_value = mock_stream

        with patch(
            'services.binance_stream_factory.BinanceSocketManager',
            return_value=mock_socket_manager
        ):
            # Create multiple streams for same symbol
            stream1 = stream_factory.create_kline_stream("BTCUSDT", "1h")
            stream2 = stream_factory.create_kline_stream("BTCUSDT", "4h")
            stream3 = stream_factory.create_kline_stream("BTCUSDT", "1d")

            # Should create all
            assert mock_socket_manager.futures_klines.call_count == 3


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
