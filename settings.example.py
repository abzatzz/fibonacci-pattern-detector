"""
Fiba Tracker - Configuration

Configuration file with actual values.
This file is in .gitignore and will not be committed.
"""

# =============================================================================
# BINANCE API CREDENTIALS
# =============================================================================
BINANCE_API_KEY = ""
BINANCE_API_SECRET = ""
BINANCE_TESTNET = False

# =============================================================================
# DATABASE CONFIGURATION (MariaDB)
# =============================================================================
DB_HOST = "51.91.27.194"
DB_PORT = 1871
DB_USER = "remote"
DB_PASSWORD = "nDD@&HcsEdJ^oLRMlK"
DB_NAME = "fiba_tracker"
DB_POOL_SIZE = 20
DB_POOL_RECYCLE = 3600
DB_SQL_ECHO = False

# =============================================================================
# FIBA DETECTION PARAMETERS
# =============================================================================
MIN_PERCENTAGE_FOR_ACTIVE = 10.0
MIN_BARS_FOR_ACTIVE = 2
FORMING_LEVEL = 500
BAD_BEGIN_LEVEL = 400
BAD_BEGIN_MULTIPLIER = 2.0
BAD_PUMP_MULTIPLIER = 2.5
MAX_BARS_IN_FIBA = 300
MAX_BARS_SINCE_EXTREMUM = 200

# =============================================================================
# RECOVERY & INITIALIZATION
# =============================================================================
INITIAL_CANDLES_COUNT = 200
MAX_RECOVERY_CANDLES = 200
MAX_OPEN_FIBA_AGE_CANDLES = 200

# =============================================================================
# TICKER SYNCHRONIZATION
# =============================================================================
TICKER_STARTUP_INTERVAL = 1.2
TICKER_SYNC_INTERVAL = 60

# =============================================================================
# TELEGRAM NOTIFICATIONS
# =============================================================================
TELEGRAM_ENABLED = True
TELEGRAM_BOT_TOKEN = "6724191196:AAEgRpLvXCpipN888abo1C49FhIzLB2K-SQ"
TELEGRAM_CHAT_ID = "-1003156337411"
TELEGRAM_RATE_LIMIT_SECONDS = 60
TELEGRAM_MAX_RETRIES = 3

# =============================================================================
# WEBSOCKET BROADCASTING
# =============================================================================
WEBSOCKET_HOST = "0.0.0.0"
WEBSOCKET_PORT = 8765

# =============================================================================
# REST API
# =============================================================================
REST_API_HOST = "0.0.0.0"
REST_API_PORT = 8000
REST_API_PREFIX = "/api"
REST_API_CORS_ORIGINS = ["*"]

# =============================================================================
# HEALTH CHECKER
# =============================================================================
HEALTH_CHECK_INTERVAL = 30
HEALTH_ERROR_THRESHOLD = 10

# =============================================================================
# LOGGING
# =============================================================================
LOG_LEVEL = "INFO"
LOG_MAX_BYTES = 10_000_000
LOG_BACKUP_COUNT = 5

# Detailed candle logging (shows OHLC, extremums for each processed candle)
# WARNING: Generates A LOT of logs. Use only for debugging specific tickers.
# Example output:
#   [BAR 1763024753926 / 15 ноя 15:00] Processing candle:
#     O: 154.23  H: 156.87  L: 153.45  C: 155.12
#     LONG extremum: 158.90 (bar 1763020000000 / 15 ноя 14:00)
#     SHORT extremum: 148.32 (bar 1763016400000 / 15 ноя 13:00)
DETAILED_CANDLE_LOGGING = True  # Set to True for detailed candle-by-candle logs

# =============================================================================
# RATE LIMITING & SECURITY
# =============================================================================

# Enable rate limiting
RATE_LIMITING_ENABLED = True

# WebSocket rate limiting
WEBSOCKET_MAX_REQUESTS = 100  # Max connections per window
WEBSOCKET_RATE_WINDOW = 60    # Window in seconds

# REST API rate limiting
REST_API_MAX_REQUESTS = 200   # Max requests per window
REST_API_RATE_WINDOW = 60     # Window in seconds

# IP Whitelist file (reads on every connection - instant updates!)
# Set to None to allow all IPs
# Set to file path to enable whitelist
WHITELIST_FILE = "whitelist.txt"  # or None

# Admin API key for managing whitelist via REST API
ADMIN_API_KEY = "OFjsrohii67854_12345"

# =============================================================================
# TICKER FILTERING
# =============================================================================

# Enable strict ASCII filtering (only A-Z, 0-9)
STRICT_ASCII_FILTER = True

# Require USDT suffix (set False for other quote currencies)
REQUIRE_USDT_SUFFIX = True

# Manual ticker blacklist (skip specific tickers)
TICKER_BLACKLIST = [
    # Add tickers to ignore here
    # Example:
    # "OLDUSDT",
    # "TESTUSDT",
]

# Log filtered tickers (useful for debugging)
LOG_FILTERED_TICKERS = True