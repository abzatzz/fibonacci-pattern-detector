# Fiba Tracker - Architecture Document

**Status**: Phase 1 COMPLETED ✅ (2025-01-04)  
**Version**: 1.1  
**Last Updated**: 2025-01-04

## Table of Contents
1. [Overview](#overview)
2. [System Architecture](#system-architecture)
3. [Data Models](#data-models)
4. [Database Schema](#database-schema)
5. [Core Modules](#core-modules)
6. [Services](#services)
7. [Configuration](#configuration)
8. [Project Structure](#project-structure)
9. [Implementation Plan](#implementation-plan)
10. [Development Guidelines](#development-guidelines)
11. [Implementation Progress](#implementation-progress)

---

## Overview

**Fiba Tracker** - система реального времени для обнаружения и трансляции уровней Fibonacci (Fiba) на всех активных USDT perpetual futures контрактах Binance (~600 торговых пар).

### Key Features
- ✅ Одновременная обработка ~600 торговых пар (1h timeframe)
- ✅ Real-time обнаружение Fibonacci структур (LONG и SHORT)
- ✅ WebSocket broadcast обновлений фиб (1 раз в секунду)
- ✅ REST API для управления и мониторинга
- ✅ Автоматическая синхронизация с Binance (новые/delisted тикеры)
- ✅ Восстановление состояния после disconnect/reboot
- ✅ Persistent storage (MariaDB)

### Technical Stack
- **Language**: Python 3.11+
- **Async Framework**: asyncio
- **Database**: MariaDB + SQLAlchemy (async)
- **WebSocket**: python-binance (Sam McShardy) для Binance, Socket.IO для clients
- **REST API**: FastAPI
- **Monitoring**: Prometheus metrics

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  LAYER 0: External Dependencies                             │
│  - Binance WebSocket API (klines 1h)                        │
│  - Binance REST API (historical data)                       │
│  - MariaDB (main.ticker table - external)                   │
└─────────────────────────────┬───────────────────────────────┘
                              │
┌─────────────────────────────▼───────────────────────────────┐
│  LAYER 1: Ticker Synchronization                            │
│  TickerSynchronizer                                         │
│  - Fetch active tickers from main.ticker                    │
│  - Auto-start new tickers                                   │
│  - Auto-stop delisted tickers                               │
│  - Schedule: every 1 hour                                   │
└─────────────────────────────┬───────────────────────────────┘
                              │
┌─────────────────────────────▼───────────────────────────────┐
│  LAYER 2: Ticker Processing (×600 async tasks)              │
│  TickerTask (Actor model)                                   │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ Initialization/Recovery Phase:                       │   │
│  │ 1. Load fibas from DB                                │   │
│  │ 2. If no fibas → fetch 200 candles                   │   │
│  │ 3. If fibas exist → fetch from start_time           │   │
│  │ 4. Process via FibaFinder                            │   │
│  │ 5. Mark as synced                                    │   │
│  │                                                       │   │
│  │ Streaming Phase:                                     │   │
│  │ 1. Subscribe to 1h kline stream                      │   │
│  │ 2. Process closed candles via FibaUpdater           │   │
│  │ 3. Save fibas to DB (only ACTIVE/BAD_*)             │   │
│  │ 4. Broadcast updates                                 │   │
│  └──────────────────────────────────────────────────────┘   │
└─────┬────────────────────────────────────────────────────┬───┘
      │                                                    │
┌─────▼──────────────────┐                      ┌─────────▼─────┐
│  FibaUpdater           │                      │  FibaFinder   │
│  (real-time)           │                      │  (historical) │
│  - Process 1 candle    │                      │  - Process N  │
│  - Update fibas        │                      │    candles    │
│  - Manage recent_candles│                     │  - Find fibas │
└────────────────────────┘                      └───────────────┘
      │                                                    │
┌─────▼────────────────────────────────────────────────────▼────┐
│  LAYER 3: Persistence                                         │
│  DBManager (MariaDB + SQLAlchemy)                             │
│  - fibas table (only ACTIVE/BAD_* statuses)                   │
└─────┬─────────────────────────────────────────────────────────┘
      │
┌─────▼─────────────────────────────────────────────────────────┐
│  LAYER 4: Broadcasting                                        │
│  BroadcastManager                                             │
│  - WebSocket server (Socket.IO)                               │
│  - Periodic broadcast (1 sec interval)                        │
│  - Rooms per symbol                                           │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│  LAYER 5: External Services                                   │
│  ┌─────────────────┐  ┌──────────────┐  ┌─────────────────┐  │
│  │ RestAPIService  │  │HealthChecker │  │MonitoringService│  │
│  │ (FastAPI)       │  │              │  │ (Prometheus)    │  │
│  └─────────────────┘  └──────────────┘  └─────────────────┘  │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│  ORCHESTRATOR: Application                                    │
│  - Initialize all modules                                     │
│  - Startup sequence                                           │
│  - Graceful shutdown                                          │
└───────────────────────────────────────────────────────────────┘
```

---

## Data Models

### TickerInfo
```python
@dataclass
class TickerInfo:
    """
    Static ticker information (loaded from main.ticker table)
    Simplified - only precision fields needed
    """
    symbol: str              # BTCUSDT (from name column)
    price_precision: int     # decimal places for price
    qty_precision: int       # decimal places for quantity
    
    def round_price(self, price: float) -> float
    def round_qty(self, quantity: float) -> float
```

**Note**: Loaded from `main.ticker` table where `status_id = 2` (trading tickers).

### TickerDynamic
```python
@dataclass
class TickerDynamic:
    """
    Dynamic ticker state (in-memory only, reconstructed from fibas)
    """
    symbol: str
    long_fiba: Fiba                    # ALWAYS exists (never None)
    short_fiba: Fiba                   # ALWAYS exists (never None)
    recent_candles: deque[Candle]      # Stored until ACTIVE or reset
    is_synced: bool                    # Recovery completed?
    last_sync_time: int                # Last sync timestamp
    processing_errors_count: int       # Error counter
    updated_at: int                    # Last update timestamp
```

**Important**: `TickerDynamic` is NOT persisted to DB. Only `Fiba` objects are stored.

### Fiba
```python
@dataclass
class Fiba:
    """
    Fibonacci structure
    Persisted to DB only when status != FORMING
    """
    # Identity
    fiba_id: str                       # Unique ID: SYMBOL_DIRECTION_TIMESTAMP
    symbol: str                        # BTCUSDT
    direction: Direction               # LONG or SHORT
    status: FibaStatus                 # FORMING, ACTIVE, BAD_BEGIN, BAD_PUMP, BAD_REVERSAL
    exit_reason: Optional[ExitReason]  # FORCED, RESET, TIMEOUT
    
    # Prices
    start_price: float                 # Starting price
    extremum_price: float              # Peak (LONG) or Bottom (SHORT)
    percentage: float                  # Move percentage
    
    # Timestamps
    start_time: int                    # Fiba start (ms)
    extremum_time: int                 # Extremum timestamp (ms)
    end_time: Optional[int]            # Close timestamp (ms)
    
    # Counters
    bars_count: int                    # Number of candles
    bars_since_extremum: int           # Candles since extremum update
    
    # Metadata
    created_at: int
    updated_at: int
    
    # Methods
    def level_to_price(self, level: int) -> float:
        """
        Convert Fibonacci level (0-1000) to price
        CRITICAL: Levels calculated FROM EXTREMUM TO START
        - Level 0 = extremum_price
        - Level 500 = 50% retracement back to start
        - Level 1000 = start_price
        """
        
    def price_to_level(self, price: float) -> int:
        """
        Convert price to Fibonacci level (0-1000)
        CRITICAL: Levels calculated FROM EXTREMUM TO START
        """
    
    def set_start_from_candle(self, candle_timestamp: int):
        """
        Set start_time from first candle and regenerate fiba_id
        Called when processing the first candle in a new fiba.
        """
        
    def to_dict(self) -> dict:
        """Serialize for JSON/broadcast"""
```

**CRITICAL**: Fibonacci levels are calculated **FROM EXTREMUM TO START**, not from start to extremum:
- LONG: Level 0 = high (extremum), Level 1000 = low (start)
- SHORT: Level 0 = low (extremum), Level 1000 = high (start)

### Candle
```python
@dataclass
class Candle:
    """
    OHLCV candle (1h timeframe)
    """
    timestamp: int       # Open time (ms)
    open: float
    high: float
    low: float
    close: float
    volume: float
    is_bullish: bool     # close >= open
```

### Enums
```python
class TickerStatus(Enum):
    INITIALIZING = "initializing"  # Starting up
    RECOVERING = "recovering"       # Loading historical data
    STREAMING = "streaming"         # Normal operation
    STOPPED = "stopped"             # Stopped
    ERROR = "error"                 # Error state

class FibaStatus(Enum):
    FORMING = "forming"             # Building impulse
    ACTIVE = "active"               # Confirmed impulse
    BAD_BEGIN = "bad_begin"         # Bad start pattern
    BAD_PUMP = "bad_pump"           # Pump pattern
    BAD_REVERSAL = "bad_reversal"   # Reversal pattern
    
    # Note: BAD_* statuses are broadcasted like ACTIVE
    # They represent active fibas with special patterns

class ExitReason(Enum):
    FORCED = "forced"     # Manual reset via API
    RESET = "reset"       # Natural reset (level 500 reached, etc.)
    TIMEOUT = "timeout"   # Closed due to disconnect > MAX_RECOVERY_CANDLES

class Direction(Enum):
    LONG = "long"
    SHORT = "short"
```

---

## Database Schema

### External Table (read-only)
```sql
-- Managed externally, read by application
-- Located in main schema (main.ticker)
main.ticker (
    id INT PRIMARY KEY AUTO_INCREMENT,
    name VARCHAR(20) NOT NULL,          -- Trading pair (BTCUSDT)
    price_precision INT NOT NULL,
    qty_precision INT NOT NULL,
    status_id INT NOT NULL,             -- 2 = trading/active
    tick_size FLOAT,
    step_size FLOAT,
    min_notional FLOAT,
    -- other fields managed externally
)

-- Application filters: WHERE status_id = 2
-- Application maps: name → symbol in TickerInfo
```

### Application Tables
```sql
-- Fibonacci structures (only ACTIVE/BAD_* statuses)
CREATE TABLE fibas (
    fiba_id VARCHAR(64) PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    direction VARCHAR(10) NOT NULL,
    status VARCHAR(20) NOT NULL,
    exit_reason VARCHAR(20),
    
    start_price DECIMAL(20, 8) NOT NULL,
    extremum_price DECIMAL(20, 8) NOT NULL,
    percentage DECIMAL(10, 4) NOT NULL,
    
    start_time BIGINT NOT NULL,
    extremum_time BIGINT NOT NULL,
    end_time BIGINT,
    
    bars_count INT NOT NULL,
    bars_since_extremum INT NOT NULL,
    
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    
    INDEX idx_symbol_direction (symbol, direction),
    INDEX idx_symbol_status (symbol, status),
    INDEX idx_status (status),
    INDEX idx_start_time (start_time)
);
```

**Storage Rules**:
- ✅ ACTIVE, BAD_BEGIN, BAD_PUMP, BAD_REVERSAL → saved to DB
- ❌ FORMING → NOT saved to DB (in-memory only)
- ✅ Closed fibas remain in DB with `end_time` and `exit_reason`

---

## Core Modules

### 1. DBManager
```python
class DBManager:
    """
    Database operations (MariaDB + SQLAlchemy async)
    """
    
    # Initialization
    async def init_db(self):
        """Create tables if not exist"""
    
    # TickerInfo operations (read-only from main.ticker)
    async def get_all_ticker_infos(self) -> List[TickerInfo]:
        """Load all active tickers from main.ticker"""
    
    async def get_ticker_info(self, symbol: str) -> Optional[TickerInfo]:
        """Load single ticker info"""
    
    # Fiba operations
    async def save_fiba(self, fiba: Fiba):
        """
        Save/update fiba (INSERT or UPDATE)
        Only if fiba.status != FORMING
        """
    
    async def load_fiba(self, fiba_id: str) -> Optional[Fiba]:
        """Load fiba by ID"""
    
    async def load_active_fibas(self, symbol: str) -> tuple[Optional[Fiba], Optional[Fiba]]:
        """
        Load active fibas for symbol (LONG, SHORT)
        Returns: (long_fiba, short_fiba)
        Only fibas with end_time = NULL
        """
    
    async def close_fiba(self, fiba_id: str, reason: ExitReason):
        """
        Close fiba (set end_time and exit_reason)
        """
```

### 2. TickerManager
```python
class TickerManager:
    """
    Manages lifecycle of all Ticker actors
    """
    
    def __init__(
        self,
        db_manager: DBManager,
        binance_manager: BinanceWebSocketManager,
        broadcast_manager: BroadcastManager,
        ticker_recoverer: TickerRecoverer,
        fiba_updater: FibaUpdater,
        config: Config
    ):
        self.tickers: Dict[str, Ticker] = {}
    
    async def start_ticker(self, ticker_info: TickerInfo):
        """
        Start ticker:
        1. Create Ticker instance
        2. Recover state via TickerRecoverer
        3. Subscribe to kline stream
        4. Start processing
        """
    
    async def stop_ticker(self, symbol: str, reason: ExitReason = ExitReason.FORCED):
        """
        Stop ticker:
        1. Close active fibas with reason
        2. Unsubscribe from stream
        3. Remove from self.tickers
        """
    
    async def restart_ticker(self, symbol: str):
        """Restart ticker (stop + start)"""
    
    async def get_ticker(self, symbol: str) -> Optional[Ticker]:
        """Get ticker instance"""
    
    async def get_all_tickers(self) -> Dict[str, Ticker]:
        """Get all tickers"""
    
    async def reset_fiba(self, symbol: str, direction: Direction):
        """
        Force reset fiba:
        1. Close with FORCED reason
        2. Create new FORMING
        3. Save to DB
        4. Broadcast update
        """
    
    async def stop_all_tickers(self, reason: ExitReason = ExitReason.TIMEOUT):
        """
        Graceful shutdown:
        Close all active fibas and stop all tickers
        """
```

### 3. Ticker (Actor)
```python
class Ticker:
    """
    Actor for single symbol
    Fully encapsulates processing logic
    """
    
    def __init__(
        self,
        info: TickerInfo,
        db_manager: DBManager,
        binance_manager: BinanceWebSocketManager,
        broadcast_manager: BroadcastManager,
        fiba_updater: FibaUpdater,
        config: Config
    ):
        self.info = info
        self.dynamic: Optional[TickerDynamic] = None
        self.status: TickerStatus = TickerStatus.INITIALIZING
        self.kline_stream = None
    
    async def start(self):
        """
        1. Set status = RECOVERING
        2. Load fibas from DB via TickerRecoverer
        3. Initialize TickerDynamic
        4. Subscribe to kline stream
        5. Set status = STREAMING
        """
    
    async def stop(self):
        """
        1. Unsubscribe from stream
        2. Set status = STOPPED
        """
    
    async def process_kline(self, kline_data: dict):
        """
        Process kline event:
        1. Check is_closed flag
        2. Create Candle object
        3. Call fiba_updater.process_candle()
        4. Update self.dynamic
        5. Save fibas to DB (if status != FORMING)
        6. Broadcast update
        """
    
    async def reset_fiba(self, direction: Direction, reason: ExitReason):
        """
        Force reset fiba:
        1. Close current fiba with reason
        2. Create new FORMING
        3. Save to DB
        4. Broadcast update
        """
    
    def get_state(self) -> dict:
        """Get current state for API/monitoring"""
```

### 4. TickerSynchronizer
```python
class TickerSynchronizer:
    """
    Synchronizes active tickers with main.ticker table
    """
    
    async def fetch_active_tickers(self) -> List[TickerInfo]:
        """
        Fetch all active USDT perpetual futures from main.ticker
        Returns: List[TickerInfo]
        """
    
    async def sync_tickers(self) -> SyncResult:
        """
        Synchronize with main.ticker:
        1. Fetch active tickers
        2. Load current tickers from TickerManager
        3. Detect changes (added, removed)
        4. Auto-start new tickers
        5. Auto-stop delisted tickers + delete fibas
        
        Returns: SyncResult(added, removed, errors)
        """
    
    async def run_periodic_sync(self):
        """
        Periodic sync every N hours (config.TICKER_SYNC_INTERVAL_HOURS)
        """

@dataclass
class SyncResult:
    added: List[str]      # New tickers started
    removed: List[str]    # Delisted tickers stopped
    errors: List[str]     # Errors during sync
```

### 5. FibaUpdater
```python
class FibaUpdater:
    """
    Real-time fiba processing (streaming mode)
    Updates fibas on each closed candle
    """
    
    def __init__(self, config: Config):
        self.config = config
    
    def process_candle(
        self,
        dynamic: TickerDynamic,
        candle: Candle
    ) -> TickerDynamic:
        """
        Process closed candle:
        1. Add candle to recent_candles
        2. Process LONG fiba
        3. Process SHORT fiba
        4. Manage recent_candles (clear on ACTIVE/reset)
        5. Return updated dynamic
        
        Logic:
        - Update extremum prices
        - Check status transitions (FORMING → ACTIVE/BAD_*)
        - Check resets (forming_level broken, level 500 reached)
        - Create new FORMING on same candle after reset
        """
    
    def _process_direction(
        self,
        fiba: Fiba,
        candle: Candle,
        recent_candles: deque[Candle]
    ) -> Fiba:
        """
        Process single direction (LONG or SHORT):
        1. Check reset conditions
        2. Update prices and counters
        3. Check status transitions
        4. Return updated fiba
        """
```

**Fiba Logic Summary**:
- **FORMING → ACTIVE**: `bars_count >= 2` AND `percentage >= min_percentage_for_active`
- **FORMING reset**: `bars_count >= 2` AND price breaks `forming_level`
- **ACTIVE reset**: Price reaches level 500 (50% retracement)
- **BAD_BEGIN**: Second candle reverses and breaks `bad_begin_level` (400)
- **BAD_PUMP**: Single candle too large (> `min_pct * bad_pump_multiplier`)
- **BAD_REVERSAL**: First candle large but closes with reversal

### 6. FibaFinder
```python
class FibaFinder:
    """
    Historical fiba discovery (recovery mode)
    Processes batch of candles to find current fibas
    """
    
    def __init__(self, config: Config):
        self.updater = FibaUpdater(config)
    
    def find_fibas(
        self,
        symbol: str,
        candles: List[Candle]
    ) -> TickerDynamic:
        """
        Find fibas on historical data:
        1. Create empty TickerDynamic
        2. Process all candles sequentially via updater
        3. Return TickerDynamic with discovered fibas
        
        Uses same algorithm as FibaUpdater
        """
```

### 7. TickerRecoverer
```python
class TickerRecoverer:
    """
    Recovers ticker state after disconnect/reboot
    """
    
    async def recover_ticker(self, ticker_info: TickerInfo) -> TickerDynamic:
        """
        Recovery logic:
        
        1. Load active fibas from DB (long, short)
        
        2. If NO fibas found (first start):
           - Fetch INITIAL_CANDLES_COUNT (200) candles
           - Find fibas via FibaFinder
           - Mark as synced
        
        3. If fibas EXIST:
           - Calculate missing candles (from earliest start_time to now)
           - If missing <= MAX_RECOVERY_CANDLES (200):
             * Fetch missing candles
             * Process via FibaFinder
           - If missing > MAX_RECOVERY_CANDLES:
             * Close active fibas with TIMEOUT reason
             * Fetch last 200 candles
             * Find new fibas
        
        4. Return synced TickerDynamic
        """
    
    async def recover_all_tickers(
        self,
        ticker_infos: List[TickerInfo]
    ) -> Dict[str, TickerDynamic]:
        """
        Recover all tickers (on application start)
        """
```

### 8. HistoricalDataLoader
```python
class HistoricalDataLoader:
    """
    Loads historical candles from Binance REST API
    """
    
    async def fetch_klines(
        self,
        symbol: str,
        interval: str = "1h",
        from_time: int,
        to_time: int,
        limit: int = 1000
    ) -> List[Candle]:
        """
        Fetch candles from Binance:
        - Handles pagination (1000 candles per request)
        - Returns sorted by timestamp ascending
        """
```

### 9. BroadcastManager
```python
class BroadcastManager:
    """
    WebSocket server for clients
    Broadcasts fiba updates every 1 second
    """
    
    def __init__(self, config: Config):
        self.clients: Dict[str, Set[str]] = {}  # {client_id: {symbols}}
        self.ticker_cache: Dict[str, dict] = {}  # Latest states
    
    async def start_server(self):
        """Start WebSocket server (Socket.IO)"""
    
    async def stop_server(self):
        """Stop WebSocket server"""
    
    async def broadcast_update(self, symbol: str, data: dict):
        """
        Update cache and broadcast to subscribers:
        1. Update ticker_cache[symbol]
        2. Send to subscribed clients immediately
        """
    
    async def run_periodic_broadcast(self):
        """
        Periodic broadcast (every 1 second):
        Send cached states to all subscribers
        """
    
    async def handle_subscribe(self, client_id: str, symbols: List[str]):
        """Subscribe client to symbols"""
    
    async def handle_unsubscribe(self, client_id: str, symbols: List[str]):
        """Unsubscribe client from symbols"""
    
    async def handle_subscribe_all(self, client_id: str):
        """Subscribe to all symbols"""
    
    async def get_active_subscriptions(self) -> Dict[str, List[str]]:
        """Get active subscriptions"""
```

**Broadcast Format**:
```json
{
  "type": "fiba_update",
  "symbol": "BTCUSDT",
  "timestamp": 1699123200000,
  "long_fiba": {
    "fiba_id": "BTCUSDT_LONG_1699100000000",
    "status": "ACTIVE",
    "direction": "LONG",
    "start_price": 34500.0,
    "extremum_price": 36800.0,
    "percentage": 6.67,
    "bars_count": 12,
    "start_time": 1699100000000,
    "extremum_time": 1699120000000,
    "forming_level_price": 35650.0
  },
  "short_fiba": {
    "fiba_id": "BTCUSDT_SHORT_1699110000000",
    "status": "FORMING",
    "direction": "SHORT",
    "start_price": 36000.0,
    "extremum_price": 35200.0,
    "percentage": 2.22,
    "bars_count": 3,
    "start_time": 1699110000000,
    "extremum_time": 1699115000000,
    "forming_level_price": 35600.0
  }
}
```

**Note**: Both `long_fiba` and `short_fiba` ALWAYS present (never null).

### 10. HealthChecker
```python
class HealthChecker:
    """
    System health monitoring
    """
    
    async def check_database(self) -> HealthStatus:
        """Check DB connection and query performance"""
    
    async def check_binance_connection(self) -> HealthStatus:
        """Check Binance WebSocket and REST API"""
    
    async def check_tickers_health(self) -> Dict[str, HealthStatus]:
        """Check each ticker status and errors"""
    
    async def get_overall_health(self) -> SystemHealth:
        """Get overall system health"""
    
    async def run_periodic_checks(self, interval_sec: int = 60):
        """Periodic health checks"""
```

---

## Services

### 1. RestAPIService (FastAPI)
```python
class RestAPIService:
    """
    REST API for management and monitoring
    """
    
    # Info endpoints
    GET /tickers                      # List all tickers
    GET /ticker/{symbol}              # Get ticker info
    GET /ticker/{symbol}/fiba         # Get current fibas
    
    # Control endpoints
    POST /ticker/{symbol}/reset       # Force reset fiba (direction in body)
    POST /ticker/{symbol}/restart     # Restart ticker
    
    # Sync endpoints
    POST /sync/tickers                # Force ticker sync
    
    # Health endpoints
    GET /health                       # Overall health
    GET /health/tickers               # Tickers health
    GET /health/database              # Database health
    
    # Metrics endpoints
    GET /metrics                      # Prometheus metrics
```

### 2. MonitoringService
```python
class MonitoringService:
    """
    Metrics collection and export (Prometheus format)
    """
    
    async def collect_metrics(self):
        """
        Collect metrics:
        - Memory usage per ticker
        - CPU usage
        - Active connections
        - Processing latency
        - Error rates
        - Fiba statistics (FORMING/ACTIVE/BAD_* counts)
        """
    
    async def export_prometheus(self):
        """Export metrics in Prometheus format"""
    
    async def get_statistics(self) -> SystemStatistics:
        """Get system statistics"""
```

---

## Configuration

```python
# config/config.py

class Config:
    # Binance
    BINANCE_API_KEY: str = "your_api_key"
    BINANCE_API_SECRET: str = "your_secret"
    BINANCE_TESTNET: bool = False
    
    # Database (MariaDB)
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = "password"
    DB_NAME: str = "fiba_tracker"
    DB_POOL_SIZE: int = 20
    
    # Fiba Detection Parameters
    MIN_PERCENTAGE_FOR_ACTIVE: float = 10.0
    MIN_BARS_FOR_ACTIVE: int = 2
    FORMING_LEVEL: int = 500                 # 50%
    BAD_BEGIN_LEVEL: int = 400               # 40%
    BAD_BEGIN_MULTIPLIER: float = 2.0
    BAD_PUMP_MULTIPLIER: float = 2.5
    
    # Recovery & Initialization
    INITIAL_CANDLES_COUNT: int = 200         # First start
    MAX_RECOVERY_CANDLES: int = 200          # Max gap to recover
    
    # Synchronization
    TICKER_SYNC_INTERVAL_HOURS: int = 1
    
    # Broadcasting
    WEBSOCKET_HOST: str = "0.0.0.0"
    WEBSOCKET_PORT: int = 8765
    BROADCAST_INTERVAL_SEC: int = 1          # Broadcast every 1 second
    
    # REST API
    REST_API_HOST: str = "0.0.0.0"
    REST_API_PORT: int = 8000
    
    # Monitoring
    ENABLE_METRICS: bool = True
    METRICS_PORT: int = 9090
    
    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "fiba_tracker.log"
    LOG_MAX_BYTES: int = 10_000_000          # 10MB
    LOG_BACKUP_COUNT: int = 5

# config/config.example.py - for repository
# Add config.py to .gitignore
```

---

## Project Structure

```
fiba_tracker/
├── config/
│   ├── __init__.py
│   ├── config.py                 # Main config (gitignored)
│   └── config.example.py         # Example config for repo
│
├── models/
│   ├── __init__.py
│   ├── ticker_info.py            # TickerInfo dataclass
│   ├── ticker_dynamic.py         # TickerDynamic dataclass
│   ├── ticker.py                 # Ticker actor class
│   ├── fiba.py                   # Fiba dataclass
│   ├── candle.py                 # Candle dataclass
│   └── enums.py                  # All enums
│
├── database/
│   ├── __init__.py
│   ├── db_manager.py             # DBManager class
│   ├── models.py                 # SQLAlchemy ORM models
│   └── migrations/               # Alembic migrations (optional)
│       └── versions/
│
├── core/
│   ├── __init__.py
│   ├── ticker_manager.py         # TickerManager
│   ├── ticker_synchronizer.py    # TickerSynchronizer
│   ├── fiba_updater.py           # FibaUpdater (real-time)
│   ├── fiba_finder.py            # FibaFinder (historical)
│   ├── ticker_recoverer.py       # TickerRecoverer
│   ├── historical_data_loader.py # HistoricalDataLoader
│   ├── broadcast_manager.py      # BroadcastManager
│   └── health_checker.py         # HealthChecker
│
├── services/
│   ├── __init__.py
│   ├── rest_api_service.py       # REST API (FastAPI)
│   └── monitoring_service.py     # Monitoring & metrics
│
├── shared/
│   ├── __init__.py
│   └── application.py            # Application orchestrator
│
├── utils/
│   ├── __init__.py
│   ├── logger.py                 # Logging setup
│   ├── helpers.py                # Helper functions
│   └── validators.py             # Validation utilities
│
├── tests/
│   ├── unit/                     # Unit tests
│   ├── integration/              # Integration tests
│   └── e2e/                      # End-to-end tests
│
├── main.py                       # Application entry point
├── requirements.txt              # Python dependencies
├── .gitignore                    # Git ignore (config.py, etc.)
├── README.md                     # Project documentation
└── docker-compose.yml            # Docker setup (MariaDB)
```

---

## Implementation Plan

### Phase 1: Foundation (Week 1)
**Goal**: Setup project structure and basic data models

1. **Project Setup**
   - Create project structure
   - Setup virtual environment
   - Install dependencies (requirements.txt)
   - Configure .gitignore

2. **Configuration**
   - `config/config.py`
   - `config/config.example.py`
   - Environment loading

3. **Enums**
   - `models/enums.py`
   - TickerStatus, FibaStatus, ExitReason, Direction

4. **Data Models**
   - `models/candle.py` - Candle dataclass
   - `models/fiba.py` - Fiba dataclass with methods
   - `models/ticker_info.py` - TickerInfo dataclass
   - `models/ticker_dynamic.py` - TickerDynamic dataclass

5. **Database**
   - `database/models.py` - SQLAlchemy models
   - `database/db_manager.py` - DBManager skeleton
   - Database schema creation
   - Basic CRUD operations

6. **Utils**
   - `utils/logger.py` - Logging setup
   - `utils/helpers.py` - Helper functions (timestamp, ID generation, etc.)

**Deliverables**:
- ✅ Working project structure
- ✅ All data models defined
- ✅ Database connection working
- ✅ Basic logging setup

---

### Phase 2: Core Logic (Week 2)
**Goal**: Implement Fibonacci detection algorithms

7. **FibaUpdater**
   - `core/fiba_updater.py`
   - Port logic from original FibaDetector
   - Adapt for single-candle processing
   - Implement all reset conditions
   - Implement status transitions
   - Handle recent_candles management

8. **FibaFinder**
   - `core/fiba_finder.py`
   - Implement historical processing
   - Reuse FibaUpdater logic
   - Batch candle processing

9. **HistoricalDataLoader**
   - `core/historical_data_loader.py`
   - Binance REST API integration
   - Candle fetching with pagination
   - Error handling and retries

10. **TickerRecoverer**
    - `core/ticker_recoverer.py`
    - Recovery logic implementation
    - Handle first start vs reconnect
    - Handle TIMEOUT scenarios

**Testing**:
- Unit tests for FibaUpdater
- Unit tests for FibaFinder
- Integration test: recovery scenarios

**Deliverables**:
- ✅ Working Fibonacci detection
- ✅ Historical data loading
- ✅ Recovery mechanism
- ✅ Unit tests passing

---

### Phase 3: Ticker Management (Week 3)
**Goal**: Implement ticker lifecycle management

11. **Ticker Actor**
    - `models/ticker.py`
    - Implement lifecycle methods (start, stop)
    - Kline stream subscription
    - Candle processing loop
    - State management

12. **TickerManager**
    - `core/ticker_manager.py`
    - Ticker lifecycle orchestration
    - Start/stop/restart operations
    - Force reset implementation
    - Graceful shutdown

13. **TickerSynchronizer**
    - `core/ticker_synchronizer.py`
    - Fetch tickers from main.ticker
    - Compare and detect changes
    - Auto-start/stop tickers
    - Periodic synchronization

14. **DBManager Completion**
    - Complete all DB operations
    - Optimize queries
    - Add connection pooling
    - Transaction management

**Testing**:
- Unit tests for TickerManager
- Integration test: ticker lifecycle
- Integration test: synchronization

**Deliverables**:
- ✅ Working ticker management
- ✅ Synchronization working
- ✅ Database operations complete
- ✅ Integration tests passing

---

### Phase 4: Services & Broadcasting (Week 4)
**Goal**: Implement external services

15. **BroadcastManager**
    - `core/broadcast_manager.py`
    - WebSocket server (Socket.IO)
    - Client subscription management
    - Periodic broadcast loop
    - Message formatting

16. **RestAPIService**
    - `services/rest_api_service.py`
    - FastAPI setup
    - Info endpoints
    - Control endpoints
    - Health endpoints

17. **HealthChecker**
    - `core/health_checker.py`
    - Database health checks
    - Binance connection checks
    - Ticker health monitoring
    - Periodic checks

18. **MonitoringService**
    - `services/monitoring_service.py`
    - Metrics collection
    - Prometheus export
    - Statistics aggregation

**Testing**:
- API endpoint tests
- WebSocket connection tests
- Health check tests

**Deliverables**:
- ✅ WebSocket broadcasting working
- ✅ REST API endpoints working
- ✅ Health monitoring working
- ✅ Metrics collection working

---

### Phase 5: Integration & Deployment (Week 5)
**Goal**: Complete integration and prepare for production

19. **Application Orchestrator**
    - `shared/application.py`
    - Module initialization
    - Startup sequence
    - Graceful shutdown
    - Error handling

20. **Main Entry Point**
    - `main.py`
    - Command-line arguments
    - Signal handling (SIGTERM, SIGINT)
    - Startup checks

21. **Docker Setup**
    - `docker-compose.yml`
    - MariaDB container
    - Application container
    - Volume management

22. **Documentation**
    - `README.md` - Setup instructions
    - API documentation
    - Configuration guide
    - Deployment guide

23. **Testing & Debugging**
    - End-to-end tests
    - Load testing (600 tickers)
    - Memory profiling
    - Performance optimization

24. **Production Readiness**
    - Error handling review
    - Logging review
    - Security review
    - Backup/restore procedures

**Deliverables**:
- ✅ Fully integrated application
- ✅ Complete documentation
- ✅ Docker deployment ready
- ✅ Production-ready code

---

## Development Guidelines

### Code Style
- Follow PEP 8
- Use type hints everywhere
- Docstrings for all public methods
- Max line length: 120 characters

### Async/Await
- Use `async/await` consistently
- Avoid blocking operations in async code
- Use `asyncio.gather()` for parallel operations
- Handle `asyncio.CancelledError` properly

### Error Handling
- Log all errors with context
- Never suppress exceptions silently
- Use specific exception types
- Implement retry logic for network operations

### Testing
- Unit test coverage > 80%
- Integration tests for critical paths
- Mock external dependencies
- Test error scenarios

### Logging
- Use structured logging
- Include context (symbol, fiba_id, etc.)
- Log levels: DEBUG, INFO, WARNING, ERROR
- Sensitive data (API keys) never logged

### Database
- Use connection pooling
- Implement proper transaction management
- Handle connection errors gracefully
- Optimize queries (indexes, batch operations)

### Performance
- Monitor memory usage per ticker
- Profile hot paths
- Use batch operations where possible
- Cache frequently accessed data

### Security
- Never commit API keys or passwords
- Use environment variables or config files
- Validate all external inputs
- Sanitize SQL queries (use ORM)

---

## Key Design Decisions

### 1. Why No `ticker_dynamic` Table?
**Decision**: Store only `fibas` in DB, reconstruct `TickerDynamic` from fibas on recovery.

**Rationale**:
- Simplifies schema (single source of truth)
- Reduces write operations
- `TickerDynamic` is ephemeral state
- `recent_candles` can be reconstructed from historical data

### 2. Why Store BAD_* Statuses?
**Decision**: BAD_BEGIN, BAD_PUMP, BAD_REVERSAL are saved to DB like ACTIVE.

**Rationale**:
- They represent active fibas with special patterns
- Useful for recovery and continuity
- Broadcasted to clients (information value)
- Can transition to other states

### 3. Why recent_candles in Memory Only?
**Decision**: Store `recent_candles` in `TickerDynamic.recent_candles` deque, not in DB.

**Rationale**:
- Only needed until ACTIVE transition or reset
- Can be reconstructed from historical data if needed
- Reduces DB writes
- Cleared automatically on ACTIVE/reset

### 4. Why Both FibaUpdater and FibaFinder?
**Decision**: Separate classes for real-time vs historical processing.

**Rationale**:
- Clear separation of concerns
- Real-time: processes one candle at a time
- Historical: batch processes for recovery
- Shared algorithm via inheritance/composition

### 5. Why Periodic Broadcast?
**Decision**: Broadcast every 1 second, not on every update.

**Rationale**:
- Reduces WebSocket traffic
- Clients get consistent update rate
- Easier to implement rate limiting
- Better for client-side rendering

---

## Critical Reminders

1. **Both fibas ALWAYS exist**: Never send `long_fiba: null` or `short_fiba: null`
2. **FORMING not saved**: Only ACTIVE/BAD_* statuses persisted to DB
3. **Reset on same candle**: When ACTIVE resets at level 500, new FORMING created immediately
4. **TIMEOUT handling**: Close active fibas if disconnect > MAX_RECOVERY_CANDLES
5. **Auto-sync tickers**: New tickers auto-started, delisted auto-stopped
6. **External table**: `main.ticker` is read-only, managed externally (status_id = 2)
7. **No history needed**: Deleted fibas not stored (can reconstruct from historical data)
8. **Fibonacci levels**: Calculated FROM EXTREMUM TO START (level 0 = extremum, level 1000 = start)
9. **Fiba ID**: Uses timestamp of FIRST CANDLE in the series, not current time

---

## Success Criteria

- ✅ 600 tickers running simultaneously
- ✅ < 100ms processing latency per candle
- ✅ < 2GB RAM total usage
- ✅ Zero data loss on disconnect/reboot
- ✅ < 1 second recovery time for individual ticker
- ✅ < 5 minutes recovery time for full system (600 tickers)
- ✅ 99.9% uptime
- ✅ < 0.1% error rate

---

## Implementation Progress

### Phase 1: Foundation ✅ COMPLETED (2025-01-04)

#### Config
- ✅ `config/config.example.py` - Example configuration with all parameters

#### Models
- ✅ `models/enums.py` - All enum types (TickerStatus, FibaStatus, ExitReason, Direction)
- ✅ `models/candle.py` - OHLCV candle with Binance parsers
- ✅ `models/fiba.py` - Fibonacci structure with corrected level calculations
  - ✅ Fixed: Levels calculated FROM EXTREMUM TO START
  - ✅ Added: `set_start_from_candle()` method for proper ID generation
- ✅ `models/ticker_info.py` - Simplified static info (only precision fields)
  - ✅ Removed: binance_id, min_notional, tick_size, step_size
  - ✅ Changed: format_price/format_quantity → round_price/round_qty (return float)
- ✅ `models/ticker_dynamic.py` - Dynamic state (in-memory only)
  - ✅ Removed: `create_empty()` method (fibas created only from real candles)

#### Utils
- ✅ `utils/logger.py` - Advanced logging with session directories
  - ✅ Structure: logs/YYYY-MM-DD_HH-MM-SS/{system,tickers,problems}/
  - ✅ Per-ticker logging with auto-created folders
  - ✅ Removed: Convenience functions (direct logger usage)

#### Database
- ✅ `database/models.py` - SQLAlchemy ORM models
  - ✅ `FibaDBModel` - fibas table
  - ✅ `TickerInfoDBModel` - main.ticker external table (updated for real schema)
- ✅ `database/db_manager.py` - Async database manager
  - ✅ Fiba CRUD operations (save, load, close)
  - ✅ Ticker info loading (filters status_id = 2, maps name → symbol)
  - ✅ Connection pooling and error handling

### Phase 2: Core Logic (In Progress)
- ⏳ `core/fiba_updater.py` - Real-time fiba processing
- ⏳ `core/fiba_finder.py` - Historical fiba discovery
- ⏳ `core/historical_data_loader.py` - Binance REST API integration
- ⏳ `core/ticker_recoverer.py` - State recovery logic

### Phase 3: Management (Not Started)
- ⏳ `models/ticker.py` - Ticker actor class
- ⏳ `core/ticker_manager.py` - Ticker lifecycle management
- ⏳ `core/ticker_synchronizer.py` - Auto-sync with main.ticker

### Phase 4: Services (Not Started)
- ⏳ `core/broadcast_manager.py` - WebSocket broadcasting
- ⏳ `services/rest_api_service.py` - FastAPI REST API
- ⏳ `core/health_checker.py` - Health monitoring
- ⏳ `services/monitoring_service.py` - Prometheus metrics

### Phase 5: Integration (Not Started)
- ⏳ `shared/application.py` - Application orchestrator
- ⏳ `main.py` - Entry point
- ⏳ Testing & debugging
- ⏳ Documentation

### Key Corrections Made

1. **Fibonacci Level Calculations**:
   - Corrected formula to calculate FROM EXTREMUM TO START
   - Updated all documentation and examples
   - Added `set_start_from_candle()` method

2. **TickerInfo Simplification**:
   - Removed unnecessary fields (binance_id, min_notional, tick_size, step_size)
   - Changed methods to return float instead of string
   - Updated database mapping for real schema (id, name, status_id)

3. **Logger Structure**:
   - Removed convenience functions for cleaner API
   - Kept only essential methods

4. **TickerDynamic**:
   - Removed `create_empty()` - fibas created only from real candles
   - Proper initialization will be in FibaFinder/FibaUpdater

---

**Document Version**: 1.1  
**Last Updated**: 2025-01-04  
**Status**: Phase 1 COMPLETED ✅, Ready for Phase 2
