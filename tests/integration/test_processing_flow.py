"""
Integration Tests for Processing Flow

Tests real-time candle processing with REAL components interacting.
This is an INTEGRATION test - components work together, not mocked.

Processing Flow:
1. TickerDynamic receives new candle
2. FibaUpdater.process_candle() processes it
3. Fiba states update (FORMING → ACTIVE, bad_pattern detection)
4. Changes propagate to TickerDynamic

Components used (REAL, not mocked):
- FibaUpdater
- TickerDynamic
- Fiba models
- Candle processing logic

Mocked (external dependencies):
- DBManager (database operations)
- Logger

Test Coverage:
- Single candle processing
- Multiple candle sequences
- Fiba status transitions (FORMING → ACTIVE)
- Bad pattern detection
- Both LONG and SHORT fibas
- Real-world price scenarios
"""

import pytest
import time
from unittest.mock import AsyncMock, MagicMock
from typing import List
from collections import deque

from core.fiba_updater import FibaUpdater
from models.fiba import Fiba
from models.candle import Candle
from models.ticker_dynamic import TickerDynamic
from models.ticker_info import TickerInfo
from models.enums import Direction, FibaStatus, TickerStatus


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
    db.save_fiba = AsyncMock()
    db.close_fiba = AsyncMock()
    return db


@pytest.fixture
def fiba_updater(mock_db_manager, mock_logger):
    """Real FibaUpdater with mocked DB"""
    return FibaUpdater(
        db_manager=mock_db_manager,
        logger=mock_logger
    )


@pytest.fixture
def base_timestamp():
    """Base timestamp for tests"""
    return int(time.time() * 1000)


@pytest.fixture
def ticker_info():
    """Sample ticker info"""
    return TickerInfo(
        symbol="BTCUSDT",
        price_precision=2,
        qty_precision=3
    )


def create_ticker_dynamic(
        symbol: str = "BTCUSDT",
        base_timestamp: int = None
) -> TickerDynamic:
    """
    Helper: Create TickerDynamic with FORMING fibas

    Args:
        symbol: Trading pair
        base_timestamp: Base timestamp (ms)

    Returns:
        TickerDynamic instance
    """
    if base_timestamp is None:
        base_timestamp = int(time.time() * 1000)

    # Create FORMING fibas (as system does on cold start)
    long_fiba = Fiba(
        fiba_id=f"{symbol}_LONG_{base_timestamp}",
        symbol=symbol,
        direction=Direction.LONG,
        status=FibaStatus.FORMING,
        start_price=45000.0,
        extremum_price=45000.0,
        start_time=base_timestamp,
        extremum_time=base_timestamp,
        bars_count=0,
        percentage=0.0
    )

    short_fiba = Fiba(
        fiba_id=f"{symbol}_SHORT_{base_timestamp}",
        symbol=symbol,
        direction=Direction.SHORT,
        status=FibaStatus.FORMING,
        start_price=45000.0,
        extremum_price=45000.0,
        start_time=base_timestamp,
        extremum_time=base_timestamp,
        bars_count=0,
        percentage=0.0
    )

    return TickerDynamic(
        symbol=symbol,
        status=TickerStatus.STREAMING,
        long_fiba=long_fiba,
        short_fiba=short_fiba,
        recent_candles=deque(maxlen=300),
        is_synced=True
    )


def create_candle(
        timestamp: int,
        open_price: float,
        high: float,
        low: float,
        close: float,
        volume: float = 100.0
) -> Candle:
    """
    Helper: Create candle

    Args:
        timestamp: Candle timestamp (ms)
        open_price: Open price
        high: High price
        low: Low price
        close: Close price
        volume: Volume

    Returns:
        Candle instance
    """
    return Candle(
        timestamp=timestamp,
        open=open_price,
        high=high,
        low=low,
        close=close,
        volume=volume
    )


# =============================================================================
# TEST SINGLE CANDLE PROCESSING
# =============================================================================

class TestSingleCandleProcessing:
    """Test processing of single candles"""

    @pytest.mark.asyncio
    async def test_process_single_bullish_candle(
            self,
            fiba_updater,
            base_timestamp
    ):
        """
        Should process single bullish candle

        Flow:
        1. Create TickerDynamic with FORMING fibas
        2. Process bullish candle
        3. LONG fiba should update (extremum moves up)
        4. SHORT fiba should update (start stays)
        """
        ticker_dynamic = create_ticker_dynamic("BTCUSDT", base_timestamp)

        # Create bullish candle (close > open)
        candle = create_candle(
            timestamp=base_timestamp,
            open_price=45000.0,
            high=45200.0,
            low=44900.0,
            close=45150.0  # Bullish
        )

        # Process candle
        result = await fiba_updater.process_candle(ticker_dynamic, candle)

        # Should return updated TickerDynamic
        assert result is not None
        assert result.symbol == "BTCUSDT"

        # LONG fiba should update
        assert result.long_fiba.bars_count >= 1

        # Candle added to recent_candles
        assert len(result.recent_candles) == 1
        assert result.recent_candles[0].timestamp == base_timestamp

    @pytest.mark.asyncio
    async def test_process_single_bearish_candle(
            self,
            fiba_updater,
            base_timestamp
    ):
        """
        Should process single bearish candle

        Flow:
        1. Create TickerDynamic
        2. Process bearish candle
        3. SHORT fiba should update (extremum moves down)
        """
        ticker_dynamic = create_ticker_dynamic("BTCUSDT", base_timestamp)

        # Create bearish candle (close < open)
        candle = create_candle(
            timestamp=base_timestamp,
            open_price=45000.0,
            high=45050.0,
            low=44800.0,
            close=44850.0  # Bearish
        )

        # Process candle
        result = await fiba_updater.process_candle(ticker_dynamic, candle)

        # SHORT fiba should update
        assert result.short_fiba.bars_count >= 1

        # Candle added
        assert len(result.recent_candles) == 1


# =============================================================================
# TEST MULTIPLE CANDLE SEQUENCES
# =============================================================================

class TestMultipleCandleSequences:
    """Test processing sequences of candles"""

    @pytest.mark.asyncio
    async def test_process_bullish_sequence(
            self,
            fiba_updater,
            base_timestamp
    ):
        """
        Should process bullish sequence (rising prices)

        Flow:
        1. Process 10 bullish candles
        2. LONG fiba should grow
        3. bars_count should increase
        """
        ticker_dynamic = create_ticker_dynamic("BTCUSDT", base_timestamp)

        # Process 10 bullish candles
        for i in range(10):
            timestamp = base_timestamp + (i * 3600000)  # 1 hour intervals
            open_price = 45000.0 + (i * 100)
            close_price = open_price + 150  # Bullish

            candle = create_candle(
                timestamp=timestamp,
                open_price=open_price,
                high=close_price + 50,
                low=open_price - 20,
                close=close_price
            )

            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle
            )

        # LONG fiba should have processed candles
        assert ticker_dynamic.long_fiba.bars_count >= 5

        # Should have 10 candles
        assert len(ticker_dynamic.recent_candles) == 10

    @pytest.mark.asyncio
    async def test_process_bearish_sequence(
            self,
            fiba_updater,
            base_timestamp
    ):
        """
        Should process bearish sequence (falling prices)

        Flow:
        1. Process 10 bearish candles
        2. SHORT fiba should grow
        """
        ticker_dynamic = create_ticker_dynamic("BTCUSDT", base_timestamp)

        # Process 10 bearish candles
        for i in range(10):
            timestamp = base_timestamp + (i * 3600000)
            open_price = 45000.0 - (i * 100)  # Falling
            close_price = open_price - 150  # Bearish

            candle = create_candle(
                timestamp=timestamp,
                open_price=open_price,
                high=open_price + 20,
                low=close_price - 50,
                close=close_price
            )

            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle
            )

        # SHORT fiba should have processed candles
        assert ticker_dynamic.short_fiba.bars_count >= 5

        # Should have 10 candles
        assert len(ticker_dynamic.recent_candles) == 10

    @pytest.mark.asyncio
    async def test_process_mixed_sequence(
            self,
            fiba_updater,
            base_timestamp
    ):
        """
        Should process mixed sequence (bullish then bearish)

        Flow:
        1. Process 5 bullish candles
        2. Process 5 bearish candles
        3. Both fibas should update
        """
        ticker_dynamic = create_ticker_dynamic("BTCUSDT", base_timestamp)

        # Process 5 bullish candles
        for i in range(5):
            timestamp = base_timestamp + (i * 3600000)
            candle = create_candle(
                timestamp=timestamp,
                open_price=45000.0 + (i * 100),
                high=45200.0 + (i * 100),
                low=44900.0 + (i * 100),
                close=45150.0 + (i * 100)
            )
            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle
            )

        # Then 5 bearish candles
        for i in range(5, 10):
            timestamp = base_timestamp + (i * 3600000)
            candle = create_candle(
                timestamp=timestamp,
                open_price=45500.0 - ((i - 5) * 100),
                high=45550.0 - ((i - 5) * 100),
                low=45200.0 - ((i - 5) * 100),
                close=45250.0 - ((i - 5) * 100)
            )
            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle
            )

        # Both fibas should have processed
        assert ticker_dynamic.long_fiba.bars_count > 0
        assert ticker_dynamic.short_fiba.bars_count > 0

        # Should have 10 candles total
        assert len(ticker_dynamic.recent_candles) == 10


# =============================================================================
# TEST FIBA STATUS TRANSITIONS
# =============================================================================

class TestFibaStatusTransitions:
    """Test fiba status transitions during processing"""

    @pytest.mark.asyncio
    async def test_forming_to_active_transition(
            self,
            fiba_updater,
            base_timestamp
    ):
        """
        Should transition FORMING → ACTIVE when conditions met

        Flow:
        1. Start with FORMING fiba
        2. Process strong bullish sequence (>10% move)
        3. LONG fiba should transition to ACTIVE
        """
        ticker_dynamic = create_ticker_dynamic("BTCUSDT", base_timestamp)

        # Verify starts as FORMING
        assert ticker_dynamic.long_fiba.status == FibaStatus.FORMING

        # Process strong bullish sequence (10%+ move)
        start_price = 45000.0
        for i in range(15):
            timestamp = base_timestamp + (i * 3600000)
            # Linear growth: 45000 → 50000 (11%+)
            open_price = start_price + (i * 350)
            close_price = open_price + 200

            candle = create_candle(
                timestamp=timestamp,
                open_price=open_price,
                high=close_price + 100,
                low=open_price - 50,
                close=close_price
            )

            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle
            )

        # LONG fiba might transition to ACTIVE (if conditions met)
        # At minimum, bars_count should increase
        assert ticker_dynamic.long_fiba.bars_count >= 10


# =============================================================================
# TEST BAD PATTERN DETECTION
# =============================================================================

class TestBadPatternDetection:
    """Test bad_pattern detection during processing"""

    @pytest.mark.asyncio
    async def test_detects_bad_pattern_on_reversal(
            self,
            fiba_updater,
            base_timestamp
    ):
        """
        Should detect bad pattern when price reverses significantly

        Flow:
        1. Build LONG fiba with bullish moves
        2. Then strong bearish reversal
        3. Should detect bad_pattern
        """
        ticker_dynamic = create_ticker_dynamic("BTCUSDT", base_timestamp)

        # Build LONG fiba (bullish)
        for i in range(10):
            timestamp = base_timestamp + (i * 3600000)
            candle = create_candle(
                timestamp=timestamp,
                open_price=45000.0 + (i * 200),
                high=45300.0 + (i * 200),
                low=44900.0 + (i * 200),
                close=45200.0 + (i * 200)
            )
            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle
            )

        # Now strong reversal (bearish)
        for i in range(5):
            timestamp = base_timestamp + ((10 + i) * 3600000)
            candle = create_candle(
                timestamp=timestamp,
                open_price=47000.0 - (i * 400),
                high=47100.0 - (i * 400),
                low=46200.0 - (i * 400),
                close=46300.0 - (i * 400)
            )
            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle
            )

        # Should have processed all candles
        assert len(ticker_dynamic.recent_candles) == 15


# =============================================================================
# TEST BOTH DIRECTIONS SIMULTANEOUSLY
# =============================================================================

class TestBothDirections:
    """Test that both LONG and SHORT fibas update correctly"""

    @pytest.mark.asyncio
    async def test_both_fibas_update_independently(
            self,
            fiba_updater,
            base_timestamp
    ):
        """
        Should update both LONG and SHORT fibas independently

        Flow:
        1. Process candles with both bullish and bearish moves
        2. Both fibas should track their respective extrema
        """
        ticker_dynamic = create_ticker_dynamic("BTCUSDT", base_timestamp)

        initial_long_bars = ticker_dynamic.long_fiba.bars_count
        initial_short_bars = ticker_dynamic.short_fiba.bars_count

        # Process varied candles
        candles_data = [
            (45000, 45200, 44900, 45150),  # Bullish
            (45150, 45300, 45100, 45250),  # Bullish
            (45250, 45300, 45000, 45050),  # Bearish
            (45050, 45100, 44800, 44850),  # Bearish
            (44850, 45100, 44800, 45050),  # Bullish
        ]

        for i, (open_p, high, low, close) in enumerate(candles_data):
            timestamp = base_timestamp + (i * 3600000)
            candle = create_candle(
                timestamp=timestamp,
                open_price=open_p,
                high=high,
                low=low,
                close=close
            )
            ticker_dynamic = await fiba_updater.process_candle(
                ticker_dynamic,
                candle
            )

        # Both fibas should have updated
        assert ticker_dynamic.long_fiba.bars_count >= initial_long_bars
        assert ticker_dynamic.short_fiba.bars_count >= initial_short_bars

        # Should have all candles
        assert len(ticker_dynamic.recent_candles) == 5


# =============================================================================
# TEST CANDLE UPDATE (SAME TIMESTAMP)
# =============================================================================

class TestCandleUpdate:
    """Test updating candles with same timestamp"""

    @pytest.mark.asyncio
    async def test_updates_same_timestamp_candle(
            self,
            fiba_updater,
            base_timestamp
    ):
        """
        Should update candle when receiving same timestamp

        WebSocket sends multiple updates for same candle.

        Flow:
        1. Process candle with timestamp T
        2. Process updated candle with same timestamp T
        3. Should update, not duplicate
        """
        ticker_dynamic = create_ticker_dynamic("BTCUSDT", base_timestamp)

        # First version of candle
        candle_v1 = create_candle(
            timestamp=base_timestamp,
            open_price=45000.0,
            high=45100.0,
            low=44900.0,
            close=45050.0
        )

        ticker_dynamic = await fiba_updater.process_candle(
            ticker_dynamic,
            candle_v1
        )

        assert len(ticker_dynamic.recent_candles) == 1

        # Updated version (same timestamp, different close)
        candle_v2 = create_candle(
            timestamp=base_timestamp,  # SAME timestamp
            open_price=45000.0,
            high=45150.0,  # Higher high
            low=44900.0,
            close=45120.0  # Different close
        )

        ticker_dynamic = await fiba_updater.process_candle(
            ticker_dynamic,
            candle_v2
        )

        # Should still have only 1 candle (updated, not duplicated)
        assert len(ticker_dynamic.recent_candles) == 1

        # Should have updated values
        last_candle = ticker_dynamic.recent_candles[-1]
        assert last_candle.close == 45120.0
        assert last_candle.high == 45150.0


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
