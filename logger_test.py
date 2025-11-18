"""
Test logging system - verify errors go to problems.log
"""

import sys

sys.path.insert(0, '.')

from utils.logger import initialize_logging, get_system_logger, get_ticker_logger

# Initialize
session_dir = initialize_logging(log_level="INFO")
print(f"Session directory: {session_dir}")

# Get logger
logger = get_system_logger()

# Test different log levels
logger.debug("This is DEBUG - should be in system/app.log")
logger.info("This is INFO - should be in system/app.log")
logger.warning("This is WARNING - should be in system/app.log")
logger.error("This is ERROR - should be in BOTH system/app.log AND problems/errors.log")
logger.critical("This is CRITICAL - should be in BOTH system/app.log AND problems/errors.log")

# Test ticker logger
ticker_logger = get_ticker_logger("BTCUSDT")
ticker_logger.info("Ticker info message")
ticker_logger.error("Ticker error message - should be in problems/errors.log too!")

print("\nCheck logs:")
print(f"1. {session_dir}/system/app.log - should have ALL messages")
print(f"2. {session_dir}/problems/errors.log - should have ONLY errors")
print(f"3. {session_dir}/tickers/BTCUSDT/ticker.log - should have ticker messages")
