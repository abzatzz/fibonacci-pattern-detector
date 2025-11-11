"""
Unit Tests for TickerTask - Simplified

Tests the INTEGRATION of all components in a single ticker actor.
Focus on testable behavior without complex async mock interactions.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock
from collections import deque

from core.ticker_task import TickerTask
from core.ticker_recoverer import TickerRecoverer
from core.fiba_updater import FibaUpdater
from models.ticker_info import TickerInfo
from models.ticker_dynamic import TickerDynamic
from models.fiba import Fiba
from models.enums import Direction, FibaStatus, TickerStatus


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def btc_ticker_info():
    """BTCUSDT ticker info"""
    return TickerInfo(
        symbol="BTCUSDT",
        price_precision=2,
        qty_precision=3
    )


@pytest.fixture
def mock_stream_factory():
    """Mock Binance stream factory"""
    factory = MagicMock()
    mock_stream = AsyncMock()
    mock_stream.close = AsyncMock()
    mock_stream.__aiter__ = MagicMock(return_value=iter([]))
    factory.create_kline_stream = MagicMock(return_value=mock_stream)
    return factory


@pytest.fixture
def mock_ticker_recoverer(base_timestamp):
    """Mock TickerRecoverer that returns valid TickerDynamic"""
    recoverer = AsyncMock(spec=TickerRecoverer)

    # Create valid recovered state
    long_fiba = Fiba(
        fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
        symbol="BTCUSDT",
        direction=Direction.LONG,
        status=FibaStatus.FORMING,
        start_price=45000.0,
        extremum_price=46000.0,
        start_time=base_timestamp,
        extremum_time=base_timestamp,
        percentage=2.22
    )

    short_fiba = Fiba(
        fiba_id=f"BTCUSDT_SHORT_{base_timestamp}",
        symbol="BTCUSDT",
        direction=Direction.SHORT,
        status=FibaStatus.FORMING,
        start_price=46000.0,
        extremum_price=45000.0,
        start_time=base_timestamp,
        extremum_time=base_timestamp,
        percentage=2.17
    )

    ticker_dynamic = TickerDynamic(
        symbol="BTCUSDT",
        status=TickerStatus.STREAMING,
        long_fiba=long_fiba,
        short_fiba=short_fiba,
        recent_candles=deque(maxlen=300),
        is_synced=True
    )

    recoverer.recover_ticker = AsyncMock(return_value=ticker_dynamic)
    return recoverer


@pytest.fixture
def mock_fiba_updater():
    """Mock FibaUpdater"""
    updater = AsyncMock(spec=FibaUpdater)

    # Return same ticker_dynamic (simplified)
    async def process_mock(ticker_dynamic, candle):
        ticker_dynamic.add_or_update_candle(candle)
        return ticker_dynamic

    updater.process_candle = AsyncMock(side_effect=process_mock)
    return updater


@pytest.fixture
def mock_db_manager():
    """Mock database manager"""
    db = AsyncMock()
    db.save_fiba = AsyncMock()
    db.close_fiba = AsyncMock()
    return db


@pytest.fixture
def mock_broadcast_callback():
    """Mock broadcast callback"""
    return AsyncMock()


@pytest.fixture
def mock_telegram_notifier():
    """Mock Telegram notifier"""
    notifier = AsyncMock()
    notifier.send_error = AsyncMock()
    return notifier


@pytest.fixture
def mock_logger():
    """Mock logger"""
    return MagicMock()


@pytest.fixture
def ticker_task(
    btc_ticker_info,
    mock_stream_factory,
    mock_ticker_recoverer,
    mock_fiba_updater,
    mock_db_manager,
    mock_broadcast_callback,
    mock_telegram_notifier,
    mock_logger
):
    """TickerTask instance with all mocks"""
    return TickerTask(
        ticker_info=btc_ticker_info,
        stream_factory=mock_stream_factory,
        ticker_recoverer=mock_ticker_recoverer,
        fiba_updater=mock_fiba_updater,
        db_manager=mock_db_manager,
        broadcast_callback=mock_broadcast_callback,
        telegram_notifier=mock_telegram_notifier,
        logger=mock_logger
    )


# =============================================================================
# TEST INITIALIZATION
# =============================================================================

class TestTickerTaskInitialization:
    """Test TickerTask initialization"""

    def test_initializes_with_correct_state(self, ticker_task):
        """Should initialize with correct initial state"""
        assert ticker_task.symbol == "BTCUSDT"
        assert ticker_task.ticker_dynamic is None
        assert ticker_task.stream is None
        assert ticker_task.stream_task is None
        assert ticker_task.running is False
        assert ticker_task.disconnect_time is None
        assert ticker_task.reconnect_attempts == 0

    def test_has_reconnect_delays_configured(self, ticker_task):
        """Should have reconnect delays configured"""
        assert len(ticker_task.reconnect_delays) > 0
        assert ticker_task.reconnect_delays[0] == 1  # First delay: 1s


# =============================================================================
# TEST LIFECYCLE - START
# =============================================================================

class TestTickerTaskStart:
    """Test ticker task start lifecycle"""

    @pytest.mark.asyncio
    async def test_start_performs_recovery(
        self,
        ticker_task,
        mock_ticker_recoverer
    ):
        """Should perform recovery on start"""
        await ticker_task.start()

        # Should call recoverer
        mock_ticker_recoverer.recover_ticker.assert_called_once()

        # Should have ticker_dynamic after recovery
        assert ticker_task.ticker_dynamic is not None

    @pytest.mark.asyncio
    async def test_start_creates_stream(
        self,
        ticker_task,
        mock_stream_factory
    ):
        """Should create WebSocket stream on start"""
        await ticker_task.start()

        # Should create stream
        mock_stream_factory.create_kline_stream.assert_called_once_with(
            symbol="BTCUSDT",
            interval="1h"
        )

        # Should have stream
        assert ticker_task.stream is not None

    @pytest.mark.asyncio
    async def test_start_sets_running_flag(self, ticker_task):
        """Should set running flag to True"""
        assert ticker_task.running is False

        await ticker_task.start()

        assert ticker_task.running is True


# =============================================================================
# TEST LIFECYCLE - STOP
# =============================================================================

class TestTickerTaskStop:
    """Test ticker task stop lifecycle"""

    @pytest.mark.asyncio
    async def test_stop_sets_running_flag_false(self, ticker_task):
        """Should set running flag to False"""
        await ticker_task.start()
        assert ticker_task.running is True

        await ticker_task.stop()

        assert ticker_task.running is False

    @pytest.mark.asyncio
    async def test_stop_closes_stream(self, ticker_task):
        """Should close WebSocket stream"""
        await ticker_task.start()
        mock_stream = ticker_task.stream

        await ticker_task.stop()

        # Should close stream
        mock_stream.close.assert_called_once()


# =============================================================================
# TEST MESSAGE PROCESSING
# =============================================================================

class TestMessageProcessing:
    """Test WebSocket message processing"""

    @pytest.mark.asyncio
    async def test_processes_closed_candle(
        self,
        ticker_task,
        mock_fiba_updater,
        base_timestamp
    ):
        """Should process closed candle through FibaUpdater"""
        await ticker_task.start()

        # Create kline message (closed candle)
        kline_msg = {
            'k': {
                't': base_timestamp,
                'o': '45000.00',
                'h': '46000.00',
                'l': '44500.00',
                'c': '45500.00',
                'v': '100.0',
                'x': True  # Closed!
            }
        }

        # Process message
        await ticker_task._on_kline_update(kline_msg)

        # Should call fiba_updater
        mock_fiba_updater.process_candle.assert_called_once()


# =============================================================================
# TEST ERROR HANDLING
# =============================================================================

class TestErrorHandling:
    """Test error handling"""

    @pytest.mark.asyncio
    async def test_handles_recovery_failure(
        self,
        ticker_task,
        mock_telegram_notifier
    ):
        """Should handle recovery failure gracefully"""
        # Make recovery fail
        ticker_task.ticker_recoverer.recover_ticker.side_effect = Exception("DB error")

        # Start should raise
        with pytest.raises(Exception, match="DB error"):
            await ticker_task.start()

        # Should set running to False
        assert ticker_task.running is False

        # Should notify Telegram
        mock_telegram_notifier.send_error.assert_called()

    @pytest.mark.asyncio
    async def test_handles_processing_error(
        self,
        ticker_task,
        mock_fiba_updater,
        base_timestamp
    ):
        """Should handle candle processing error"""
        await ticker_task.start()

        # Make processing fail
        mock_fiba_updater.process_candle.side_effect = Exception("Processing error")

        # Create message
        kline_msg = {
            'k': {
                't': base_timestamp,
                'o': '45000.00',
                'h': '46000.00',
                'l': '44500.00',
                'c': '45500.00',
                'v': '100.0',
                'x': True
            }
        }

        # Process should handle error
        await ticker_task._on_kline_update(kline_msg)

        # Ticker should stop
        assert ticker_task.running is False


# =============================================================================
# TEST EDGE CASES
# =============================================================================

class TestEdgeCases:
    """Test edge cases and boundary conditions"""

    @pytest.mark.asyncio
    async def test_handles_malformed_message(
        self,
        ticker_task,
        mock_fiba_updater
    ):
        """Should handle malformed WebSocket message"""
        await ticker_task.start()

        # Malformed message (no 'k' field)
        bad_msg = {'data': 'invalid'}

        # Should not crash
        await ticker_task._on_kline_update(bad_msg)

        # Should not process
        mock_fiba_updater.process_candle.assert_not_called()

    @pytest.mark.asyncio
    async def test_handles_stop_before_start(self, ticker_task):
        """Should handle stop when not started"""
        assert ticker_task.running is False

        # Should not crash
        await ticker_task.stop()

        assert ticker_task.running is False


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
