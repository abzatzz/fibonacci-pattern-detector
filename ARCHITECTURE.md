# Fiba Tracker - Architecture Documentation

## Table of Contents
1. [System Overview](#system-overview)
2. [Core Components](#core-components)
3. [Data Flow](#data-flow)
4. [Fibonacci Detection Algorithm](#fibonacci-detection-algorithm)
5. [WebSocket Protocol](#websocket-protocol)
6. [REST API](#rest-api)
7. [Database Schema](#database-schema)
8. [Security & Rate Limiting](#security--rate-limiting)
9. [Deployment](#deployment)

---

## System Overview

### Purpose
Real-time Fibonacci retracement pattern detection and monitoring system for cryptocurrency futures trading on Binance.

### Key Metrics
- **Tickers Monitored**: 538 USDT perpetual futures pairs
- **Timeframe**: 1 hour candles
- **Update Frequency**: Real-time (every candle update)
- **Broadcast Latency**: <100ms
- **Data Retention**: All detected patterns (historical + active)

### Architecture Pattern
**Actor Model** - Each ticker operates as an independent actor with its own:
- WebSocket connection to Binance
- State management (TickerDynamic)
- Pattern detection logic (FibaUpdater)
- Recovery mechanism (TickerRecoverer)

---

## Core Components

### 1. Application (Orchestrator)
**File**: `shared/application.py`

**Responsibilities**:
- Component initialization with dependency injection
- Lifecycle management (startup/shutdown)
- Signal handling (SIGTERM, SIGINT)
- Graceful shutdown coordination

**Startup Sequence**:
1. Initialize logging system
2. Initialize database connection
3. Initialize Binance client
4. Create shared components (HistoricalDataLoader, StreamFactory, etc.)
5. Start services (WebSocket server, REST API, HealthChecker)
6. Load tickers from database
7. Start tickers sequentially (1.2s interval for rate limiting)
8. Start periodic synchronization

---

### 2. Ticker Manager
**File**: `core/ticker_manager.py`

**Responsibilities**:
- Manage all ticker actors (TickerTask instances)
- Sequential ticker startup (respects Binance rate limits)
- Global operations (get states, reset fibas)
- Provide snapshot for WebSocket clients

**Key Methods**:
```python
async def start_all_tickers(ticker_infos: List[TickerInfo])
async def stop_all_tickers()
def get_ticker_state(symbol: str) -> TickerDynamic
def get_snapshot_for_broadcast() -> List[Dict]
async def reset_fiba(symbol: str, direction: Direction)
```

---

### 3. Ticker Task (Actor)
**File**: `core/ticker_task.py`

**Responsibilities**:
- Manage single ticker lifecycle
- WebSocket connection to Binance
- Candle processing via FibaUpdater
- State broadcasting
- Recovery after disconnects

**State Machine**:
```
INITIALIZING → RECOVERING → STREAMING
              ↓             ↓
            ERROR ←────────┘
```

**Lifecycle**:
1. **INITIALIZING**: Load ticker info from database
2. **RECOVERING**: 
   - Check for open fibas in database
   - Load historical candles (200 default)
   - Process candles to rebuild state
3. **STREAMING**:
   - Connect WebSocket to Binance
   - Process real-time candles
   - Broadcast updates
   - Handle reconnects automatically

---

### 4. Fiba Updater (Pattern Detection)
**File**: `core/fiba_updater.py`

**Responsibilities**:
- Fibonacci pattern detection for LONG and SHORT directions
- State transitions (IDLE → FORMING → ACTIVE → CLOSED)
- Bad pattern filtering (bad_begin, bad_pump)
- Extremum tracking
- Database persistence

**Key Algorithm**:
```python
For each candle:
  1. Check reset conditions (extremum not updated, timeout)
  2. Update extremum (high for LONG, low for SHORT)
  3. Check fiba state:
     - IDLE: Wait for price movement
     - FORMING: Track percentage (0-50%)
     - ACTIVE: Track percentage (50-100%)
  4. Check close conditions (100% reached)
  5. Save to database if state changed
  6. Broadcast update
```

**Important**: 
- Historical mode (RECOVERING): Uses candle timestamp for extremum_time
- Streaming mode: Uses current time for extremum_time (real-time accuracy)

---

### 5. Historical Data Loader
**File**: `core/historical_data_loader.py`

**Responsibilities**:
- Fetch historical candles from Binance REST API
- Smart recovery (fetch only missing candles)
- Handle Binance API limits (1500 candles max)

**Methods**:
```python
async def fetch_initial_candles(symbol, count=200) -> List[Candle]
async def fetch_candles_since(symbol, since_timestamp) -> List[Candle]
```

---

### 6. Binance Stream Factory
**File**: `services/binance_stream_factory.py`

**Responsibilities**:
- Create WebSocket streams using python-binance
- Manage stream lifecycle with async context managers
- Automatic reconnection (built into python-binance)
- Task tracking and cleanup

**Usage**:
```python
stream_key = await factory.start_kline_stream(
    symbol="BTCUSDT",
    interval="1h",
    message_handler=callback
)

# Stop stream
await factory.stop_stream(stream_key)
```

**Message Format** (from Binance):
```json
{
  "stream": "btcusdt@kline_1h",
  "data": {
    "e": "kline",
    "s": "BTCUSDT",
    "k": {
      "t": 1699123200000,
      "o": "34500.00",
      "h": "34800.00",
      "l": "34400.00",
      "c": "34750.00",
      "v": "1234.56",
      "x": true
    }
  }
}
```

---

### 7. Broadcast Manager (WebSocket Server)
**File**: `core/broadcast_manager.py`

**Responsibilities**:
- WebSocket server for client connections
- Broadcast ticker updates to all connected clients
- Client connection management
- Rate limiting per IP
- IP whitelist (file-based)

**Features**:
- Ping/Pong keep-alive (20s interval)
- Automatic snapshot on connect
- Rate limiting: 100 connections/minute per IP
- IP whitelist with instant updates (reads file on each connection)

**Message Types**:
```javascript
// System message (on connect)
{
  type: "system",
  event: "connected",
  message: "Connected to Fiba Tracker",
  timestamp: 1699123456789
}

// Snapshot (initial state)
{
  type: "snapshot",
  tickers: [
    {
      type: "ticker_update",
      symbol: "BTCUSDT",
      status: "streaming",
      timestamp: 1699123456789,
      long_fiba: { ... },
      short_fiba: { ... }
    },
    // ... more tickers
  ],
  timestamp: 1699123456789
}

// Ticker update (real-time)
{
  type: "ticker_update",
  symbol: "BTCUSDT",
  status: "streaming",
  timestamp: 1699123456789,
  long_fiba: {
    status: "active",
    percentage: 65.5,
    current_lvl: 655,
    start_price: 34500.00,
    extremum_price: 36800.00,
    start_time: 1699120000000,
    extremum_time: 1699123456789,
    bars_count: 5,
    bars_since_extremum: 2
  },
  short_fiba: { ... }
}

// Ticker status (during recovery)
{
  type: "ticker_status",
  symbol: "BTCUSDT",
  status: "recovering",
  message: "Loading historical data...",
  timestamp: 1699123456789
}
```

---

### 8. REST API Service
**File**: `services/rest_api_service.py`

**Technology**: FastAPI + Uvicorn

**Features**:
- Rate limiting: 200 requests/minute per IP
- IP whitelist (same file as WebSocket)
- CORS enabled
- Admin endpoints with API key authentication

**Endpoints**: See [REST API](#rest-api) section

---

### 9. Ticker Synchronizer
**File**: `core/ticker_synchronizer.py`

**Responsibilities**:
- Periodic sync with `main.ticker` database table (every 60s)
- Detect new tickers and start them
- Detect removed tickers and stop them
- Handle sync errors gracefully

---

### 10. Health Checker
**File**: `core/health_checker.py`

**Responsibilities**:
- Periodic health checks (every 30s)
- Monitor ticker states
- Database connectivity checks
- WebSocket server status
- System resource monitoring

---

### 11. Rate Limiter & IP Whitelist
**File**: `utils/rate_limiter.py`

**RateLimiter**:
- Token bucket algorithm
- Per-IP tracking
- In-memory storage
- Automatic cleanup of old entries

**IPWhitelist**:
- File-based whitelist (`whitelist.txt`)
- Reads file on EVERY connection check (instant updates!)
- No restart needed to add/remove IPs
- API for dynamic management

---

## Data Flow

### 1. Ticker Startup Flow
```
Application.start()
  ↓
TickerManager.start_all_tickers()
  ↓
For each ticker (sequential, 1.2s delay):
  ↓
TickerTask.start()
  ↓
TickerRecoverer.recover()
  ├─→ Check database for open fibas
  ├─→ Fetch historical candles
  └─→ Process candles through FibaUpdater
  ↓
Start WebSocket stream
  ↓
Status: STREAMING
```

---

### 2. Real-Time Candle Processing Flow
```
Binance WebSocket
  ↓ (kline message)
BinanceStreamFactory
  ↓ (parsed message)
TickerTask._handle_kline_message()
  ↓ (Candle object)
FibaUpdater.process_candle()
  ├─→ Process LONG direction
  │   ├─→ Check reset conditions
  │   ├─→ Update extremum
  │   ├─→ Calculate percentage
  │   ├─→ Update state
  │   └─→ Save to database if changed
  │
  └─→ Process SHORT direction
      └─→ (same logic)
  ↓
TickerTask._broadcast_ticker_update()
  ↓
BroadcastManager.broadcast()
  ↓
All WebSocket clients receive update
```

---

### 3. WebSocket Client Connection Flow
```
Client connects to ws://host:8765
  ↓
BroadcastManager._handle_client()
  ↓
Check IP whitelist (read file)
  ├─→ Not in whitelist → Close connection (1008)
  └─→ In whitelist → Continue
  ↓
Check rate limit
  ├─→ Exceeded → Close connection (1008)
  └─→ OK → Continue
  ↓
Send "connected" system message
  ↓
Send snapshot (all STREAMING tickers)
  ↓
Keep connection open
  ↓
Receive real-time ticker_update messages
```

---

## Fibonacci Detection Algorithm

### Core Concept
Track price movements from start point to extremum, measuring progress through Fibonacci levels (0% → 100%).

### Levels
```
Level    Percentage   Description
-----    ----------   -----------
0        0%           Start price
236      23.6%        First Fibonacci level
382      38.2%        Second Fibonacci level
500      50.0%        Halfway point (FORMING → ACTIVE transition)
618      61.8%        Golden ratio
786      78.6%        Strong level
1000     100%         Extremum price (close condition)
```

---

### LONG Direction Algorithm

**Start Condition**:
- Previous fiba is IDLE or doesn't exist
- Price makes new high

**Extremum Update**:
- `extremum = max(candle.high, current_extremum)`

**Percentage Calculation**:
```python
percentage = ((candle.close - start_price) / (extremum_price - start_price)) * 100
```

**State Transitions**:
1. **IDLE → FORMING**: When new extremum detected
2. **FORMING → ACTIVE**: When percentage >= 50%
3. **ACTIVE → CLOSED_100**: When percentage >= 100%

**Reset Conditions**:
- Extremum not updated for `MAX_BARS_SINCE_EXTREMUM` bars (200)
- Total bars in fiba exceeds `MAX_BARS_IN_FIBA` (300)

**Bad Pattern Filters**:
- **bad_begin**: First candle moves >= `MIN_PERCENTAGE * BAD_BEGIN_MULTIPLIER` (10% * 2.0 = 20%)
- **bad_pump**: Single candle moves >= `MIN_PERCENTAGE * BAD_PUMP_MULTIPLIER` (10% * 2.5 = 25%)

---

### SHORT Direction Algorithm

**Start Condition**:
- Previous fiba is IDLE or doesn't exist
- Price makes new low

**Extremum Update**:
- `extremum = min(candle.low, current_extremum)`

**Percentage Calculation**:
```python
percentage = ((start_price - candle.close) / (start_price - extremum_price)) * 100
```

**State Transitions**: Same as LONG

**Reset Conditions**: Same as LONG

**Bad Pattern Filters**: Same as LONG (but inverted direction)

---

### Important Notes

1. **Extremum Time**:
   - **Recovery mode**: Uses `candle.timestamp` (historical accuracy)
   - **Streaming mode**: Uses `current_time` (real-time precision)

2. **Both Directions**:
   - LONG and SHORT fibas always exist simultaneously
   - Each has independent state and lifecycle

3. **Database Persistence**:
   - Only state changes are saved (not every candle)
   - Reduces database load significantly

---

## WebSocket Protocol

### Connection
```javascript
const ws = new WebSocket('ws://host:8765');

ws.onopen = () => {
  console.log('Connected');
};

ws.onmessage = (event) => {
  const msg = JSON.parse(event.data);
  
  switch(msg.type) {
    case 'system':
      // Handle system events
      break;
    case 'snapshot':
      // Initial state of all tickers
      break;
    case 'ticker_update':
      // Real-time ticker update
      break;
    case 'ticker_status':
      // Ticker status change
      break;
  }
};
```

### Message Types

**1. System Message**:
```json
{
  "type": "system",
  "event": "connected",
  "message": "Connected to Fiba Tracker",
  "timestamp": 1699123456789
}
```

**2. Snapshot** (on connect):
```json
{
  "type": "snapshot",
  "tickers": [/* array of ticker_update objects */],
  "timestamp": 1699123456789
}
```

**3. Ticker Update** (real-time):
```json
{
  "type": "ticker_update",
  "symbol": "BTCUSDT",
  "status": "streaming",
  "timestamp": 1699123456789,
  "long_fiba": {
    "status": "active",
    "percentage": 65.5,
    "current_lvl": 655,
    "lowest_lvl": 500,
    "start_price": 34500.00,
    "extremum_price": 36800.00,
    "start_time": 1699120000000,
    "extremum_time": 1699123456789,
    "bars_count": 5,
    "bars_since_extremum": 2,
    "bad_pattern": "none"
  },
  "short_fiba": { /* same structure */ }
}
```

**4. Ticker Status** (during recovery):
```json
{
  "type": "ticker_status",
  "symbol": "BTCUSDT",
  "status": "recovering",
  "message": "Loading historical data...",
  "timestamp": 1699123456789
}
```

---

## REST API

### Base URL
```
http://host:8000/api
```

### Endpoints

#### Health Check
```http
GET /api/health
```

**Response**:
```json
{
  "status": "healthy",
  "uptime_seconds": 3600,
  "tickers": {
    "total": 538,
    "streaming": 536,
    "recovering": 2,
    "error": 0
  },
  "database": {
    "connected": true,
    "latency_ms": 5
  },
  "websocket": {
    "active_connections": 3,
    "total_connections": 15,
    "total_messages_sent": 1234567
  },
  "system": {
    "cpu_percent": 45.2,
    "memory_percent": 62.8
  }
}
```

---

#### List Tickers
```http
GET /api/tickers
```

**Response**:
```json
{
  "count": 538,
  "symbols": ["BTCUSDT", "ETHUSDT", ...]
}
```

---

#### Get Ticker State
```http
GET /api/tickers/{symbol}
```

**Example**: `GET /api/tickers/BTCUSDT`

**Response**:
```json
{
  "symbol": "BTCUSDT",
  "status": "streaming",
  "long_fiba": { /* fiba data */ },
  "short_fiba": { /* fiba data */ }
}
```

**Error**: `404 Not Found` if ticker doesn't exist

---

#### Reset Fiba
```http
POST /api/tickers/{symbol}/reset
Content-Type: application/json

{
  "symbol": "BTCUSDT",
  "direction": "LONG"
}
```

**Response**:
```json
{
  "success": true,
  "message": "Reset LONG fiba for BTCUSDT"
}
```

---

#### Get Statistics
```http
GET /api/statistics
```

**Response**: Same as `/health`

---

#### Version Info
```http
GET /api/version
```

**Response**:
```json
{
  "api_version": "1.0.0",
  "service": "Fiba Tracker",
  "status": "running"
}
```

---

### Admin Endpoints (Protected by API Key)

#### Add IP to Whitelist
```http
POST /api/admin/whitelist/add?ip=192.168.1.100&admin_key=YOUR_KEY
```

**Response**:
```json
{
  "success": true,
  "message": "Added 192.168.1.100 to whitelist",
  "ip": "192.168.1.100"
}
```

---

#### Remove IP from Whitelist
```http
POST /api/admin/whitelist/remove?ip=192.168.1.100&admin_key=YOUR_KEY
```

---

#### Get Whitelist
```http
GET /api/admin/whitelist?admin_key=YOUR_KEY
```

**Response**:
```json
{
  "whitelist_enabled": true,
  "allowed_ips": ["127.0.0.1", "192.168.1.100"],
  "count": 2
}
```

---

## Database Schema

### Tables

#### 1. `main.ticker`
Stores list of active tickers to monitor.

```sql
CREATE TABLE ticker (
    symbol VARCHAR(20) PRIMARY KEY,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);
```

**Purpose**: 
- Single source of truth for which tickers to monitor
- TickerSynchronizer reads this table every 60s
- Add ticker → system starts monitoring
- Remove ticker → system stops monitoring

---

#### 2. `fiba_tracker.fiba`
Stores all detected Fibonacci patterns.

```sql
CREATE TABLE fiba (
    fiba_id VARCHAR(100) PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    direction ENUM('LONG', 'SHORT') NOT NULL,
    status ENUM('forming', 'active', 'closed_100', 'closed_timeout', 
                'closed_consolidation', 'closed_manual') NOT NULL,
    bad_pattern ENUM('none', 'bad_begin', 'bad_pump') NOT NULL,
    
    start_price DECIMAL(20, 8) NOT NULL,
    extremum_price DECIMAL(20, 8) NOT NULL,
    percentage DECIMAL(10, 2) NOT NULL,
    current_lvl INT NOT NULL,
    lowest_lvl INT NOT NULL,
    
    start_time BIGINT NOT NULL,
    extremum_time BIGINT NOT NULL,
    bars_count INT NOT NULL,
    bars_since_extremum INT NOT NULL,
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    
    INDEX idx_symbol_direction (symbol, direction),
    INDEX idx_status (status),
    INDEX idx_created_at (created_at)
);
```

**fiba_id Format**: `{symbol}_{direction}_{start_time}`  
Example: `BTCUSDT_LONG_1699120000000`

---

## Security & Rate Limiting

### Features

1. **Rate Limiting**:
   - WebSocket: 100 connections/minute per IP
   - REST API: 200 requests/minute per IP
   - Token bucket algorithm
   - In-memory tracking

2. **IP Whitelist**:
   - File-based (`whitelist.txt`)
   - Reads on EVERY connection (instant updates)
   - No restart needed
   - Format: one IP per line, # for comments

3. **Admin API Key**:
   - Protects admin endpoints
   - Configured in `settings.py`

---

### Configuration

**settings.py**:
```python
# Rate Limiting
RATE_LIMITING_ENABLED = True
WEBSOCKET_MAX_REQUESTS = 100
REST_API_MAX_REQUESTS = 200

# IP Whitelist
WHITELIST_FILE = "whitelist.txt"  # None to allow all

# Admin Key
ADMIN_API_KEY = "your_secret_key_here"
```

**whitelist.txt**:
```
# Localhost
127.0.0.1

# Production servers
192.168.1.100
203.0.113.50
```

---

### Dynamic IP Management

**Via API**:
```bash
# Add IP
curl -X POST "http://host:8000/api/admin/whitelist/add?ip=1.2.3.4&admin_key=KEY"

# Remove IP
curl -X POST "http://host:8000/api/admin/whitelist/remove?ip=1.2.3.4&admin_key=KEY"

# Get list
curl "http://host:8000/api/admin/whitelist?admin_key=KEY"
```

**Via File** (instant update, no restart):
```bash
# Edit file
nano whitelist.txt

# Add IP
echo "1.2.3.4" >> whitelist.txt

# Changes take effect IMMEDIATELY on next connection
```

---

## Deployment

### System Requirements

- **OS**: Linux (Ubuntu 20.04+ recommended)
- **Python**: 3.11+
- **Database**: MariaDB 10.6+
- **RAM**: 4 GB minimum (8 GB recommended for 538 tickers)
- **CPU**: 4 cores minimum
- **Storage**: 50 GB (with log rotation)

---

### Configuration Files

**settings.py** (main configuration):
- Binance API credentials
- Database connection
- Fibonacci detection parameters
- Logging settings
- Rate limiting
- WebSocket/REST API settings

**whitelist.txt** (IP whitelist):
- One IP per line
- Comments with #
- Read on every connection

---

### Logging

**Structure**:
```
logs/
└── YYYY-MM-DD_HH-MM-SS/     # Session directory
    ├── system/
    │   └── app.log           # System logs
    └── tickers/
        ├── BTCUSDT/
        │   └── ticker.log    # Per-ticker logs
        └── ...
```

**Configuration**:
```python
LOG_LEVEL = "INFO"              # DEBUG, INFO, WARNING, ERROR
LOG_MAX_BYTES = 10_000_000      # 10 MB per file
LOG_BACKUP_COUNT = 5            # Keep 5 backup files
DETAILED_CANDLE_LOGGING = False # Enable for debugging (WARNING: HUGE logs!)
```

**Log Sizes**:
- `DETAILED_CANDLE_LOGGING = True`: ~5 GB per session (50-60 MB per ticker)
- `DETAILED_CANDLE_LOGGING = False`: ~500 MB per session

**Recommendation**: 
- Production: `DETAILED_CANDLE_LOGGING = False`, `LOG_LEVEL = "INFO"`
- Development: `DETAILED_CANDLE_LOGGING = True`, `LOG_LEVEL = "DEBUG"`

---

### Running in Production

**With screen**:
```bash
screen -S fiba_tracker
cd /docker/NewFiba
python main.py

# Detach: Ctrl+A, D
# Reattach: screen -r fiba_tracker
```

**With systemd**:
```ini
# /etc/systemd/system/fiba-tracker.service
[Unit]
Description=Fiba Tracker
After=network.target mariadb.service

[Service]
Type=simple
User=root
WorkingDirectory=/docker/NewFiba
ExecStart=/docker/NewFiba/.venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
systemctl enable fiba-tracker
systemctl start fiba-tracker
systemctl status fiba-tracker
```

---

### Monitoring

**Health Check**:
```bash
curl http://localhost:8000/api/health
```

**WebSocket Connection**:
```bash
# Using wscat
wscat -c ws://localhost:8765
```

**Logs**:
```bash
# System logs
tail -f logs/*/system/app.log

# Specific ticker
tail -f logs/*/tickers/BTCUSDT/ticker.log
```

---

### Backup & Recovery

**Database Backup**:
```bash
mysqldump -u root -p fiba_tracker > backup.sql
```

**Restore**:
```bash
mysql -u root -p fiba_tracker < backup.sql
```

**Configuration Backup**:
```bash
cp settings.py settings.py.backup
cp whitelist.txt whitelist.txt.backup
```

---

## Performance Considerations

### Binance API Limits

**WebSocket**:
- Max 300 connections per 5 minutes per IP
- Solution: Sequential startup with 1.2s interval (538 × 1.2s = 646s ≈ 10 minutes)

**REST API**:
- Max 1200 requests per minute (weight-based)
- Max 1500 candles per request
- Solution: Smart recovery (fetch only missing candles)

---

### Memory Usage

**Per Ticker**:
- TickerTask: ~100 KB
- FibaUpdater: ~50 KB
- WebSocket connection: ~50 KB
- Total: ~200 KB per ticker

**Total for 538 tickers**: ~110 MB

**Plus**:
- Python runtime: ~500 MB
- Database connections: ~100 MB
- Buffers/caches: ~500 MB
- **Total**: ~1.2 GB typical usage

---

### CPU Usage

**Idle**: 5-10% (waiting for WebSocket messages)

**Active** (processing candles): 30-50%

**Startup**: 80-100% (loading 538 tickers × 200 candles each)

---

### Database Load

**Writes**:
- Only on state changes (not every candle)
- ~10-50 writes per minute (all tickers combined)
- Very low load

**Reads**:
- On startup: Load ticker list + open fibas
- During recovery: Check for open fibas per ticker
- Moderate load during startup, minimal during operation

---

## Future Enhancements

### Planned Features

1. **Multi-Timeframe Support**:
   - 15m, 1h, 4h, 1d timeframes
   - Cross-timeframe analysis

2. **Advanced Filtering**:
   - Volume-based filters
   - Volatility filters
   - Market cap filters

3. **Alert System**:
   - Email notifications
   - Telegram alerts (already has TelegramNotifier)
   - Webhook integration

4. **Historical Analysis**:
   - Backtesting engine
   - Pattern success rate statistics
   - Performance metrics

5. **Web Dashboard**:
   - Real-time visualization
   - Historical pattern browser
   - System monitoring

---

## Troubleshooting

### Common Issues

**1. WebSocket timeout "No message in 180 seconds"**:
- **Cause**: Not using async context manager properly
- **Solution**: Use `async with stream as s:` pattern in BinanceStreamFactory

**2. Logs too large**:
- **Cause**: `DETAILED_CANDLE_LOGGING = True`
- **Solution**: Set to `False` in production

**3. Rate limit errors from Binance**:
- **Cause**: Starting tickers too fast
- **Solution**: Use `TICKER_STARTUP_INTERVAL = 1.2` (default)

**4. Database connection errors**:
- **Cause**: Connection pool exhausted
- **Solution**: Increase `DB_POOL_SIZE` in settings

**5. Memory usage growing over time**:
- **Cause**: Not enough cleanup in rate limiter
- **Solution**: Check `cleanup_interval` setting (default 300s)

---

## License

MIT License - See LICENSE file

---

## Support

- **GitHub**: https://github.com/yourusername/fiba-tracker
- **Issues**: https://github.com/yourusername/fiba-tracker/issues
- **Documentation**: This file

---

**Last Updated**: 2025-12-18
**Version**: 1.0.0