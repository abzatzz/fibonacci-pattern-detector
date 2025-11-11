"""
Fiba Tracker - Configuration Example

Copy this file to config.py and fill with your actual values.
config.py is in .gitignore and will not be committed to repository.
"""

# =============================================================================
# BINANCE API CREDENTIALS
# =============================================================================
# Get your API keys from: https://www.binance.com/en/my/settings/api-management
BINANCE_API_KEY = "your_api_key_here"
BINANCE_API_SECRET = "your_secret_here"
BINANCE_TESTNET = False  # Set to True for testing

# =============================================================================
# DATABASE CONFIGURATION (MariaDB)
# =============================================================================
DB_HOST = "51.91.27.194"
DB_PORT = 1871
DB_USER = "fiba_user"
DB_PASSWORD = "your_password"
DB_NAME = "fiba_tracker"
DB_POOL_SIZE = 20  # Connection pool size
DB_POOL_RECYCLE = 3600  # Recycle connections after 1 hour

# SQL Debugging (set to True to log all SQL queries)
DB_SQL_ECHO = False  # Enable for development/debugging

# =============================================================================
# FIBA DETECTION PARAMETERS
# =============================================================================
# Minimum percentage move for FORMING → ACTIVE transition
MIN_PERCENTAGE_FOR_ACTIVE = 10.0  # 10%

# Minimum bars (candles) required for ACTIVE status
MIN_BARS_FOR_ACTIVE = 2

# Fibonacci level for forming check (500 = 50%)
FORMING_LEVEL = 500

# Fibonacci level for bad begin filter (400 = 40%)
BAD_BEGIN_LEVEL = 400

# Multiplier for bad begin detection
# If first candle creates move >= MIN_PERCENTAGE * BAD_BEGIN_MULTIPLIER
BAD_BEGIN_MULTIPLIER = 2.0

# Multiplier for pump candle detection
# If single candle >= MIN_PERCENTAGE * BAD_PUMP_MULTIPLIER
BAD_PUMP_MULTIPLIER = 2.5

# Maximum bars in active fiba before timeout
MAX_BARS_IN_FIBA = 300

# Maximum bars since extremum update before consolidation reset
MAX_BARS_SINCE_EXTREMUM = 200

# =============================================================================
# RECOVERY & INITIALIZATION
# =============================================================================
# Number of historical candles to load on first start
INITIAL_CANDLES_COUNT = 200

# Maximum candles to recover after disconnect
# If gap > MAX_RECOVERY_CANDLES, close active fibas with TIMEOUT
MAX_RECOVERY_CANDLES = 200

# Maximum age (in candles) for open fibas during recovery
# If open fiba is older than this, close it with TIMEOUT and fetch recent candles
# This prevents trying to fetch too many candles (Binance limit is 1500)
MAX_OPEN_FIBA_AGE_CANDLES = 900

# =============================================================================
# TICKER SYNCHRONIZATION
# =============================================================================
# Interval between ticker startups (seconds)
# Respects Binance WebSocket connection limits (300 connections per 5 minutes)
# 250 tickers × 1.2s = 300s = 5 minutes
TICKER_STARTUP_INTERVAL = 1.2

# How often to sync with main.ticker table (seconds)
# Checks for added/removed tickers and syncs automatically
TICKER_SYNC_INTERVAL = 60  # Default: 60 seconds (1 minute)

# =============================================================================
# TELEGRAM NOTIFICATIONS
# =============================================================================
# Enable/disable Telegram notifications
TELEGRAM_ENABLED = True

# Telegram Bot API token (get from @BotFather)
TELEGRAM_BOT_TOKEN = "6724191196:AAEgRpLvXCpipN888abo1C49FhIzLB2K-SQ"

# Chat ID where to send notifications
# For private chat: use your user ID (e.g., "123456789")
# For group chat: use group ID (e.g., "-1001234567890")
# To get chat ID:
# 1. Add bot to chat
# 2. Send message to bot
# 3. Visit: https://api.telegram.org/bot{TOKEN}/getUpdates
TELEGRAM_CHAT_ID = "-1003156337411"

# Rate limit for identical messages (seconds)
# Prevents spam if same error occurs repeatedly
TELEGRAM_RATE_LIMIT_SECONDS = 60

# Maximum retry attempts for failed sends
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

# CORS origins (allow all by default, restrict in production)
REST_API_CORS_ORIGINS = ["*"]

# =============================================================================
# HEALTH CHECKER
# =============================================================================
# Interval for health checks (seconds)
HEALTH_CHECK_INTERVAL = 30

# Maximum errors in last hour before unhealthy status
HEALTH_ERROR_THRESHOLD = 10

# =============================================================================
# LOGGING
# =============================================================================
# Logging level: DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_LEVEL = "INFO"

# Log rotation settings
LOG_MAX_BYTES = 10_000_000  # 10 MB
LOG_BACKUP_COUNT = 5  # Keep 5 backup files
