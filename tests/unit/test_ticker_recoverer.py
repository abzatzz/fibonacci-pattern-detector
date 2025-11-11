"""
Unit Tests for TickerRecoverer

Tests the recovery logic for tickers after restart or disconnect.
Critical for system reliability and data consistency.

Test Coverage:
- Recovery strategy decisions
- Candle fetch calculations
- Old fiba handling (timeout logic)
- TickerDynamic creation
- Recovery execution
- Edge cases
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from collections import deque
import time

from core.ticker_recoverer import TickerRecoverer
from core.fiba_updater import FibaUpdater
from core.historical_data_loader import HistoricalDataLoader
from models.ticker_info import TickerInfo
from models.ticker_dynamic import TickerDynamic
from models.fiba import Fiba
from models.candle import Candle
from models.enums import Direction, FibaStatus, ExitReason, TickerStatus


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def mock_db_manager():
    """Mock database manager"""
    db = AsyncMock()
    db.load_latest_fibas = AsyncMock(return_value=(None, None))
    db.close_fiba = AsyncMock()
    return db


@pytest.fixture
def mock_historical_loader():
    """Mock historical data loader"""
    loader = AsyncMock(spec=HistoricalDataLoader)
    loader.fetch_candles = AsyncMock(return_value=[])
    loader.fetch_candles_since = AsyncMock(return_value=[])
    return loader


@pytest.fixture
def mock_logger():
    """Mock logger"""
    return MagicMock()


@pytest.fixture
def mock_fiba_updater():
    """Mock FibaUpdater"""
    updater = AsyncMock(spec=FibaUpdater)

    async def process_candle_mock(ticker_dynamic, candle):
        # Simple mock: just add candle and return ticker
        ticker_dynamic.add_or_update_candle(candle)
        return ticker_dynamic

    updater.process_candle = AsyncMock(side_effect=process_candle_mock)
    return updater


@pytest.fixture
def ticker_recoverer(mock_db_manager, mock_historical_loader, mock_logger):
    """TickerRecoverer instance with default config"""
    return TickerRecoverer(
        db_manager=mock_db_manager,
        historical_loader=mock_historical_loader,
        logger=mock_logger,
        initial_candles_count=200,
        max_recovery_candles=200,
        max_open_fiba_age_candles=900
    )


@pytest.fixture
def btc_ticker_info():
    """BTCUSDT ticker info"""
    return TickerInfo(
        symbol="BTCUSDT",
        price_precision=2,
        qty_precision=3
    )


@pytest.fixture
def sample_candles(base_timestamp):
    """Generate sample candles for testing"""
    candles = []
    for i in range(5):
        candles.append(Candle(
            timestamp=base_timestamp + (i * 3600000),  # 1 hour apart
            open=45000.0 + (i * 100),
            high=45200.0 + (i * 100),
            low=44800.0 + (i * 100),
            close=45100.0 + (i * 100),
            volume=100.0
        ))
    return candles


# =============================================================================
# TEST INITIALIZATION
# =============================================================================

class TestTickerRecovererInitialization:
    """Test TickerRecoverer initialization"""

    def test_creates_with_default_config(self, ticker_recoverer):
        """Should create with default configuration"""
        assert ticker_recoverer.initial_candles_count == 200
        assert ticker_recoverer.max_recovery_candles == 200
        assert ticker_recoverer.max_open_fiba_age_candles == 900

    def test_accepts_custom_config(self, mock_db_manager, mock_historical_loader, mock_logger):
        """Should accept custom configuration"""
        recoverer = TickerRecoverer(
            db_manager=mock_db_manager,
            historical_loader=mock_historical_loader,
            logger=mock_logger,
            initial_candles_count=300,
            max_recovery_candles=500,
            max_open_fiba_age_candles=1000
        )

        assert recoverer.initial_candles_count == 300
        assert recoverer.max_recovery_candles == 500
        assert recoverer.max_open_fiba_age_candles == 1000


# =============================================================================
# TEST RECOVERY STRATEGY - NO FIBAS
# =============================================================================

class TestRecoveryStrategyNoFibas:
    """Test recovery when no fibas exist in DB"""

    @pytest.mark.asyncio
    async def test_fetches_initial_candles_when_no_fibas(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            mock_historical_loader,
            sample_candles
    ):
        """Should fetch initial_candles_count when no fibas in DB"""
        # Setup: no fibas in DB
        ticker_recoverer.db_manager.load_latest_fibas.return_value = (None, None)
        mock_historical_loader.fetch_candles.return_value = sample_candles[:3]

        # Execute recovery
        result = await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should fetch initial_candles_count (200)
        mock_historical_loader.fetch_candles.assert_called_once_with(
            symbol="BTCUSDT",
            interval="1h",
            limit=200
        )

        # Should create TickerDynamic
        assert isinstance(result, TickerDynamic)
        assert result.symbol == "BTCUSDT"
        assert result.is_synced is True

    @pytest.mark.asyncio
    async def test_creates_new_fibas_when_none_exist(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            sample_candles
    ):
        """Should create new fibas when processing candles from scratch"""
        ticker_recoverer.db_manager.load_latest_fibas.return_value = (None, None)
        ticker_recoverer.historical_loader.fetch_candles.return_value = sample_candles

        result = await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should have both LONG and SHORT fibas
        assert result.long_fiba is not None
        assert result.short_fiba is not None
        assert result.long_fiba.direction == Direction.LONG
        assert result.short_fiba.direction == Direction.SHORT


# =============================================================================
# TEST RECOVERY STRATEGY - WITH FIBAS
# =============================================================================

class TestRecoveryStrategyWithFibas:
    """Test recovery when fibas exist in DB"""

    @pytest.mark.asyncio
    async def test_fetches_from_open_fiba_start_time(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            base_timestamp
    ):
        """Should fetch from open fiba start_time when fiba is young"""
        # Create open LONG fiba (young enough)
        long_fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.ACTIVE,
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=50,
            end_time=None  # OPEN
        )

        ticker_recoverer.db_manager.load_latest_fibas.return_value = (long_fiba, None)

        with patch('time.time', return_value=(base_timestamp + 100 * 3600000) / 1000):
            await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should fetch from start_time
        ticker_recoverer.historical_loader.fetch_candles_since.assert_called_once()
        call_args = ticker_recoverer.historical_loader.fetch_candles_since.call_args[1]
        assert call_args['start_time'] == base_timestamp

    @pytest.mark.asyncio
    async def test_closes_old_open_fiba(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            base_timestamp
    ):
        """Should close open fiba if older than max_open_fiba_age_candles"""
        # Create VERY old open fiba (1000 bars old, > 900 limit)
        old_fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.ACTIVE,
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=1000,
            end_time=None  # OPEN but too old
        )

        ticker_recoverer.db_manager.load_latest_fibas.return_value = (old_fiba, None)

        # Mock time to be 1000 hours later
        with patch('time.time', return_value=(base_timestamp + 1000 * 3600000) / 1000):
            await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should close the old fiba
        ticker_recoverer.db_manager.close_fiba.assert_called_once_with(
            fiba_id=old_fiba.fiba_id,
            reason=ExitReason.TIMEOUT
        )


# =============================================================================
# TEST CANDLE FETCH CALCULATION
# =============================================================================

class TestCandleFetchCalculation:
    """Test candle fetch amount calculations"""

    @pytest.mark.asyncio
    async def test_respects_max_recovery_candles_limit(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            base_timestamp
    ):
        """Should not fetch more than max_recovery_candles"""
        # Create closed fiba from long ago (500 bars ago)
        old_closed_fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.BAD_BEGIN,
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=10,
            end_time=base_timestamp + 10 * 3600000  # Closed 10 bars after start
        )

        ticker_recoverer.db_manager.load_latest_fibas.return_value = (old_closed_fiba, None)

        # Mock time to be 500 hours after close
        with patch('time.time', return_value=(old_closed_fiba.end_time + 500 * 3600000) / 1000):
            await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should limit to max_recovery_candles
        call_args = ticker_recoverer.historical_loader.fetch_candles_since.call_args[1]
        assert call_args['max_candles'] == 200  # max_recovery_candles


# =============================================================================
# TEST OLD FIBA HANDLING
# =============================================================================

class TestOldFibaHandling:
    """Test handling of old open fibas"""

    @pytest.mark.asyncio
    async def test_closes_both_directions_if_old(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            base_timestamp
    ):
        """Should close both LONG and SHORT if both are too old"""
        # Both fibas very old (1000 bars)
        old_long = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.ACTIVE,
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=1000,
            end_time=None
        )

        old_short = Fiba(
            fiba_id=f"BTCUSDT_SHORT_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.SHORT,
            status=FibaStatus.ACTIVE,
            start_price=50000.0,
            extremum_price=45000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=1000,
            end_time=None
        )

        ticker_recoverer.db_manager.load_latest_fibas.return_value = (old_long, old_short)

        with patch('time.time', return_value=(base_timestamp + 1000 * 3600000) / 1000):
            await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should close both
        assert ticker_recoverer.db_manager.close_fiba.call_count == 2

    @pytest.mark.asyncio
    async def test_keeps_young_open_fiba(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            base_timestamp
    ):
        """Should keep open fiba if within age limit"""
        # Young open fiba (50 bars old, < 900 limit)
        young_fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.ACTIVE,
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=50,
            end_time=None
        )

        ticker_recoverer.db_manager.load_latest_fibas.return_value = (young_fiba, None)

        with patch('time.time', return_value=(base_timestamp + 50 * 3600000) / 1000):
            await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should NOT close
        ticker_recoverer.db_manager.close_fiba.assert_not_called()


# =============================================================================
# TEST RECOVERY EXECUTION
# =============================================================================

class TestRecoveryExecution:
    """Test recovery execution flow"""

    @pytest.mark.asyncio
    async def test_processes_all_fetched_candles(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            sample_candles
    ):
        """Should process all fetched candles through FibaUpdater"""
        ticker_recoverer.db_manager.load_latest_fibas.return_value = (None, None)
        ticker_recoverer.historical_loader.fetch_candles.return_value = sample_candles

        await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should process each candle
        assert mock_fiba_updater.process_candle.call_count == len(sample_candles)

    @pytest.mark.asyncio
    async def test_marks_ticker_as_synced(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            sample_candles
    ):
        """Should mark ticker as synced after recovery"""
        ticker_recoverer.db_manager.load_latest_fibas.return_value = (None, None)
        ticker_recoverer.historical_loader.fetch_candles.return_value = sample_candles

        result = await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        assert result.is_synced is True

    @pytest.mark.asyncio
    async def test_adds_candles_to_recent_candles(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            sample_candles
    ):
        """Should add all candles to recent_candles deque"""
        ticker_recoverer.db_manager.load_latest_fibas.return_value = (None, None)
        ticker_recoverer.historical_loader.fetch_candles.return_value = sample_candles

        result = await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should have candles in recent_candles
        assert result.get_candle_count() > 0


# =============================================================================
# TEST EDGE CASES
# =============================================================================

class TestEdgeCases:
    """Test edge cases and boundary conditions"""

    @pytest.mark.asyncio
    async def test_handles_empty_candles_list(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater
    ):
        """Should handle case when historical loader returns empty list"""
        ticker_recoverer.db_manager.load_latest_fibas.return_value = (None, None)
        ticker_recoverer.historical_loader.fetch_candles.return_value = []

        result = await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should still create valid TickerDynamic
        assert isinstance(result, TickerDynamic)
        assert result.is_synced is True

    @pytest.mark.asyncio
    async def test_handles_one_fiba_none_other(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            base_timestamp
    ):
        """Should handle case when only one direction has fiba"""
        long_fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.ACTIVE,
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=10,
            end_time=None
        )

        # Only LONG, no SHORT
        ticker_recoverer.db_manager.load_latest_fibas.return_value = (long_fiba, None)

        with patch('time.time', return_value=(base_timestamp + 50 * 3600000) / 1000):
            result = await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should still have both directions
        assert result.long_fiba is not None
        assert result.short_fiba is not None

    @pytest.mark.asyncio
    async def test_handles_closed_fibas(
            self,
            ticker_recoverer,
            btc_ticker_info,
            mock_fiba_updater,
            base_timestamp
    ):
        """Should handle closed fibas correctly"""
        closed_fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.BAD_BEGIN,
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=5,
            end_time=base_timestamp + 5 * 3600000  # Closed
        )

        ticker_recoverer.db_manager.load_latest_fibas.return_value = (closed_fiba, None)

        with patch('time.time', return_value=(base_timestamp + 10 * 3600000) / 1000):
            result = await ticker_recoverer.recover_ticker(btc_ticker_info, mock_fiba_updater)

        # Should create new fibas (closed ones are not used)
        assert result.long_fiba is not None
        assert result.short_fiba is not None


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
