"""
Shared Pytest Fixtures for Fiba Tracker Tests

This file contains fixtures that are available to all tests.
Fixtures defined here can be used in any test file without importing.
"""

import pytest
from decimal import Decimal
from models.enums import Direction, FibaStatus, BadPattern, TickerStatus
from models.candle import Candle
from models.fiba import Fiba
from models.ticker_info import TickerInfo
from models.ticker_dynamic import TickerDynamic


# =============================================================================
# TIMESTAMP FIXTURES
# =============================================================================

@pytest.fixture
def base_timestamp():
    """Base timestamp for tests: 2024-01-01 00:00:00 UTC"""
    return 1704067200000


@pytest.fixture
def hour_later(base_timestamp):
    """One hour after base timestamp"""
    return base_timestamp + 3600000


@pytest.fixture
def day_later(base_timestamp):
    """One day after base timestamp"""
    return base_timestamp + 86400000


# =============================================================================
# CANDLE FIXTURES
# =============================================================================

@pytest.fixture
def bullish_candle(base_timestamp):
    """Green/bullish candle: close > open"""
    return Candle(
        timestamp=base_timestamp,
        open=45000.00,
        high=46000.00,
        low=44500.00,
        close=45500.00,
        volume=100.5
    )


@pytest.fixture
def bearish_candle(base_timestamp):
    """Red/bearish candle: close < open"""
    return Candle(
        timestamp=base_timestamp,
        open=45000.00,
        high=45200.00,
        low=44000.00,
        close=44200.00,
        volume=150.3
    )


@pytest.fixture
def doji_candle(base_timestamp):
    """Doji candle: close ≈ open"""
    return Candle(
        timestamp=base_timestamp,
        open=45000.00,
        high=45500.00,
        low=44500.00,
        close=45010.00,  # Almost same as open
        volume=80.2
    )


# =============================================================================
# FIBA FIXTURES - LONG
# =============================================================================

@pytest.fixture
def long_fiba_forming(base_timestamp):
    """LONG fiba in FORMING status"""
    return Fiba(
        fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
        symbol="BTCUSDT",
        direction=Direction.LONG,
        status=FibaStatus.FORMING,
        start_price=45000.00,
        extremum_price=45000.00,
        start_time=base_timestamp,
        extremum_time=base_timestamp
    )


@pytest.fixture
def long_fiba_active(base_timestamp, hour_later):
    """LONG fiba in ACTIVE status with significant move"""
    return Fiba(
        fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
        symbol="BTCUSDT",
        direction=Direction.LONG,
        status=FibaStatus.ACTIVE,
        start_price=45000.00,
        extremum_price=50400.00,
        percentage=12.00,
        current_lvl=500,
        lowest_lvl=500,
        start_time=base_timestamp,
        extremum_time=hour_later,
        bars_count=8,
        bars_since_extremum=3
    )


@pytest.fixture
def long_fiba_bad_begin(base_timestamp):
    """LONG fiba marked as BAD_BEGIN"""
    return Fiba(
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


# =============================================================================
# FIBA FIXTURES - SHORT
# =============================================================================

@pytest.fixture
def short_fiba_forming(base_timestamp):
    """SHORT fiba in FORMING status"""
    return Fiba(
        fiba_id=f"ETHUSDT_SHORT_{base_timestamp}",
        symbol="ETHUSDT",
        direction=Direction.SHORT,
        status=FibaStatus.FORMING,
        start_price=2500.00,
        extremum_price=2500.00,
        start_time=base_timestamp,
        extremum_time=base_timestamp
    )


@pytest.fixture
def short_fiba_active(base_timestamp, hour_later):
    """SHORT fiba in ACTIVE status with significant move"""
    return Fiba(
        fiba_id=f"ETHUSDT_SHORT_{base_timestamp}",
        symbol="ETHUSDT",
        direction=Direction.SHORT,
        status=FibaStatus.ACTIVE,
        start_price=2500.00,
        extremum_price=2250.00,
        percentage=10.00,
        current_lvl=600,
        lowest_lvl=600,
        start_time=base_timestamp,
        extremum_time=hour_later,
        bars_count=6,
        bars_since_extremum=2
    )


# =============================================================================
# TICKER INFO FIXTURES
# =============================================================================

@pytest.fixture
def btc_ticker_info():
    """BTC ticker configuration"""
    return TickerInfo(
        symbol="BTCUSDT",
        price_precision=2,
        qty_precision=3
    )


@pytest.fixture
def eth_ticker_info():
    """ETH ticker configuration"""
    return TickerInfo(
        symbol="ETHUSDT",
        price_precision=2,
        qty_precision=3
    )


# =============================================================================
# TICKER DYNAMIC FIXTURES
# =============================================================================

@pytest.fixture
def ticker_streaming(base_timestamp):
    """Ticker in STREAMING status"""
    from collections import deque

    # Create LONG and SHORT fibas (always required)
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

    # Create candle
    candle = Candle(
        timestamp=base_timestamp,
        open=45000.00,
        high=46000.00,
        low=44500.00,
        close=45500.00,
        volume=100.5
    )

    return TickerDynamic(
        symbol="BTCUSDT",
        status=TickerStatus.STREAMING,
        long_fiba=long_fiba,
        short_fiba=short_fiba,
        recent_candles=deque([candle], maxlen=300),
        is_synced=True
    )


@pytest.fixture
def ticker_recovering(base_timestamp):
    """Ticker in RECOVERING status"""
    from collections import deque

    # Create LONG and SHORT fibas (always required)
    long_fiba = Fiba(
        fiba_id=f"ETHUSDT_LONG_{base_timestamp}",
        symbol="ETHUSDT",
        direction=Direction.LONG,
        status=FibaStatus.FORMING,
        start_price=2500.00,
        extremum_price=2500.00,
        start_time=base_timestamp,
        extremum_time=base_timestamp
    )

    short_fiba = Fiba(
        fiba_id=f"ETHUSDT_SHORT_{base_timestamp}",
        symbol="ETHUSDT",
        direction=Direction.SHORT,
        status=FibaStatus.FORMING,
        start_price=2500.00,
        extremum_price=2500.00,
        start_time=base_timestamp,
        extremum_time=base_timestamp
    )

    return TickerDynamic(
        symbol="ETHUSDT",
        status=TickerStatus.RECOVERING,
        long_fiba=long_fiba,
        short_fiba=short_fiba,
        recent_candles=deque(maxlen=300),
        is_synced=False
    )


# =============================================================================
# CONFIGURATION FIXTURES
# =============================================================================

@pytest.fixture
def fiba_config():
    """Standard Fiba detection configuration"""
    return {
        'min_percentage_for_active': Decimal("10.0"),
        'min_bars_for_active': 2,
        'forming_level': 500,
        'bad_begin_level': 400,
        'bad_begin_multiplier': Decimal("2.0"),
        'bad_pump_multiplier': Decimal("2.5"),
        'max_bars_in_fiba': 300,
        'max_bars_since_extremum': 200
    }


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def create_candle(
    open_price: float,
    close_price: float,
    high_price: float = None,
    low_price: float = None,
    timestamp: int = 1704067200000,
    volume: float = 100.0
) -> Candle:
    """
    Helper to create candles with minimal parameters

    Args:
        open_price: Open price
        close_price: Close price
        high_price: High price (defaults to max(open, close))
        low_price: Low price (defaults to min(open, close))
        timestamp: Open time
        volume: Volume

    Returns:
        Candle instance
    """
    if high_price is None:
        high_price = max(open_price, close_price)
    if low_price is None:
        low_price = min(open_price, close_price)

    return Candle(
        timestamp=timestamp,
        open=open_price,
        high=high_price,
        low=low_price,
        close=close_price,
        volume=volume
    )


# Make helper available to all tests
@pytest.fixture
def candle_factory():
    """Factory fixture for creating candles"""
    return create_candle
