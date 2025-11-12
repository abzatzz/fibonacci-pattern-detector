"""
E2E Tests for System Workflows

End-to-End tests for key system workflows.
Tests REAL components working together.

Workflows tested:
- Recovery → Processing
- Multi-candle sequences  
- State transitions
- Error handling

Test Count: 4 E2E tests
"""

import pytest
import time
from unittest.mock import AsyncMock, MagicMock

from core.ticker_recoverer import TickerRecoverer
from core.fiba_updater import FibaUpdater
from core.historical_data_loader import HistoricalDataLoader
from models.ticker_info import TickerInfo
from models.fiba import Fiba
from models.candle import Candle
from models.enums import Direction, FibaStatus


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def mock_logger():
    """Mock logger"""
    return MagicMock()


@pytest.fixture
def mock_db_manager():
    """Mock DBManager"""
    db = AsyncMock()
    db.load_latest_fibas = AsyncMock(return_value=(None, None))
    db.save_fiba = AsyncMock()
    db.close_fiba = AsyncMock()
    return db


@pytest.fixture
def mock_binance_client():
    """Mock Binance client"""
    client = AsyncMock()
    client.futures_klines = AsyncMock()
    return client


@pytest.fixture
def ticker_info():
    """Sample ticker info"""
    return TickerInfo(
        symbol="BTCUSDT",
        price_precision=2,
        qty_precision=3
    )


@pytest.fixture
def base_timestamp():
    """Base timestamp"""
    return int(time.time() * 1000)


def create_mock_candles(count: int, base_timestamp: int, base_price: float = 45000.0):
    """Create mock Binance candles response"""
    candles = []
    for i in range(count):
        timestamp = base_timestamp - ((count - 1 - i) * 3600000)
        open_p = base_price + (i * 10)
        close_p = open_p + 50
        high_p = close_p + 20
        low_p = open_p - 10

        candles.append([
            timestamp, str(open_p), str(high_p), str(low_p), str(close_p),
            "100.0", timestamp + 3599999, str(int(close_p * 100)),
            1000, "50", str(int(close_p * 50)), "0"
        ])

    return candles


# =============================================================================
# E2E WORKFLOW TESTS
# =============================================================================

class TestE2EWorkflows:
    """End-to-end workflow tests"""

    @pytest.mark.asyncio
    async def test_complete_recovery_to_processing_workflow(
            self,
            ticker_info,
            mock_db_manager,
            mock_binance_client,
            mock_logger,
            base_timestamp
    ):
        """
        E2E: Complete workflow from recovery to processing

        Steps:
        1. Recover ticker (200 candles from history)
        2. Process 10 additional new candles
        3. Verify state updates throughout
        """
        # Mock 200 historical candles
        mock_binance_client.futures_klines.return_value = create_mock_candles(
            200, base_timestamp
        )

        # Create components
        historical_loader = HistoricalDataLoader(
            binance_client=mock_binance_client,
            logger=mock_logger
        )

        fiba_updater = FibaUpdater(
            db_manager=mock_db_manager,
            logger=mock_logger
        )

        recoverer = TickerRecoverer(
            db_manager=mock_db_manager,
            historical_loader=historical_loader,
            logger=mock_logger
        )

        # STEP 1: Recovery
        ticker_dynamic = await recoverer.recover_ticker(ticker_info, fiba_updater)

        assert ticker_dynamic is not None
        assert ticker_dynamic.symbol == "BTCUSDT"
        assert ticker_dynamic.long_fiba is not None
        assert ticker_dynamic.short_fiba is not None
        assert len(ticker_dynamic.recent_candles) >= 200

        # STEP 2: Process additional candles
        for i in range(10):
            timestamp = base_timestamp + (i * 3600000)
            candle = Candle(
                timestamp=timestamp,
                open=47000.0 + (i * 100),
                high=47200.0 + (i * 100),
                low=46900.0 + (i * 100),
                close=47100.0 + (i * 100),
                volume=100.0
            )

            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle
            )

        # STEP 3: Verify final state
        assert ticker_dynamic.long_fiba.bars_count > 0
        assert ticker_dynamic.short_fiba.bars_count > 0
        assert len(ticker_dynamic.recent_candles) >= 210

    @pytest.mark.asyncio
    async def test_recovery_with_active_fiba_then_continue(
            self,
            ticker_info,
            mock_db_manager,
            mock_binance_client,
            mock_logger,
            base_timestamp
    ):
        """
        E2E: Recovery with existing ACTIVE fiba, then continue processing

        Steps:
        1. Start with ACTIVE LONG fiba in database
        2. Recover (smart recovery from fiba start)
        3. Process new candles
        4. Verify LONG fiba continues, SHORT created
        """
        # Mock ACTIVE fiba in database
        active_long = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.ACTIVE,
            start_price=45000.0,
            extremum_price=48000.0,
            start_time=base_timestamp - (20 * 3600000),
            extremum_time=base_timestamp - (10 * 3600000),
            bars_count=10,
            percentage=6.67
        )

        mock_db_manager.load_latest_fibas.return_value = (active_long, None)

        # Mock 50 candles since fiba start
        mock_binance_client.futures_klines.return_value = create_mock_candles(
            50, base_timestamp, 48000.0
        )

        # Create components
        historical_loader = HistoricalDataLoader(
            binance_client=mock_binance_client,
            logger=mock_logger
        )

        fiba_updater = FibaUpdater(
            db_manager=mock_db_manager,
            logger=mock_logger
        )

        recoverer = TickerRecoverer(
            db_manager=mock_db_manager,
            historical_loader=historical_loader,
            logger=mock_logger
        )

        # Recovery
        ticker_dynamic = await recoverer.recover_ticker(ticker_info, fiba_updater)

        # Should have loaded existing LONG fiba
        assert ticker_dynamic.long_fiba.fiba_id == active_long.fiba_id
        assert ticker_dynamic.short_fiba is not None

        # Process new candles
        for i in range(5):
            timestamp = base_timestamp + (i * 3600000)
            candle = Candle(
                timestamp=timestamp,
                open=49000.0 + (i * 100),
                high=49200.0 + (i * 100),
                low=48900.0 + (i * 100),
                close=49100.0 + (i * 100),
                volume=100.0
            )

            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle
            )

        # LONG fiba should have more bars
        assert ticker_dynamic.long_fiba.bars_count >= active_long.bars_count

    @pytest.mark.asyncio
    async def test_process_large_candle_sequence(
            self,
            ticker_info,
            mock_db_manager,
            mock_binance_client,
            mock_logger,
            base_timestamp
    ):
        """
        E2E: Process large sequence of 100 candles

        Tests system stability with large sequences
        """
        # Recovery
        mock_binance_client.futures_klines.return_value = create_mock_candles(
            200, base_timestamp
        )

        historical_loader = HistoricalDataLoader(
            binance_client=mock_binance_client,
            logger=mock_logger
        )

        fiba_updater = FibaUpdater(
            db_manager=mock_db_manager,
            logger=mock_logger
        )

        recoverer = TickerRecoverer(
            db_manager=mock_db_manager,
            historical_loader=historical_loader,
            logger=mock_logger
        )

        ticker_dynamic = await recoverer.recover_ticker(ticker_info, fiba_updater)

        # Process 100 candles (alternating bullish/bearish)
        for i in range(100):
            timestamp = base_timestamp + (i * 3600000)

            if i % 2 == 0:
                # Bullish
                open_p = 47000.0 + (i * 50)
                close_p = open_p + 100
            else:
                # Bearish
                open_p = 47000.0 + (i * 50)
                close_p = open_p - 50

            candle = Candle(
                timestamp=timestamp,
                open=open_p,
                high=max(open_p, close_p) + 50,
                low=min(open_p, close_p) - 50,
                close=close_p,
                volume=100.0
            )

            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle
            )

        # Should handle all candles
        assert len(ticker_dynamic.recent_candles) >= 100
        assert ticker_dynamic.long_fiba.bars_count > 0
        assert ticker_dynamic.short_fiba.bars_count > 0

    @pytest.mark.asyncio
    async def test_api_error_handling(
            self,
            ticker_info,
            mock_db_manager,
            mock_binance_client,
            mock_logger
    ):
        """
        E2E: Handle API errors gracefully

        System should raise exception (expected behavior)
        """
        # Mock API error
        mock_binance_client.futures_klines.side_effect = Exception("API Error")

        historical_loader = HistoricalDataLoader(
            binance_client=mock_binance_client,
            logger=mock_logger
        )

        recoverer = TickerRecoverer(
            db_manager=mock_db_manager,
            historical_loader=historical_loader,
            logger=mock_logger
        )

        fiba_updater = FibaUpdater(
            db_manager=mock_db_manager,
            logger=mock_logger
        )

        # Should raise exception
        with pytest.raises(Exception, match="API Error"):
            await recoverer.recover_ticker(ticker_info, fiba_updater)


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
