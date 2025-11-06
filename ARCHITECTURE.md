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
│  │ INITIALIZING Phase:                                  │   │
│  │ 1. Create TickerDynamic (empty fibas)                │   │
│  │ 2. Connect WebSocket (kline stream)                  │   │
│  │ 3. Initialize components                             │   │
│  │ 4. WebSocket messages: IGNORED                       │   │
│  │ 5. Broadcast: {"status": "initializing"}            │   │
│  │                                                       │   │
│  │ RECOVERING Phase:                                    │   │
│  │ 1. Load historical candles (200) via REST API       │   │
│  │ 2. Fill ticker_dynamic.recent_candles                │   │
│  │ 3. Process all candles via FibaUpdater              │   │
│  │ 4. Reconstruct fibas from history                    │   │
│  │ 5. WebSocket messages: IGNORED during this phase    │   │
│  │ 6. Broadcast: {"status": "recovering"}              │   │
│  │ 7. Mark as synced                                    │   │
│  │                                                       │   │
│  │ STREAMING Phase:                                     │   │
│  │ 1. Process WebSocket kline updates                   │   │
│  │ 2. add_or_update_candle() for updates               │   │
│  │ 3. process_candle() via FibaUpdater                 │   │
│  │ 4. Save ACTIVE/BAD_* fibas to DB                    │   │
│  │ 5. Broadcast ticker updates                          │   │
│  └──────────────────────────────────────────────────────┘   │
└─────┬────────────────────────────────────────────────────┬───┘
      │                                                    │
┌─────▼──────────────────┐                      ┌─────────▼─────┐
│  FibaUpdater           │                      │  Historical   │
│  (unified logic)       │                      │  DataLoader   │
│  - Process 1 candle    │                      │  - Fetch N    │
│  - Works for historical│                      │    candles    │
│  - Works for real-time │                      │  - REST API   │
│  - Update fibas        │                      └───────────────┘
│  - Manage transitions  │
└────────────────────────┘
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
    status: TickerStatus                   # INITIALIZING, RECOVERING, STREAMING
    long_fiba: Fiba                        # ALWAYS exists (never None)
    short_fiba: Fiba                       # ALWAYS exists (never None)
    recent_candles: deque[Candle]          # Stored, not cleared (maxlen=300)
    is_synced: bool                        # Recovery completed?
    last_sync_time: int                    # Last sync timestamp
    processing_errors_count: int           # Error counter
    updated_at: int                        # Last update timestamp
    
    def add_or_update_candle(self, candle: Candle)
    def get_last_candle_timestamp(self) -> int
```

**Important**: 
- `TickerDynamic` is NOT persisted to DB. Only `Fiba` objects are stored.
- `recent_candles` uses `deque(maxlen=300)` - automatically manages size
- `add_or_update_candle()` checks timestamp to update or append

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
    Unified fiba processing (works for both historical and real-time)
    Processes one candle at a time
    """
    
    def __init__(self, logger: logging.Logger, config: Config):
        self.logger = logger  # Ticker-specific logger
        self.config = config
    
    def process_candle(
        self,
        ticker_dynamic: TickerDynamic,
        candle: Candle
    ) -> TickerDynamic:
        """
        Process one candle (historical or real-time):
        1. add_or_update_candle() - handles updates vs new candles
        2. Process LONG fiba
        3. Process SHORT fiba
        4. Return updated ticker_dynamic
        
        Logic:
        - Checks last_candle_timestamp to detect new vs update
        - Updates extremum prices
        - Status transitions (FORMING → ACTIVE/BAD_*)
        - Resets (forming_level broken, level 500 reached)
        - Creates new FORMING immediately after reset
        
        Works for:
        - Historical candles during RECOVERING phase
        - Real-time updates during STREAMING phase
        """
    
    def _process_direction(
        self,
        fiba: Fiba,
        candle: Candle,
        recent_candles: deque[Candle],
        direction: Direction,
        symbol: str
    ) -> Optional[Fiba]:
        """
        Process single direction (LONG or SHORT):
        1. Check reset conditions (BEFORE processing)
        2. Update prices and counters
        3. Check status transitions (AFTER processing)
        4. Return updated fiba or None if skipped (bad_pump)
        """
```

**Fiba Logic Summary**:
- **FORMING → ACTIVE**: `bars_count >= 2` AND `percentage >= min_percentage_for_active`
- **FORMING → BAD_BEGIN**: Second candle reverses and breaks `bad_begin_level` (400)
- **FORMING reset**: `bars_count >= 2` AND price breaks `forming_level` (500)
- **ACTIVE reset**: Price reaches level 500 (50% retracement)
- **ACTIVE timeout**: `bars_count >= max_bars_in_fiba` (300)
- **ACTIVE consolidation**: `bars_since_extremum >= max_bars_since_extremum` (200)
- **BAD_PUMP**: Single candle too large (skipped, returns None)
- **BAD_REVERSAL**: First candle large but closes with reversal (skipped, returns None)

### 6. HistoricalDataLoader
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
### 7. TickerRecoverer
```python
class TickerRecoverer:
    """
    Recovers ticker state from database and historical candles
    
    SMART RECOVERY STRATEGY:
    1. Load active fibas from DB (long, short)
    2. Determine which candles to fetch:
       - No fibas in DB → fetch INITIAL_CANDLES_COUNT (200)
       - Fibas exist → fetch from earliest start_time (limited by MAX_RECOVERY_CANDLES)
    3. Create TickerDynamic with loaded/new fibas
    4. Process all candles via FibaUpdater
    5. Mark as synced
    
    FibaUpdater automatically:
    - Continues ACTIVE fibas if valid
    - Resets fibas if level_500 reached / timeout / consolidation
    - Closes old fibas to DB
    - Creates new FORMING fibas
    """
    
    def __init__(
        self,
        db_manager: DBManager,
        historical_loader: HistoricalDataLoader,
        logger: logging.Logger,
        initial_candles_count: int = 200,
        max_recovery_candles: int = 200
    ):
        self.db_manager = db_manager
        self.historical_loader = historical_loader
        self.logger = logger
        self.initial_candles_count = initial_candles_count
        self.max_recovery_candles = max_recovery_candles
    
    async def recover_ticker(
        self,
        ticker_info: TickerInfo,
        fiba_updater: FibaUpdater
    ) -> TickerDynamic:
        """
        Recover ticker state from DB + historical data
        
        Steps:
        1. Load active fibas from DB (if exist)
        2. Determine candle range:
           - No fibas → INITIAL_CANDLES_COUNT
           - Fibas exist → from earliest start_time (max MAX_RECOVERY_CANDLES)
        3. Create TickerDynamic (with loaded/new fibas)
        4. Fill recent_candles with historical data
        5. Process all candles via FibaUpdater
        6. Mark as synced
        
        Returns:
            Recovered TickerDynamic with correct fiba state
        """
```

### 8. HistoricalDataLoader
```python
class HistoricalDataLoader:
    """
    Loads historical candles from Binance Futures REST API
    
    Simple implementation without queueing.
    Concurrency controlled by Application (sequential startup).
    """
    
    def __init__(
        self,
        binance_client,  # Shared Binance HTTP client
        logger: logging.Logger,
        timeout: int = 10
    ):
        self.binance_client = binance_client
        self.logger = logger
        self.timeout = timeout
    
    async def fetch_candles(
        self,
        symbol: str,
        interval: str = "1h",
        limit: int = 200
    ) -> List[Candle]:
        """
        Fetch recent historical candles
        
        Returns:
            List of Candle objects, ordered by timestamp (oldest first)
        
        API: GET /fapi/v1/klines
        """
    
    async def fetch_candles_since(
        self,
        symbol: str,
        start_time: int,
        interval: str = "1h",
        max_candles: int = 200
    ) -> List[Candle]:
        """
        Fetch candles from specific start time to now
        
        Used for recovery when active fibas exist in DB.
        
        API: GET /fapi/v1/klines?startTime=...
        """
```

### 9. BinanceStreamFactory
```python
class BinanceStreamFactory:
    """
    Factory for creating Binance WebSocket streams
    
    Encapsulates stream creation logic:
    - Creates kline streams via BinanceSocketManager
    - Provides clean interface for TickerTask
    - Enables easy mocking for tests
    """
    
    def __init__(
        self,
        binance_client,  # python-binance Client
        logger: logging.Logger
    ):
        self.binance_client = binance_client
        self.logger = logger
    
    def create_kline_stream(self, symbol: str, interval: str = '1h'):
        """
        Create kline WebSocket stream
        
        Args:
            symbol: Trading pair (BTCUSDT)
            interval: Timeframe (1h)
        
        Returns:
            AsyncContextManager for WebSocket stream
        
        Usage:
            stream = factory.create_kline_stream("BTCUSDT", "1h")
            
            async with stream as s:
                while True:
                    msg = await s.recv()
                    # Process kline message
        
        Message format:
            {
              'e': 'kline',
              's': 'BTCUSDT',
              'k': {
                't': 1699123200000,  # Open time
                'o': '34500.00',     # Open
                'h': '34800.00',     # High
                'l': '34400.00',     # Low
                'c': '34750.00',     # Close
                'v': '1234.56',      # Volume
                'x': True            # Is closed?
              }
            }
        """
```

### 10. BroadcastManager
```python
class BroadcastManager:
    """
    WebSocket server for clients
    Broadcasts fiba updates and status messages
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
        
        Only sent when status = STREAMING
        """
    
    async def broadcast_status(self, symbol: str, status: TickerStatus, message: str):
        """
        Broadcast ticker status (INITIALIZING, RECOVERING, ERROR)
        
        Sent when:
        - Status != STREAMING
        - Ticker starting up
        - Ticker recovering
        - Error occurred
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

**Broadcast Formats**:

1. **Ticker Update (STREAMING)**:
```json
{
  "type": "ticker_update",
  "symbol": "BTCUSDT",
  "status": "streaming",
  "timestamp": 1699123200000,
  "long_fiba": {
    "fiba_id": "BTCUSDT_LONG_1699100000000",
    "status": "active",
    "bad_pattern": "none",
    "direction": "long",
    "start_price": 34500.0,
    "extremum_price": 36800.0,
    "percentage": 6.67,
    "current_lvl": 350,
    "lowest_lvl": 450,
    "bars_count": 12,
    "bars_since_extremum": 3,
    "start_time": 1699100000000,
    "extremum_time": 1699120000000,
    "forming_level_price": 35650.0
  },
  "short_fiba": {
    "fiba_id": "BTCUSDT_SHORT_1699110000000",
    "status": "forming",
    "bad_pattern": "bad_begin",
    "direction": "short",
    "start_price": 36000.0,
    "extremum_price": 35200.0,
    "percentage": 2.22,
    "current_lvl": 200,
    "lowest_lvl": 280,
    "bars_count": 3,
    "bars_since_extremum": 1,
    "start_time": 1699110000000,
    "extremum_time": 1699115000000,
    "forming_level_price": 35600.0
  }
}
```

2. **Ticker Status (INITIALIZING/RECOVERING/ERROR)**:
```json
{
  "type": "ticker_status",
  "symbol": "BTCUSDT",
  "status": "recovering",
  "message": "Loading historical data...",
  "timestamp": 1699123200000
}
```

**Status messages**:
- `initializing`: "Starting up..."
- `recovering`: "Loading historical data..."
- `streaming`: (sends ticker_update instead)
- `error`: "Connection error" / "Processing error"

**Fiba fields**:
- `current_lvl`: Current Fibonacci level (0-1000) based on close price
- `lowest_lvl`: Deepest retracement level reached (max of all current_lvl values)
- `bad_pattern`: Bad pattern marking ("none", "bad_begin", "bad_pump", "bad_reversal")
- `bars_since_extremum`: Bars since last extremum update (for consolidation detection)

**Note**: Both `long_fiba` and `short_fiba` ALWAYS present in ticker_update (never null).

### 10. TelegramNotifier
```python
class TelegramNotifier:
    """
    Sends error notifications to Telegram
    
    Used for critical errors that require human attention:
    - Ticker stopped due to FibaUpdater error
    - Database connection failures
    - WebSocket connection failures (after max retries)
    - System-level errors
    """
    
    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        logger: logging.Logger
    ):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.logger = logger
    
    async def send_error(
        self,
        message: str,
        error: Optional[Exception] = None
    ):
        """
        Send error notification to Telegram
        
        Args:
            message: Error description
            error: Optional exception object
        
        Format:
            🔴 ERROR: Ticker BTCUSDT stopped
            Reason: FibaUpdater failed
            Error: division by zero
            Time: 2025-01-05 12:34:56
        """
    
    async def send_warning(self, message: str):
        """
        Send warning notification
        
        Used for recoverable issues:
        - Temporary connection issues
        - Retry attempts
        """
    
    async def send_info(self, message: str):
        """
        Send informational message
        
        Used for:
        - System startup/shutdown
        - Ticker synchronization results
        """
```

### 11. HealthChecker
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
4. **WebSocket during RECOVERING**: Ignore all WebSocket messages until STREAMING status
5. **Auto-sync tickers**: New tickers auto-started, delisted auto-stopped
6. **External table**: `main.ticker` is read-only, managed externally (status_id = 2)
7. **Unified FibaUpdater**: Works for both historical and real-time (no FibaFinder)
8. **Fibonacci levels**: Calculated FROM EXTREMUM TO START (level 0 = extremum, level 1000 = start)
9. **Fiba ID**: Uses timestamp of FIRST CANDLE in the series, not current time
10. **Candle updates**: Use `add_or_update_candle()` - checks timestamp to update vs append
11. **Broadcast only when STREAMING**: Status messages for INITIALIZING/RECOVERING
12. **BadPattern priority**: First detected pattern is kept (NONE → PATTERN, never overwritten)
13. **Smart recovery**: Load from DB if fibas exist, fetch from earliest start_time (max 200 candles)
14. **Sequential startup**: 1 ticker every 1.2 seconds (WebSocket connection limit: 300/5min)
15. **FibaUpdater saves to DB**: Automatic saves for ACTIVE/BAD_* on significant changes
16. **current_lvl tracking**: Updated every candle, lowest_lvl tracks deepest retracement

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

### Phase 2: Core Logic (Completed ✅)
- ✅ `core/fiba_updater.py` - Real-time fiba processing (async, with DB saves, BadPattern support)
- ✅ `core/historical_data_loader.py` - Binance Futures REST API integration
- ✅ `core/ticker_recoverer.py` - Smart recovery (loads from DB, fetches historical data)

### Phase 3: Management (75% Complete)
- ✅ `core/ticker_task.py` - Ticker actor (lifecycle, WebSocket, reconnect)
- ✅ `core/ticker_manager.py` - Manages all ticker actors (sequential startup, global ops)
- ⏳ `core/ticker_synchronizer.py` - Auto-sync with main.ticker

### Phase 4: Services (20% Complete)
- ✅ `services/binance_stream_factory.py` - Factory for creating Binance WebSocket streams
- ⏳ `core/broadcast_manager.py` - WebSocket broadcasting
- ⏳ `services/rest_api_service.py` - FastAPI REST API
- ⏳ `services/telegram_notifier.py` - Error notifications to Telegram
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

3. **Recovery Flow Simplified** (2025-01-04):
   - Removed FibaFinder - unified logic in FibaUpdater
   - FibaUpdater works for both historical and real-time processing
   - Always fetch 200 candles on recovery (no DB loading)
   - Three-phase flow: INITIALIZING → RECOVERING → STREAMING
   - WebSocket messages ignored during INITIALIZING and RECOVERING

4. **Ticker Status and Broadcast**:
   - Added TickerStatus to TickerDynamic
   - Broadcast ticker_update only when STREAMING
   - Broadcast ticker_status for INITIALIZING/RECOVERING/ERROR
   - Simple status messages (no progress tracking)

5. **Candle Updates**:
   - `add_or_update_candle()` checks timestamp
   - Handles WebSocket candle updates correctly
   - `get_last_candle_timestamp()` for bars_count logic

6. **FibaUpdater Async + DB Saves** (2025-01-05):
   - Made FibaUpdater async with DBManager
   - Smart save logic with `needs_save` flag
   - Saves only ACTIVE/BAD_* fibas (never FORMING)
   - Automatic DB close on resets (level_500, timeout, consolidation)
   - Added current_lvl and lowest_lvl tracking

7. **BadPattern Support** (2025-01-05):
   - Added `BadPattern` enum (NONE, BAD_BEGIN, BAD_PUMP, BAD_REVERSAL)
   - Added `bad_pattern` field to Fiba (temporary marking during FORMING)
   - First detected pattern has priority (never overwritten)
   - Applied to status on FORMING → ACTIVE transition
   - Stored in DB and broadcasted to clients

8. **Smart Recovery Strategy** (2025-01-05):
   - TickerRecoverer loads active fibas from DB
   - If no fibas → fetch INITIAL_CANDLES_COUNT (200)
   - If fibas exist → fetch from earliest start_time (limited by MAX_RECOVERY_CANDLES)
   - FibaUpdater processes all candles and handles transitions automatically
   - Continues ACTIVE fibas if valid, resets if needed

9. **HistoricalDataLoader** (2025-01-05):
   - Simple implementation without queueing
   - Two methods: `fetch_candles()` and `fetch_candles_since()`
   - Uses shared `binance_client` from Application
   - Concurrency controlled by sequential startup (1.2 sec interval)

### Implementation Notes

**Order of Operations in FibaUpdater._process_direction:**
1. UPDATE extremum (without bars++)
2. UPDATE current_lvl and lowest_lvl
3. CHECK forming_reset (bars >= 2)
4. CHECK timeout/consolidation (ACTIVE only)
5. INCREMENT bars (if new candle)
6. CHECK bad_patterns (if bad_pattern == NONE)
7. CHECK forming_to_active
8. CHECK level_500 (ACTIVE reset)
9. DETERMINE needs_save
10. SAVE TO DB if needs_save and should_save_to_db()

**When FibaUpdater Saves to DB:**
- ✅ FORMING → ACTIVE/BAD_* (first save)
- ✅ Extremum updated (for ACTIVE fibas)
- ✅ Status changed (any transition except to FORMING)
- ✅ New candle for ACTIVE fibas (every 1 hour)
- ✅ Reset with close_fiba() (level_500, timeout, consolidation)

**Recovery Startup Flow:**
```
Application Start:
  ↓
Load ticker_infos from main.ticker (status_id=2)
  ↓
For each ticker (sequential, 1.2 sec interval):
  1. Load active fibas from DB
  2. Fetch historical candles:
     - No fibas → 200 recent candles
     - Fibas exist → from earliest start_time (max 200)
  3. Create TickerDynamic with loaded/new fibas
  4. Process all candles via FibaUpdater
  5. Start WebSocket stream
  ↓
All tickers running in STREAMING mode
```

3. **Logger Structure**:
   - Removed convenience functions for cleaner API
   - Kept only essential methods

4. **TickerDynamic**:
   - Removed `create_empty()` - fibas created only from real candles
   - Proper initialization will be in FibaFinder/FibaUpdater

---

## Recent Changes (Session 2025-01-05)

### Completed Components
1. **TickerRecoverer** - Smart recovery with open/closed fiba handling
   - `load_latest_fibas()` - Gets last fiba (open or closed)
   - Auto-close old open fibas (> 900 bars) with TIMEOUT
   - Smart candle fetching based on fiba state

2. **TickerTask** - Actor for single ticker
   - Lifecycle management (start → recover → stream → stop)
   - WebSocket reconnect with linear backoff [1,2,3,5,10,15,30,60]s
   - 5-minute disconnect threshold → full recovery
   - Fatal error handling with Telegram notifications

3. **TickerManager** - Orchestrates all tickers
   - Sequential startup (1.2 sec interval) - respects Binance limits
   - Parallel shutdown for fast cleanup
   - Shared vs ticker-specific component management
   - Global operations (get states, reset fibas)

### Bug Fixes
1. **DBManager** - Added `sql_echo` parameter for SQL debugging
2. **TickerRecoverer** - Fixed dynamic attribute issue (returned tuple instead)
3. **TickerTask** - Removed non-existent `create_initial()` method
4. **TickerTask** - Fixed `None` disconnect_time safety check
5. **TickerManager** - Fixed logger import (`get_ticker_logger` not `get_logger`)

### Configuration Updates
- Added `DB_SQL_ECHO` for SQL debugging control
- Added `MAX_OPEN_FIBA_AGE_CANDLES = 900` for old fiba timeout

---

**Document Version**: 2.0  
**Last Updated**: 2025-01-05  
**Status**: Phase 1-2 COMPLETED ✅, Phase 3 75% Complete, Ready for Phase 4