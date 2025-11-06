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
DB_HOST = "localhost"
DB_PORT = 3306
DB_USER = "fiba_user"
DB_PASSWORD = "your_password"
DB_NAME = "fiba_tracker"
DB_POOL_SIZE = 20  # Connection pool size
DB_POOL_RECYCLE = 3600  # Recycle connections after 1 hour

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
# How often to sync with main.ticker table (hours)
TICKER_SYNC_INTERVAL_HOURS = 1

# =============================================================================
# WEBSOCKET BROADCASTING
# =============================================================================
WEBSOCKET_HOST = "0.0.0.0"
WEBSOCKET_PORT = 8765

# Broadcast interval (seconds)
# Fiba updates will be sent to clients every N seconds
BROADCAST_INTERVAL_SEC = 1

# =============================================================================
# TELEGRAM NOTIFICATIONS
# =============================================================================
# Get bot token from @BotFather on Telegram
TELEGRAM_BOT_TOKEN = "your_bot_token_here"

# Your Telegram chat ID (get from @userinfobot)
TELEGRAM_CHAT_ID = "your_chat_id_here"

# Enable Telegram notifications
TELEGRAM_ENABLED = True

# =============================================================================
# REST API
# =============================================================================
REST_API_HOST = "0.0.0.0"
REST_API_PORT = 8000

# Enable API documentation
API_DOCS_ENABLED = True

# CORS settings (for web clients)
CORS_ORIGINS = ["*"]  # ["http://localhost:3000"] for production

# =============================================================================
# MONITORING & METRICS
# =============================================================================
# Enable Prometheus metrics
ENABLE_METRICS = True

# Metrics endpoint port
METRICS_PORT = 9090

# =============================================================================
# LOGGING
# =============================================================================
# Logging level: DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_LEVEL = "INFO"

# Log file path
LOG_FILE = "fiba_tracker.log"

# Log rotation settings
LOG_MAX_BYTES = 10_000_000  # 10 MB
LOG_BACKUP_COUNT = 5  # Keep 5 backup files

# Log format
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

# =============================================================================
# PERFORMANCE TUNING
# =============================================================================
# Maximum number of tickers to process simultaneously
MAX_CONCURRENT_TICKERS = 600

# Async task timeout (seconds)
TASK_TIMEOUT = 300  # 5 minutes

# =============================================================================
# DEVELOPMENT/DEBUG
# =============================================================================
# Enable debug mode (more verbose logging, detailed errors)
DEBUG_MODE = False

# Enable verbose fiba detection logging
FIBA_DETECTION_VERBOSE = False
