"""
Fiba Tracker - Logging System

Advanced logging with session-based directory structure:

logs/
├── 2025-01-04_21-30-45/              # Session timestamp
│   ├── system/                        # System logs
│   │   ├── app.log
│   │   └── app.log.1
│   ├── tickers/                       # Per-ticker logs
│   │   ├── BTCUSDT/
│   │   │   ├── ticker.log
│   │   │   └── ticker.log.1
│   │   └── ETHUSDT/
│   │       └── ticker.log
│   └── problems/                      # Error logs
│       ├── errors.log
│       └── errors.log.1
"""

import logging
import os
from datetime import datetime
from logging.handlers import RotatingFileHandler
from typing import Dict, Optional


# =============================================================================
# GLOBAL STATE
# =============================================================================
SESSION_DIR: str = ""
SYSTEM_LOGGER: Optional[logging.Logger] = None
PROBLEMS_LOGGER: Optional[logging.Logger] = None
TICKER_LOGGERS: Dict[str, logging.Logger] = {}


# =============================================================================
# INITIALIZATION
# =============================================================================

def initialize_logging(
    log_level: str = "INFO",
    max_bytes: int = 10_000_000,
    backup_count: int = 5,
    base_dir: str = "logs"
) -> str:
    """
    Initialize logging system on application start
    
    Creates directory structure:
    - logs/YYYY-MM-DD_HH-MM-SS/system/
    - logs/YYYY-MM-DD_HH-MM-SS/tickers/
    - logs/YYYY-MM-DD_HH-MM-SS/problems/
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        max_bytes: Maximum size of log file before rotation
        backup_count: Number of backup files to keep
        base_dir: Base directory for logs
    
    Returns:
        Session directory path
    """
    global SESSION_DIR, SYSTEM_LOGGER, PROBLEMS_LOGGER
    
    # Create session directory with timestamp
    timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    SESSION_DIR = os.path.join(base_dir, timestamp)
    
    # Create subdirectories
    os.makedirs(os.path.join(SESSION_DIR, "system"), exist_ok=True)
    os.makedirs(os.path.join(SESSION_DIR, "tickers"), exist_ok=True)
    os.makedirs(os.path.join(SESSION_DIR, "problems"), exist_ok=True)
    
    # Setup system logger
    SYSTEM_LOGGER = _create_logger(
        name="system",
        log_file=os.path.join(SESSION_DIR, "system", "app.log"),
        level=log_level,
        max_bytes=max_bytes,
        backup_count=backup_count,
        console=True
    )
    
    # Setup problems logger (only ERROR and above)
    PROBLEMS_LOGGER = _create_logger(
        name="problems",
        log_file=os.path.join(SESSION_DIR, "problems", "errors.log"),
        level="ERROR",
        max_bytes=max_bytes,
        backup_count=backup_count,
        console=False  # Don't spam console with errors (system logger will show them)
    )
    
    # Add error filter to system logger to duplicate errors to problems logger
    SYSTEM_LOGGER.addFilter(ErrorFilter())
    
    SYSTEM_LOGGER.info(f"Logging initialized. Session directory: {SESSION_DIR}")
    
    return SESSION_DIR


def get_system_logger() -> logging.Logger:
    """
    Get system logger
    
    Used for:
    - Application startup/shutdown
    - Ticker synchronization
    - General system events
    
    Returns:
        System logger instance
    
    Raises:
        RuntimeError: If logging not initialized
    """
    if SYSTEM_LOGGER is None:
        raise RuntimeError("Logging not initialized. Call initialize_logging() first.")
    return SYSTEM_LOGGER


def get_problems_logger() -> logging.Logger:
    """
    Get problems logger (ERROR level and above)
    
    Used for:
    - Exceptions
    - Critical errors
    - System failures
    
    Returns:
        Problems logger instance
    
    Raises:
        RuntimeError: If logging not initialized
    """
    if PROBLEMS_LOGGER is None:
        raise RuntimeError("Logging not initialized. Call initialize_logging() first.")
    return PROBLEMS_LOGGER


def get_ticker_logger(
    symbol: str,
    log_level: str = "INFO",
    max_bytes: int = 10_000_000,
    backup_count: int = 5
) -> logging.Logger:
    """
    Get or create ticker-specific logger
    
    Creates directory: logs/SESSION/tickers/SYMBOL/
    
    Used for:
    - Candle processing
    - Fiba updates
    - Ticker-specific events
    
    Args:
        symbol: Trading pair (e.g., BTCUSDT)
        log_level: Logging level
        max_bytes: Maximum size before rotation
        backup_count: Number of backup files
    
    Returns:
        Ticker-specific logger
    
    Raises:
        RuntimeError: If logging not initialized
    """
    if not SESSION_DIR:
        raise RuntimeError("Logging not initialized. Call initialize_logging() first.")
    
    # Return existing logger if already created
    if symbol in TICKER_LOGGERS:
        return TICKER_LOGGERS[symbol]
    
    # Create ticker directory
    ticker_dir = os.path.join(SESSION_DIR, "tickers", symbol)
    os.makedirs(ticker_dir, exist_ok=True)
    
    # Create logger
    logger = _create_logger(
        name=f"ticker.{symbol}",
        log_file=os.path.join(ticker_dir, "ticker.log"),
        level=log_level,
        max_bytes=max_bytes,
        backup_count=backup_count,
        console=False  # Don't spam console with ticker logs
    )
    
    # Add error filter to duplicate errors to problems logger
    logger.addFilter(ErrorFilter())
    
    # Cache logger
    TICKER_LOGGERS[symbol] = logger
    
    get_system_logger().debug(f"Created logger for ticker: {symbol}")
    
    return logger


# =============================================================================
# INTERNAL HELPERS
# =============================================================================

def _create_logger(
    name: str,
    log_file: str,
    level: str,
    max_bytes: int,
    backup_count: int,
    console: bool = True
) -> logging.Logger:
    """
    Create logger with file and optional console handlers
    
    Args:
        name: Logger name
        log_file: Path to log file
        level: Logging level
        max_bytes: Maximum file size before rotation
        backup_count: Number of backup files to keep
        console: Whether to add console handler
    
    Returns:
        Configured logger
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    # Prevent duplicate handlers
    if logger.hasHandlers():
        logger.handlers.clear()
    
    # Create formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # File handler with rotation
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding='utf-8'
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(level)
    logger.addHandler(file_handler)
    
    # Console handler (optional)
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        console_handler.setLevel(level)
        logger.addHandler(console_handler)
    
    # Prevent propagation to root logger
    logger.propagate = False
    
    return logger


class ErrorFilter(logging.Filter):
    """
    Filter that forwards ERROR and above to problems logger
    """
    def filter(self, record):
        # If this is ERROR or above, also log to problems logger
        if record.levelno >= logging.ERROR and PROBLEMS_LOGGER:
            # Avoid infinite loop - don't forward if already from problems logger
            if record.name != "problems":
                PROBLEMS_LOGGER.handle(record)
        return True  # Always pass through to original logger


def get_session_directory() -> str:
    """
    Get current session directory path
    
    Returns:
        Session directory path
    
    Raises:
        RuntimeError: If logging not initialized
    """
    if not SESSION_DIR:
        raise RuntimeError("Logging not initialized. Call initialize_logging() first.")
    return SESSION_DIR
