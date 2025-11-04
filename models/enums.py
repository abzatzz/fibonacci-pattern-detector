"""
Fiba Tracker - Enumerations

All enum types used throughout the application.
"""

from enum import Enum


class TickerStatus(Enum):
    """
    Ticker lifecycle status

    Flow:
    INITIALIZING → RECOVERING → STREAMING
                      ↓
                   STOPPED / ERROR
    """
    INITIALIZING = "initializing"  # Ticker is starting up
    RECOVERING = "recovering"  # Loading historical data
    STREAMING = "streaming"  # Normal operation (processing live klines)
    STOPPED = "stopped"  # Ticker stopped (graceful shutdown)
    ERROR = "error"  # Ticker in error state


class FibaStatus(Enum):
    """
    Fibonacci structure status

    FORMING: Building impulse (not saved to DB)
    ACTIVE: Confirmed impulse (saved to DB)
    BAD_*: Active fibas with special patterns (saved to DB, broadcasted as ACTIVE)

    Flow:
    FORMING → ACTIVE / BAD_BEGIN / BAD_PUMP / BAD_REVERSAL
       ↓
    RESET (when forming_level broken or level 500 reached)
    """
    FORMING = "forming"  # Building impulse (not persisted)
    ACTIVE = "active"  # Confirmed impulse
    BAD_BEGIN = "bad_begin"  # Bad start pattern (reversal on 2nd candle)
    BAD_PUMP = "bad_pump"  # Pump pattern (single candle too large)
    BAD_REVERSAL = "bad_reversal"  # Reversal pattern (first candle bad close)


class ExitReason(Enum):
    """
    Reason for closing/resetting a fiba

    Used when fiba transitions to closed state (end_time is set)
    """
    FORCED = "forced"  # Manual reset via API
    RESET = "reset"  # Natural reset (level 500 reached, forming_level broken, etc.)
    TIMEOUT = "timeout"  # Closed due to disconnect > MAX_RECOVERY_CANDLES


class Direction(Enum):
    """
    Fibonacci direction

    LONG: From swing low to swing high (upward impulse)
    SHORT: From swing high to swing low (downward impulse)
    """
    LONG = "long"
    SHORT = "short"