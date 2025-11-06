"""
Fiba Tracker - Ticker Dynamic Model

Represents dynamic ticker state (in-memory only).
This data is NOT persisted to database - reconstructed from fibas on recovery.
"""

from dataclasses import dataclass, field
from typing import Deque
import time

from models.fiba import Fiba
from models.candle import Candle
from models.enums import TickerStatus


@dataclass
class TickerDynamic:
    """
    Dynamic ticker state (ephemeral, in-memory only)

    This state is reconstructed from database fibas on recovery.
    NOT persisted to database itself.

    Both long_fiba and short_fiba ALWAYS exist (never None).
    """
    symbol: str                           # Trading pair (BTCUSDT)
    status: TickerStatus                  # INITIALIZING, RECOVERING, STREAMING
    long_fiba: Fiba                       # LONG direction fiba (always exists)
    short_fiba: Fiba                      # SHORT direction fiba (always exists)
    recent_candles: Deque[Candle]         # Stored, not cleared (maxlen=300)
    is_synced: bool = False               # Recovery completed?
    last_sync_time: int = 0               # Last sync timestamp (ms)
    processing_errors_count: int = 0      # Error counter for monitoring
    updated_at: int = field(default_factory=lambda: int(time.time() * 1000))

    def add_or_update_candle(self, candle: Candle):
        """
        Add new candle or update last candle

        WebSocket sends updates for the same candle (same timestamp).
        This method handles both:
        - New candle (different timestamp) → append
        - Update of last candle (same timestamp) → replace

        Args:
            candle: Candle to add or update
        """
        if not self.recent_candles:
            # First candle
            self.recent_candles.append(candle)
        elif self.recent_candles[-1].timestamp == candle.timestamp:
            # Update existing candle
            self.recent_candles[-1] = candle
        else:
            # New candle
            self.recent_candles.append(candle)

    def get_last_candle_timestamp(self) -> int:
        """
        Get timestamp of last candle in recent_candles

        Used by FibaUpdater to detect new candles vs updates.

        Returns:
            Timestamp of last candle, or 0 if no candles
        """
        if not self.recent_candles:
            return 0
        return self.recent_candles[-1].timestamp

    def mark_synced(self):
        """
        Mark ticker as synced

        Called after successful recovery/initialization.
        """
        self.is_synced = True
        self.last_sync_time = int(time.time() * 1000)

    def increment_error_count(self):
        """
        Increment processing error counter

        Used for monitoring and health checks.
        """
        self.processing_errors_count += 1

    def reset_error_count(self):
        """
        Reset error counter

        Called after successful processing.
        """
        self.processing_errors_count = 0

    def update_timestamp(self):
        """
        Update the updated_at timestamp

        Called after each processing iteration.
        """
        self.updated_at = int(time.time() * 1000)

    def get_candle_count(self) -> int:
        """
        Get number of stored candles

        Returns:
            Number of candles in recent_candles
        """
        return len(self.recent_candles)

    def to_dict(self) -> dict:
        """
        Serialize to dictionary (for API/monitoring)

        Returns:
            Dictionary with ticker state
        """
        return {
            'symbol': self.symbol,
            'status': self.status.value,
            'long_fiba': self.long_fiba.to_dict(),
            'short_fiba': self.short_fiba.to_dict(),
            'recent_candles_count': len(self.recent_candles),
            'is_synced': self.is_synced,
            'last_sync_time': self.last_sync_time,
            'processing_errors_count': self.processing_errors_count,
            'updated_at': self.updated_at
        }

    def __repr__(self) -> str:
        """String representation for debugging"""
        return (
            f"TickerDynamic({self.symbol} "
            f"status={self.status.value} "
            f"LONG:{self.long_fiba.status.value} "
            f"SHORT:{self.short_fiba.status.value} "
            f"candles={len(self.recent_candles)} "
            f"synced={self.is_synced})"
        )
