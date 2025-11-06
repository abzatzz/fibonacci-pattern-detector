"""
Fiba Tracker - Fiba Model

Represents a Fibonacci retracement structure.
This is the core data model of the application.
"""

from dataclasses import dataclass, field
from typing import Optional, Dict, Any
import time

from models.enums import Direction, FibaStatus, ExitReason, BadPattern


@dataclass
class Fiba:
    """
    Fibonacci structure

    Saved to database only when status != FORMING.
    Both LONG and SHORT fibas always exist for each ticker.
    """
    # =========================================================================
    # IDENTITY
    # =========================================================================
    fiba_id: str                           # Unique ID: SYMBOL_DIRECTION_TIMESTAMP
    symbol: str                            # Trading pair (e.g., BTCUSDT)
    direction: Direction                   # LONG or SHORT
    status: FibaStatus                     # FORMING, ACTIVE, BAD_BEGIN, BAD_PUMP, BAD_REVERSAL
    bad_pattern: BadPattern = BadPattern.NONE  # Temporary pattern marking during FORMING
    exit_reason: Optional[ExitReason] = None  # FORCED, RESET, TIMEOUT (when closed)

    # =========================================================================
    # PRICES
    # =========================================================================
    start_price: float = 0.0               # Starting price (set once, never changes)
    extremum_price: float = 0.0            # Peak (LONG) or Bottom (SHORT)
    percentage: float = 0.0                # Percentage move from start to extremum
    current_lvl: int = 0                   # Current Fibonacci level (based on close price)
    lowest_lvl: int = 0                    # Deepest retracement level reached (max current_lvl)

    # =========================================================================
    # TIMESTAMPS (milliseconds)
    # =========================================================================
    start_time: int = 0                    # When fiba started
    extremum_time: int = 0                 # When extremum was last updated
    end_time: Optional[int] = None         # When fiba was closed (None if active)

    # =========================================================================
    # COUNTERS
    # =========================================================================
    bars_count: int = 0                    # Total number of candles in fiba
    bars_since_extremum: int = 0           # Candles since extremum was updated

    # =========================================================================
    # METADATA
    # =========================================================================
    created_at: int = field(default_factory=lambda: int(time.time() * 1000))
    updated_at: int = field(default_factory=lambda: int(time.time() * 1000))

    # =========================================================================
    # METHODS
    # =========================================================================

    def level_to_price(self, level: int) -> float:
        """
        Convert Fibonacci level (0-1000) to price

        IMPORTANT: Levels are calculated FROM EXTREMUM TO START

        Levels:
        - 0 = extremum_price (0% retracement)
        - 236 = 23.6% retracement back to start
        - 382 = 38.2% retracement back to start
        - 500 = 50% retracement (forming_level)
        - 618 = 61.8% retracement back to start
        - 786 = 78.6% retracement back to start
        - 1000 = start_price (100% retracement)

        Args:
            level: Fibonacci level (0-1000)

        Returns:
            Price at given level

        Examples:
            LONG: start=34500, extremum=36800
            - level_to_price(0) = 36800.0 (extremum)
            - level_to_price(500) = 35650.0 (50% back to start)
            - level_to_price(1000) = 34500.0 (start)

            SHORT: start=100, extremum=5
            - level_to_price(0) = 5.0 (extremum)
            - level_to_price(500) = 52.5 (50% back to start)
            - level_to_price(1000) = 100.0 (start)
        """
        if self.start_price == 0 or self.extremum_price == 0:
            return 0.0

        # Calculate level as percentage (0.0 to 1.0)
        level_percentage = level / 1000.0

        # Calculate price difference FROM EXTREMUM TO START
        price_diff = self.start_price - self.extremum_price

        # Return price at level (starting from extremum)
        return self.extremum_price + (price_diff * level_percentage)

    def price_to_level(self, price: float) -> int:
        """
        Convert price to Fibonacci level (0-1000)

        IMPORTANT: Levels are calculated FROM EXTREMUM TO START

        Args:
            price: Price to convert

        Returns:
            Fibonacci level (0-1000)

        Examples:
            LONG: start=34500, extremum=36800
            - price_to_level(36800.0) = 0 (extremum)
            - price_to_level(35650.0) = 500 (50% retracement)
            - price_to_level(34500.0) = 1000 (start)

            SHORT: start=100, extremum=5
            - price_to_level(5.0) = 0 (extremum)
            - price_to_level(52.5) = 500 (50% retracement)
            - price_to_level(100.0) = 1000 (start)

            SHORT: start=100, extremum=5, price=45
            - price_to_level(45.0) = 421 (42.1% retracement)
        """
        if self.start_price == 0 or self.extremum_price == 0:
            return 0

        # Calculate price difference FROM EXTREMUM TO START
        price_diff = self.start_price - self.extremum_price

        if price_diff == 0:
            return 0

        # Calculate level percentage from extremum
        level_percentage = (price - self.extremum_price) / price_diff

        # Convert to level (0-1000)
        level = int(level_percentage * 1000)

        # Clamp to valid range
        return max(0, min(1000, level))

    def get_forming_level_price(self, forming_level: int = 500) -> float:
        """
        Get price at forming level (typically 500 = 50%)

        Args:
            forming_level: Level to calculate (default: 500)

        Returns:
            Price at forming level
        """
        return self.level_to_price(forming_level)

    def to_dict(self) -> Dict[str, Any]:
        """
        Serialize fiba to dictionary (for JSON/broadcast)

        Returns:
            Dictionary with all fiba data
        """
        return {
            'fiba_id': self.fiba_id,
            'symbol': self.symbol,
            'direction': self.direction.value,
            'status': self.status.value,
            'bad_pattern': self.bad_pattern.value,
            'exit_reason': self.exit_reason.value if self.exit_reason else None,
            'start_price': self.start_price,
            'extremum_price': self.extremum_price,
            'percentage': self.percentage,
            'current_lvl': self.current_lvl,
            'lowest_lvl': self.lowest_lvl,
            'start_time': self.start_time,
            'extremum_time': self.extremum_time,
            'end_time': self.end_time,
            'bars_count': self.bars_count,
            'bars_since_extremum': self.bars_since_extremum,
            'created_at': self.created_at,
            'updated_at': self.updated_at
        }

    def should_save_to_db(self) -> bool:
        """
        Check if fiba should be saved to database

        Only non-FORMING fibas are persisted.

        Returns:
            True if should be saved, False otherwise
        """
        return self.status != FibaStatus.FORMING

    def is_closed(self) -> bool:
        """
        Check if fiba is closed

        Returns:
            True if end_time is set, False otherwise
        """
        return self.end_time is not None

    def set_start_from_candle(self, candle_timestamp: int):
        """
        Set start_time from first candle and regenerate fiba_id

        This should be called when processing the first candle in a new fiba.
        The fiba_id will be regenerated using the actual candle timestamp.

        Args:
            candle_timestamp: Timestamp of the first candle (milliseconds)

        Note:
            This is typically called in FibaUpdater when creating a new fiba
            from the first candle in the series.
        """
        self.start_time = candle_timestamp
        self.fiba_id = generate_fiba_id(self.symbol, self.direction, candle_timestamp)

    def __repr__(self) -> str:
        """String representation for debugging"""
        return (
            f"Fiba({self.symbol} {self.direction.value.upper()} "
            f"{self.status.value} {self.percentage:.2f}% "
            f"bars={self.bars_count})"
        )


def generate_fiba_id(symbol: str, direction: Direction, timestamp: int) -> str:
    """
    Generate unique fiba ID

    Format: SYMBOL_DIRECTION_TIMESTAMP
    Example: BTCUSDT_LONG_1699100000000

    Args:
        symbol: Trading pair
        direction: LONG or SHORT
        timestamp: Start timestamp (milliseconds)

    Returns:
        Unique fiba ID
    """
    return f"{symbol}_{direction.value.upper()}_{timestamp}"
