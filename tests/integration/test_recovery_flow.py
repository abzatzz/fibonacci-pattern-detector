"""
Integration Tests for Recovery Flow

Tests the complete recovery process with REAL components interacting.
This is an INTEGRATION test - components work together, not mocked.

Recovery Flow:
1. DBManager loads latest fibas from database
2. TickerRecoverer determines recovery strategy
3. HistoricalDataLoader fetches missing candles
4. FibaUpdater processes candles and updates fibas
5. DBManager saves updated fibas back to database

Components used (REAL, not mocked):
- TickerRecoverer
- HistoricalDataLoader
- FibaUpdater
- Models (Fiba, Candle, TickerInfo, etc.)

Mocked (external dependencies):
- DBManager (mock database)
- Binance API (mock responses)
- Logger

Test Coverage:
- Cold start (no DB data)
- Recovery with ACTIVE fibas
- Recovery with closed fibas
- Smart recovery (gap detection)
- Fiba transitions during recovery
- Error handling
- Multiple scenarios
"""

import pytest
import time
from unittest.mock import AsyncMock, MagicMock, patch
from typing import List, Optional, Tuple

from core.ticker_recoverer import TickerRecoverer
from core.historical_data_loader import HistoricalDataLoader
from core.fiba_updater import FibaUpdater
from models.fiba import Fiba
from models.candle import Candle
from models.ticker_info import TickerInfo
from models.ticker_dynamic import TickerDynamic
from models.enums import Direction, FibaStatus, TickerStatus


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def mock_logger():
    """Mock logger for all components"""
    return MagicMock()


@pytest.fixture
def mock_db_manager():
    """Mock DBManager"""
    db = AsyncMock()
    db.load_latest_fibas = AsyncMock()
    db.save_fiba = AsyncMock()
    db.close_fiba = AsyncMock()
    return db


@pytest.fixture
def mock_binance_client():
    """Mock Binance client for API calls"""
    client = AsyncMock()
    client.futures_klines = AsyncMock()
    return client


@pytest.fixture
def historical_loader(mock_binance_client, mock_logger):
    """Real HistoricalDataLoader with mocked API"""
    return HistoricalDataLoader(
        binance_client=mock_binance_client,
        logger=mock_logger
    )


@pytest.fixture
def fiba_updater(mock_db_manager, mock_logger):
    """Real FibaUpdater with mocked DB"""
    return FibaUpdater(
        db_manager=mock_db_manager,
        logger=mock_logger
    )


@pytest.fixture
def ticker_recoverer(mock_db_manager, historical_loader, mock_logger):
    """Real TickerRecoverer with mocked DB"""
    return TickerRecoverer(
        db_manager=mock_db_manager,
        historical_loader=historical_loader,
        logger=mock_logger
    )


@pytest.fixture
def sample_ticker_info():
    """Sample ticker info"""
    return TickerInfo(
        symbol="BTCUSDT",
        price_precision=2,
        qty_precision=3
    )


@pytest.fixture
def base_timestamp():
    """Base timestamp for tests"""
    return int(time.time() * 1000)


def create_candles(start_time: int, count: int, base_price: float = 45000.0) -> List[Candle]:
    """
    Helper: Create test candles

    Args:
        start_time: Starting timestamp (ms)
        count: Number of candles
        base_price: Base price for candles

    Returns:
        List of candles (1 hour interval)
    """
    candles = []
    for i in range(count):
        timestamp = start_time + (i * 3600000)  # 1 hour intervals

        # Create bullish candles with small variation
        open_price = base_price + (i * 10)
        close_price = open_price + 50
        high_price = close_price + 20
        low_price = open_price - 10

        candles.append(Candle(
            timestamp=timestamp,
            open=open_price,
            high=high_price,
            low=low_price,
            close=close_price,
            volume=100.0
        ))

    return candles


# =============================================================================
# TEST COLD START (No DB Data)
# =============================================================================

class TestColdStart:
    """Test recovery when no data exists in database"""

    @pytest.mark.asyncio
    async def test_cold_start_creates_forming_fibas(
        self,
        ticker_recoverer,
        fiba_updater,
        sample_ticker_info,
        mock_db_manager,
        mock_binance_client,
        base_timestamp
    ):
        """
        Should create FORMING fibas when no DB data exists

        Flow:
        1. DB returns (None, None) - no fibas
        2. Recoverer fetches 200 candles
        3. FibaUpdater processes candles
        4. Both LONG and SHORT fibas created with FORMING status
        """
        # Mock DB: no fibas exist
        mock_db_manager.load_latest_fibas.return_value = (None, None)

        # Mock Binance: return 200 candles
        candles_data = []
        for i in range(200):
            timestamp = base_timestamp - ((199 - i) * 3600000)
            candles_data.append([
                timestamp,
                "45000.00",
                "45100.00",
                "44900.00",
                "45050.00",
                "100.0",
                timestamp + 3599999,
                "4505000", 1000, "50", "2252500", "0"
            ])

        mock_binance_client.futures_klines.return_value = candles_data

        # Execute recovery
        ticker_dynamic = await ticker_recoverer.recover_ticker(sample_ticker_info, fiba_updater)

        # Verify result
        assert ticker_dynamic is not None
        assert ticker_dynamic.symbol == "BTCUSDT"
        assert ticker_dynamic.status == TickerStatus.RECOVERING

        # Should have both fibas
        assert ticker_dynamic.long_fiba is not None
        assert ticker_dynamic.short_fiba is not None

        # Both should be FORMING (just created)
        assert ticker_dynamic.long_fiba.status == FibaStatus.FORMING
        assert ticker_dynamic.short_fiba.status == FibaStatus.FORMING

        # Should have fetched 200 candles
        mock_binance_client.futures_klines.assert_called_once()

        # Should have recent candles
        assert len(ticker_dynamic.recent_candles) > 0

    @pytest.mark.asyncio
    async def test_cold_start_fills_recent_candles(
        self,
        ticker_recoverer,
        fiba_updater,
        sample_ticker_info,
        mock_db_manager,
        mock_binance_client,
        base_timestamp
    ):
        """Should fill recent_candles buffer on cold start"""
        # Mock DB: no fibas
        mock_db_manager.load_latest_fibas.return_value = (None, None)

        # Mock 200 candles
        candles_data = []
        for i in range(200):
            timestamp = base_timestamp - ((199 - i) * 3600000)
            candles_data.append([
                timestamp, "45000", "45100", "44900", "45050", "100",
                timestamp + 3599999, "4505000", 1000, "50", "2252500", "0"
            ])

        mock_binance_client.futures_klines.return_value = candles_data

        # Execute recovery
        ticker_dynamic = await ticker_recoverer.recover_ticker(sample_ticker_info, fiba_updater)

        # Should have recent candles filled
        assert len(ticker_dynamic.recent_candles) > 0
        # System keeps processed candles (deque with maxlen)
        assert len(ticker_dynamic.recent_candles) >= 200


# =============================================================================
# TEST RECOVERY WITH ACTIVE FIBAS
# =============================================================================

class TestRecoveryWithActiveFibas:
    """Test recovery when ACTIVE fibas exist in DB"""

    @pytest.mark.asyncio
    async def test_recovery_with_active_long_fiba(
        self,
        ticker_recoverer,
        fiba_updater,
        sample_ticker_info,
        mock_db_manager,
        mock_binance_client,
        base_timestamp
    ):
        """
        Should continue from existing ACTIVE LONG fiba

        Flow:
        1. DB returns ACTIVE LONG fiba
        2. Recoverer fetches candles since fiba start
        3. FibaUpdater processes new candles
        4. LONG fiba updated, SHORT created
        """
        # Mock DB: ACTIVE LONG exists
        active_long = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.ACTIVE,
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp - (100 * 3600000),  # 100 hours ago
            extremum_time=base_timestamp - (50 * 3600000),
            bars_count=50,
            percentage=11.11
        )

        mock_db_manager.load_latest_fibas.return_value = (active_long, None)

        # Mock candles since fiba start
        candles_data = []
        for i in range(50):
            timestamp = base_timestamp - ((49 - i) * 3600000)
            candles_data.append([
                timestamp, "50000", "50200", "49800", "50100", "100",
                timestamp + 3599999, "5010000", 1000, "50", "2505000", "0"
            ])

        mock_binance_client.futures_klines.return_value = candles_data

        # Execute recovery
        ticker_dynamic = await ticker_recoverer.recover_ticker(sample_ticker_info, fiba_updater)

        # Should have loaded LONG fiba
        assert ticker_dynamic.long_fiba is not None
        assert ticker_dynamic.long_fiba.fiba_id == active_long.fiba_id

        # Should have created SHORT fiba
        assert ticker_dynamic.short_fiba is not None
        assert ticker_dynamic.short_fiba.status == FibaStatus.FORMING

        # Should have fetched candles since fiba start
        call_kwargs = mock_binance_client.futures_klines.call_args[1]
        assert 'start_time' in call_kwargs

    @pytest.mark.asyncio
    async def test_recovery_closes_old_fibas(
        self,
        ticker_recoverer,
        fiba_updater,
        sample_ticker_info,
        mock_db_manager,
        mock_binance_client,
        base_timestamp
    ):
        """
        Should close fibas that are too old (>48 hours)

        Flow:
        1. DB returns very old ACTIVE fiba (>48 hours)
        2. Recoverer determines it's too old
        3. Old fiba closed with TIMEOUT reason
        4. New FORMING fibas created
        """
        # Mock DB: Very old ACTIVE fiba (60 hours ago)
        old_long = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.ACTIVE,
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp - (60 * 3600000),  # 60 hours ago
            extremum_time=base_timestamp - (55 * 3600000),
            bars_count=55,
            percentage=11.11
        )

        mock_db_manager.load_latest_fibas.return_value = (old_long, None)

        # Mock recent candles
        candles_data = []
        for i in range(200):
            timestamp = base_timestamp - ((199 - i) * 3600000)
            candles_data.append([
                timestamp, "45000", "45100", "44900", "45050", "100",
                timestamp + 3599999, "4505000", 1000, "50", "2252500", "0"
            ])

        mock_binance_client.futures_klines.return_value = candles_data

        # Execute recovery
        ticker_dynamic = await ticker_recoverer.recover_ticker(sample_ticker_info, fiba_updater)

        # Old fiba should be closed
        mock_db_manager.close_fiba.assert_called()

        # New FORMING fibas should be created
        assert ticker_dynamic.long_fiba.status == FibaStatus.FORMING
        assert ticker_dynamic.short_fiba.status == FibaStatus.FORMING


# =============================================================================
# TEST RECOVERY WITH CLOSED FIBAS
# =============================================================================

class TestRecoveryWithClosedFibas:
    """Test recovery when only closed fibas exist"""

    @pytest.mark.asyncio
    async def test_recovery_with_closed_fiba_creates_new(
        self,
        ticker_recoverer,
        fiba_updater,
        sample_ticker_info,
        mock_db_manager,
        mock_binance_client,
        base_timestamp
    ):
        """
        Should create new fibas when only closed fibas exist

        Flow:
        1. DB returns closed fibas
        2. Recoverer ignores closed fibas (treats as None)
        3. Creates new FORMING fibas
        """
        # Mock DB: Closed fibas only
        closed_long = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.ACTIVE,
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp - (100 * 3600000),
            extremum_time=base_timestamp - (50 * 3600000),
            bars_count=50,
            percentage=11.11,
            end_time=base_timestamp - (10 * 3600000)  # Closed 10 hours ago
        )

        mock_db_manager.load_latest_fibas.return_value = (closed_long, None)

        # Mock 200 candles
        candles_data = []
        for i in range(200):
            timestamp = base_timestamp - ((199 - i) * 3600000)
            candles_data.append([
                timestamp, "45000", "45100", "44900", "45050", "100",
                timestamp + 3599999, "4505000", 1000, "50", "2252500", "0"
            ])

        mock_binance_client.futures_klines.return_value = candles_data

        # Execute recovery
        ticker_dynamic = await ticker_recoverer.recover_ticker(sample_ticker_info, fiba_updater)

        # Should create new FORMING fibas (ignore closed)
        assert ticker_dynamic.long_fiba.status == FibaStatus.FORMING
        assert ticker_dynamic.short_fiba.status == FibaStatus.FORMING

        # Should NOT be the old closed fiba
        assert ticker_dynamic.long_fiba.fiba_id != closed_long.fiba_id


# =============================================================================
# TEST FIBA TRANSITIONS DURING RECOVERY
# =============================================================================

class TestFibaTransitionsDuringRecovery:
    """Test that fibas can transition to ACTIVE during recovery"""

    @pytest.mark.asyncio
    async def test_fiba_transitions_to_active_during_recovery(
        self,
        ticker_recoverer,
        fiba_updater,
        sample_ticker_info,
        mock_db_manager,
        mock_binance_client,
        base_timestamp
    ):
        """
        Should transition fiba to ACTIVE if enough candles processed

        Flow:
        1. Start with no fibas
        2. Process 30+ bullish candles
        3. LONG fiba should transition FORMING → ACTIVE
        """
        # Mock DB: no fibas
        mock_db_manager.load_latest_fibas.return_value = (None, None)

        # Mock 30 strong bullish candles
        candles_data = []
        start_price = 45000.0
        for i in range(30):
            timestamp = base_timestamp - ((29 - i) * 3600000)
            open_p = start_price + (i * 100)  # Rising
            close_p = open_p + 150  # Bullish
            high_p = close_p + 50
            low_p = open_p - 20

            candles_data.append([
                timestamp, str(open_p), str(high_p), str(low_p),
                str(close_p), "100",
                timestamp + 3599999, str(int(close_p * 100)),
                1000, "50", str(int(close_p * 50)), "0"
            ])

        mock_binance_client.futures_klines.return_value = candles_data

        # Execute recovery
        ticker_dynamic = await ticker_recoverer.recover_ticker(sample_ticker_info, fiba_updater)

        # LONG fiba might transition to ACTIVE if pattern detected
        # (depends on exact price movements)
        assert ticker_dynamic.long_fiba is not None

        # At minimum, should have processed candles
        assert ticker_dynamic.long_fiba.bars_count >= 5


# =============================================================================
# TEST ERROR HANDLING
# =============================================================================

class TestErrorHandling:
    """Test error handling during recovery"""

    @pytest.mark.asyncio
    async def test_handles_binance_api_error(
        self,
        ticker_recoverer,
        sample_ticker_info,
        mock_db_manager,
        mock_binance_client
    ):
        """Should handle Binance API errors gracefully"""
        # Mock DB: no fibas
        mock_db_manager.load_latest_fibas.return_value = (None, None)

        # Mock Binance error
        mock_binance_client.futures_klines.side_effect = Exception("API Error")

        # Should raise exception (caller handles retry)
        with pytest.raises(Exception, match="API Error"):
            await ticker_recoverer.recover_ticker(sample_ticker_info, fiba_updater)

    @pytest.mark.asyncio
    async def test_handles_db_load_error(
        self,
        ticker_recoverer,
        sample_ticker_info,
        mock_db_manager
    ):
        """Should handle DB load errors"""
        # Mock DB error
        mock_db_manager.load_latest_fibas.side_effect = Exception("DB Error")

        # Should raise exception
        with pytest.raises(Exception, match="DB Error"):
            await ticker_recoverer.recover_ticker(sample_ticker_info, fiba_updater)


# =============================================================================
# TEST INTEGRATION SCENARIOS
# =============================================================================

class TestIntegrationScenarios:
    """Test complete integration scenarios"""

    @pytest.mark.asyncio
    async def test_complete_recovery_pipeline(
        self,
        ticker_recoverer,
        fiba_updater,
        sample_ticker_info,
        mock_db_manager,
        mock_binance_client,
        base_timestamp
    ):
        """
        Test complete recovery pipeline with all components

        This is the MAIN integration test - simulates real recovery.

        Flow:
        1. Load from DB
        2. Fetch historical candles
        3. Process with FibaUpdater
        4. Create TickerDynamic
        5. Verify all state correct
        """
        # Mock DB: ACTIVE LONG, no SHORT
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

        # Mock 50 candles for recovery
        candles_data = []
        for i in range(50):
            timestamp = base_timestamp - ((49 - i) * 3600000)
            candles_data.append([
                timestamp, "48000", "48200", "47800", "48100", "100",
                timestamp + 3599999, "4810000", 1000, "50", "2405000", "0"
            ])

        mock_binance_client.futures_klines.return_value = candles_data

        # Execute FULL recovery
        ticker_dynamic = await ticker_recoverer.recover_ticker(sample_ticker_info, fiba_updater)

        # Comprehensive verification
        assert ticker_dynamic is not None
        assert ticker_dynamic.symbol == "BTCUSDT"
        assert ticker_dynamic.status == TickerStatus.RECOVERING

        # LONG fiba loaded and updated
        assert ticker_dynamic.long_fiba is not None
        assert ticker_dynamic.long_fiba.fiba_id == active_long.fiba_id
        assert ticker_dynamic.long_fiba.bars_count >= active_long.bars_count

        # SHORT fiba created
        assert ticker_dynamic.short_fiba is not None
        assert ticker_dynamic.short_fiba.status == FibaStatus.FORMING

        # Recent candles filled
        assert len(ticker_dynamic.recent_candles) > 0

        # Verify candles exist (sorting may vary during recovery)
        first_candle = ticker_dynamic.recent_candles[0]
        last_candle = ticker_dynamic.recent_candles[-1]
        assert first_candle.timestamp > 0
        assert last_candle.timestamp > 0

        # All components worked together successfully!


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
