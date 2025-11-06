# Fiba Tracker - Development Changelog

## Phase 3: Management (75% Complete 🚧)

### TickerRecoverer
**File**: `core/ticker_recoverer.py`

**Features**:
- ✅ Smart recovery strategy (open vs closed fibas)
- ✅ `load_latest_fibas()` - Gets last fiba regardless of status
- ✅ Auto-close old open fibas (> 900 bars) with TIMEOUT
- ✅ Smart candle fetching:
  - No fibas → fetch 200 initial candles
  - Open fiba (< 900 bars) → fetch from start_time (NO LIMIT)
  - Open fiba (> 900 bars) → close with TIMEOUT, fetch recent 900
  - Closed fiba (< 200 bars ago) → fetch from close bar
  - Closed fiba (> 200 bars ago) → fetch recent 200

**Recovery Flow**:
1. Load latest fibas from DB (open or closed)
2. Calculate fetch start time (smart logic)
3. Close old open fibas if needed (> 900 bars)
4. Fetch historical candles
5. Create TickerDynamic (use open fibas, create new for closed)
6. Process all candles via FibaUpdater
7. Mark as synced

### TickerTask
**File**: `core/ticker_task.py`

**Features**:
- ✅ Actor pattern for single ticker
- ✅ Lifecycle management (start → recover → stream → stop)
- ✅ WebSocket stream handling via BinanceStreamFactory
- ✅ Reconnect logic with linear backoff [1,2,3,5,10,15,30,60]s
- ✅ 5-minute disconnect threshold → full recovery
- ✅ Fatal error handling (FibaUpdater errors → stop ticker)
- ✅ State broadcasting (ticker_update, ticker_status)
- ✅ Manual fiba reset API
- ✅ Telegram notifications for errors

**States**:
- INITIALIZING → RECOVERING → STREAMING → (ERROR)

**Reconnect Strategy**:
- Linear backoff: 1s, 2s, 3s, 5s, 10s, 15s, 30s, 60s
- If disconnect > 5 minutes → full recovery
- After 8 failed attempts → notify Telegram, stop ticker

### TickerManager
**File**: `core/ticker_manager.py`

**Features**:
- ✅ Manages all TickerTask instances
- ✅ Sequential startup (1.2 sec interval) - respects Binance 300 conn/5min limit
- ✅ Parallel shutdown for fast cleanup
- ✅ Shared vs ticker-specific component management:
  - **Shared**: TickerRecoverer, DBManager, StreamFactory, Broadcast, Telegram
  - **Ticker-specific**: Logger, FibaUpdater
- ✅ Global operations:
  - `get_ticker_state(symbol)` - Get state for one ticker
  - `get_all_states()` - Get all states
  - `reset_fiba(symbol, direction)` - Manual reset
  - `start_ticker()` / `stop_ticker()` - Dynamic control

**Startup Flow**:
```
For each ticker (sequential):
1. Create TickerTask
2. Start ticker (recovery + WebSocket)
3. Store in dict
4. Wait 1.2 seconds
→ 250 tickers × 1.2s = 300s = 5 minutes ✅
```

### BinanceStreamFactory
**File**: `services/binance_stream_factory.py`

**Features**:
- ✅ Factory pattern for WebSocket streams
- ✅ Clean separation of concerns
- ✅ Reusable across different stream types

---

## Phase 2: Core Logic (Completed ✅)

### Data Models
- ✅ `models/enums.py` - All enums (TickerStatus, FibaStatus, BadPattern, ExitReason, Direction)
- ✅ `models/candle.py` - OHLCV candle structure
- ✅ `models/fiba.py` - Fibonacci structure with levels calculation
- ✅ `models/ticker_info.py` - Static ticker configuration
- ✅ `models/ticker_dynamic.py` - Dynamic ticker state (ephemeral)

### Database Layer
- ✅ `database/models.py` - SQLAlchemy models (FibaDBModel, TickerInfoDBModel)
- ✅ `database/db_manager.py` - Database operations (MariaDB + async)

### Infrastructure
- ✅ `utils/logger.py` - Logging configuration
- ✅ `config.example.py` - Configuration template

---

## Phase 2: Core Logic (Completed ✅)

### FibaUpdater (Async + DB Integration)
**File**: `core/fiba_updater.py`

**Features**:
- ✅ Unified processing (works for historical and real-time)
- ✅ Async with DBManager integration
- ✅ Smart save logic with `needs_save` flag
- ✅ BadPattern support (BAD_BEGIN, BAD_PUMP, BAD_REVERSAL)
- ✅ current_lvl and lowest_lvl tracking
- ✅ Automatic DB saves for significant changes
- ✅ Automatic fiba closing on resets

**Order of Operations**:
1. Update extremum
2. Update current_lvl/lowest_lvl
3. Check forming_reset (bars >= 2)
4. Check timeout/consolidation
5. Increment bars (if new candle)
6. Check bad_patterns
7. Check forming_to_active
8. Check level_500
9. Determine needs_save
10. Save to DB if needed

**When Saves to DB**:
- FORMING → ACTIVE/BAD_* (first save)
- Extremum updated (ACTIVE only)
- Status changed (except to FORMING)
- New candle (ACTIVE only)

### HistoricalDataLoader
**File**: `core/historical_data_loader.py`

**Features**:
- ✅ Simple HTTP loader (no queueing)
- ✅ Uses shared `binance_client` from Application
- ✅ Two methods: `fetch_candles()` and `fetch_candles_since()`
- ✅ Safety trim for large responses

**Methods**:
```python
async def fetch_candles(symbol, interval, limit) -> List[Candle]
    # Fetch recent N candles

async def fetch_candles_since(symbol, interval, start_time) -> List[Candle]
    # Fetch from specific time to now
```

### TickerRecoverer (Smart Recovery)
**File**: `core/ticker_recoverer.py`

**Features**:
- ✅ Loads active fibas from DB
- ✅ Smart candle fetching strategy
- ✅ Creates TickerDynamic with loaded/new fibas
- ✅ Processes all candles via FibaUpdater

**Recovery Strategy**:
1. Load active fibas from DB (if exist)
2. Determine candles to fetch:
   - No fibas → INITIAL_CANDLES_COUNT (200)
   - Fibas exist → from earliest start_time (max MAX_RECOVERY_CANDLES)
3. Create TickerDynamic
4. Fill recent_candles
5. Process via FibaUpdater
6. Mark as synced

---

## Phase 3: Management (Not Started)

### Planned Components
- ⏳ `core/ticker_task.py` - Actor for single ticker (WebSocket + processing)
- ⏳ `core/ticker_manager.py` - Manages all ticker actors
- ⏳ `core/ticker_synchronizer.py` - Syncs with main.ticker table

---

## Phase 4: Communication (Not Started)

### Planned Components
- ⏳ `services/binance_websocket_manager.py` - Binance WebSocket streams
- ⏳ `services/broadcast_manager.py` - WebSocket server for clients
- ⏳ `services/rest_api_service.py` - REST API (FastAPI)
- ⏳ `services/telegram_notifier.py` - Error notifications to Telegram

---

## Phase 5: Integration (Not Started)

### Planned Components
- ⏳ `shared/application.py` - Application orchestrator
- ⏳ `main.py` - Entry point
- ⏳ Testing & debugging
- ⏳ Documentation

---

## Key Architectural Decisions

### 1. BadPattern Design (2025-01-05)
**Problem**: How to handle bad patterns detected during FORMING phase?

**Solution**: 
- Added `BadPattern` enum (temporary marking)
- `bad_pattern` field in Fiba (NOT the status)
- First detected pattern has priority
- Applied to status on FORMING → ACTIVE transition
- Stored in DB and broadcasted

**Rationale**: Separates detection (during FORMING) from status (when ACTIVE)

---

### 2. FibaUpdater Async + DB (2025-01-05)
**Problem**: Who is responsible for saving fibas to DB?

**Solution**: 
- Made FibaUpdater async
- Passed DBManager to FibaUpdater
- FibaUpdater saves automatically on significant changes

**Rationale**: 
- FibaUpdater knows WHEN changes happen
- Avoids tracking changes in TickerTask
- Single responsibility - change detection and persistence together

---

### 3. Smart Recovery Strategy (2025-01-05)
**Problem**: How to recover after disconnect/restart?

**Solution**: 
- Load active fibas from DB (if exist)
- Fetch from earliest start_time (max 200 candles)
- Process all candles - FibaUpdater handles transitions

**Rationale**: 
- Continues ACTIVE fibas if valid
- Resets automatically if needed (level_500, timeout)
- No manual fiba closing required

---

### 4. HistoricalDataLoader Without Queue (2025-01-05)
**Problem**: How to handle 600 concurrent requests during recovery?

**Solution**: 
- Simple loader without queueing
- Application controls concurrency via sequential startup (1.2 sec interval)

**Rationale**: 
- Sequential startup respects WebSocket limits (300/5min)
- No burst requests at 2400 weight/min limit
- Simpler implementation

---

### 5. current_lvl and lowest_lvl Tracking (2025-01-05)
**Problem**: Need to track retracement depth for analysis

**Solution**: 
- Added `current_lvl` (current Fibonacci level from close)
- Added `lowest_lvl` (deepest retracement reached)
- Updated every candle
- Stored in DB and broadcasted

**Rationale**: 
- Provides valuable data for clients
- Tracks how deep fibas retrace
- Useful for entry/exit strategies

---

## Configuration Constants

```python
# Fiba Detection
MIN_PERCENTAGE_FOR_ACTIVE = 10.0
MIN_BARS_FOR_ACTIVE = 2
FORMING_LEVEL = 500  # 50%
BAD_BEGIN_LEVEL = 400  # 40%
BAD_BEGIN_MULTIPLIER = 2.0
BAD_PUMP_MULTIPLIER = 2.5

# Timeouts
MAX_BARS_IN_FIBA = 300
MAX_BARS_SINCE_EXTREMUM = 200

# Recovery
INITIAL_CANDLES_COUNT = 200
MAX_RECOVERY_CANDLES = 200

# Startup
TICKER_STARTUP_INTERVAL = 1.2  # seconds
```

---

## Fibonacci Levels Reference

```
Level 0    = extremum_price (0% retracement)
Level 236  = 23.6% retracement
Level 382  = 38.2% retracement  
Level 400  = 40% (bad_begin_level)
Level 500  = 50% retracement (forming_level, reset trigger)
Level 618  = 61.8% retracement
Level 786  = 78.6% retracement
Level 1000 = start_price (100% retracement)
```

**IMPORTANT**: Levels calculated FROM EXTREMUM TO START
- `level_to_price(0)` returns extremum_price
- `level_to_price(1000)` returns start_price

---

## Database Schema

### fiba_tracker.fiba table
```sql
CREATE TABLE fiba (
    fiba_id VARCHAR(100) PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    direct
---

## Bug Fixes & Improvements (Session 2025-01-05)

### Critical Fixes
1. **DBManager** - Added `sql_echo` parameter
   - Control SQL query logging via config
   - `DB_SQL_ECHO = True/False` in config
   - Useful for debugging and development

2. **TickerRecoverer** - Fixed dataclass attribute issue
   - ❌ Was: `fiba._needs_timeout_close = True` (dynamic attribute)
   - ✅ Now: Returns `tuple[candles, fibas_to_close]`
   - Proper separation of concerns

3. **TickerTask** - Removed non-existent method
   - ❌ Was: `TickerDynamic.create_initial()`
   - ✅ Now: Direct status message broadcast
   - TickerRecoverer creates full TickerDynamic

4. **TickerTask** - Fixed None disconnect_time
   - Added safety check in `_reconnect_with_retry()`
   - Prevents `TypeError` on disconnect_time arithmetic
   - Sets to current time if None

5. **TickerManager** - Fixed logger import
   - ❌ Was: `get_logger()` (doesn't exist)
   - ✅ Now: `get_ticker_logger(symbol)`
   - Proper ticker-specific logging

### Configuration Updates
- Added `DB_SQL_ECHO` for SQL debugging
- Added `MAX_OPEN_FIBA_AGE_CANDLES = 900` (37 days)
- Prevents Binance API pagination issues

### Logger Usage Clarification
**System Logger** (`get_system_logger()`):
- Application, TickerManager, TickerRecoverer
- HistoricalDataLoader, DBManager
- General system events

**Ticker Logger** (`get_ticker_logger(symbol)`):
- TickerTask, FibaUpdater
- Per-ticker isolated logs
- No console spam (console=False)

**Problems Logger** (`get_problems_logger()`):
- All ERROR level and above
- Centralized error tracking

---

**Changelog Version**: 2.0  
**Last Updated**: 2025-01-05  
**Next**: Phase 4 Services (BroadcastManager, REST API, TelegramNotifier)
dcast integration
   - Reconnect logic

2. Implement `TickerManager`
   - Start/stop tickers
   - Sequential startup (1.2 sec interval)
   - Reset fiba API

3. Implement `TickerSynchronizer`
   - Periodic sync with main.ticker
   - Auto-start new tickers
   - Auto-stop delisted tickers

### Future
- BinanceWebSocketManager
- BroadcastManager (Socket.IO)
- RestAPIService (FastAPI)
- Application orchestrator
- Testing suite
- Deployment documentation

---

## Testing Checklist

### Unit Tests Needed
- [ ] Fiba level calculations
- [ ] BadPattern detection logic
- [ ] FibaUpdater transitions
- [ ] TickerRecoverer strategies
- [ ] Database operations

### Integration Tests Needed
- [ ] Recovery from DB
- [ ] Historical data loading
- [ ] WebSocket stream processing
- [ ] Broadcast messages
- [ ] API endpoints

### Performance Tests Needed
- [ ] 600 tickers simultaneous
- [ ] Recovery time (full system)
- [ ] Memory usage
- [ ] Database query performance
- [ ] WebSocket message rate

---

*Last Updated: 2025-01-05*