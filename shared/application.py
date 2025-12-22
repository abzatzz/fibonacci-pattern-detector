"""
Fiba Tracker - Application

Main application orchestrator.
Initializes all components and manages application lifecycle.
"""

import asyncio
import logging
import signal
from typing import Optional

from database.db_manager import DBManager
from core.historical_data_loader import HistoricalDataLoader
from services.binance_stream_factory import BinanceStreamFactory
from services.telegram_notifier import TelegramNotifier
from core.broadcast_manager import BroadcastManager
from core.health_checker import HealthChecker
from services.rest_api_service import RestAPIService
from core.ticker_manager import TickerManager
from core.ticker_synchronizer import TickerSynchronizer
from utils.logger import initialize_logging, get_system_logger


class Application:
    """
    Main application orchestrator

    Responsibilities:
    - Initialize all components with dependency injection
    - Start components in correct order
    - Handle shutdown signals (SIGTERM, SIGINT)
    - Graceful shutdown in reverse order

    Usage:
        import config

        app = Application(config)
        await app.start()
        # Application running...
        await app.stop()
    """

    def __init__(self, config):
        """
        Initialize application

        Args:
            config: Configuration module with all settings
        """
        self.config = config
        self.logger: Optional[logging.Logger] = None
        self.running = False

        # Components (will be initialized in _initialize_components)
        self.db_manager: Optional[DBManager] = None
        self.historical_loader: Optional[HistoricalDataLoader] = None
        self.stream_factory: Optional[BinanceStreamFactory] = None
        self.telegram_notifier: Optional[TelegramNotifier] = None
        self.broadcast_manager: Optional[BroadcastManager] = None
        self.health_checker: Optional[HealthChecker] = None
        self.rest_api_service: Optional[RestAPIService] = None
        self.ticker_manager: Optional[TickerManager] = None
        self.ticker_synchronizer: Optional[TickerSynchronizer] = None

    # =========================================================================
    # LIFECYCLE
    # =========================================================================

    async def start(self):
        """
        Start application

        Flow:
        1. Initialize logging
        2. Initialize all components
        3. Start database
        4. Start services (Telegram, Broadcast, REST API, Health)
        5. Load and start tickers
        6. Start periodic sync
        7. Setup signal handlers
        """
        # 1. Initialize logging
        log_dir = initialize_logging(
            log_level=self.config.LOG_LEVEL,
            max_bytes=self.config.LOG_MAX_BYTES,
            backup_count=self.config.LOG_BACKUP_COUNT
        )
        self.logger = get_system_logger()

        self.logger.info("=" * 80)
        self.logger.info("Fiba Tracker - Starting")
        self.logger.info("=" * 80)
        self.logger.info(f"Log directory: {log_dir}")
        self.logger.info(f"Log level: {self.config.LOG_LEVEL}")

        try:
            # 2. Initialize all components
            self.logger.info("Initializing components...")
            await self._initialize_components()

            # 3. Initialize database
            self.logger.info("Initializing database...")
            await self.db_manager.init_db()

            # 4. Start services
            self.logger.info("Starting services...")
            await self._start_services()

            # 5. Load and start tickers
            self.logger.info("Loading tickers from database...")
            ticker_infos = await self.ticker_synchronizer.initial_sync()

            self.logger.info(f"Starting {len(ticker_infos)} tickers...")
            await self.ticker_manager.start_all_tickers(ticker_infos)

            # 6. Start periodic sync
            self.logger.info("Starting periodic ticker synchronization...")
            await self.ticker_synchronizer.start()

            # 7. Setup signal handlers
            self._setup_signal_handlers()

            self.running = True

            # Send startup notification
            if self.telegram_notifier and self.telegram_notifier.enabled:
                await self.telegram_notifier.send_success(
                    message="Fiba Tracker started successfully",
                    details=f"{len(ticker_infos)} tickers running"
                )

            self.logger.info("=" * 80)
            self.logger.info("Fiba Tracker - RUNNING")
            self.logger.info("=" * 80)
            self.logger.info(f"WebSocket Server: ws://{self.config.WEBSOCKET_HOST}:{self.config.WEBSOCKET_PORT}")
            self.logger.info(f"REST API: http://{self.config.REST_API_HOST}:{self.config.REST_API_PORT}{self.config.REST_API_PREFIX}")
            self.logger.info(f"Tickers: {len(ticker_infos)} running")
            self.logger.info("=" * 80)

        except Exception as e:
            self.logger.error(f"Failed to start application: {e}", exc_info=True)

            # Send error notification
            if self.telegram_notifier and self.telegram_notifier.enabled:
                await self.telegram_notifier.send_error(
                    message="Failed to start Fiba Tracker",
                    error=e
                )

            # Cleanup on failure
            await self.stop()
            raise

    async def stop(self):
        """
        Stop application gracefully

        Flow (reverse order of startup):
        1. Stop periodic sync
        2. Stop all tickers
        3. Stop services (REST API, Health, Broadcast, Telegram)
        4. Close database connections
        """
        if not self.running and not any([
            self.ticker_synchronizer,
            self.ticker_manager,
            self.rest_api_service,
            self.health_checker,
            self.broadcast_manager,
            self.db_manager
        ]):
            return

        self.logger.info("=" * 80)
        self.logger.info("Fiba Tracker - Shutting down")
        self.logger.info("=" * 80)

        self.running = False

        try:
            # 1. Stop periodic sync
            if self.ticker_synchronizer:
                self.logger.info("Stopping ticker synchronizer...")
                await self.ticker_synchronizer.stop()

            # 2. Stop all tickers
            if self.ticker_manager:
                self.logger.info("Stopping all tickers...")
                await self.ticker_manager.stop_all_tickers()

            # 3. Stop services
            if self.rest_api_service:
                self.logger.info("Stopping REST API...")
                await self.rest_api_service.stop()

            if self.health_checker:
                self.logger.info("Stopping health checker...")
                await self.health_checker.stop()

            if self.broadcast_manager:
                self.logger.info("Stopping WebSocket server...")
                await self.broadcast_manager.stop()

            # 4. Close database
            if self.db_manager:
                self.logger.info("Closing database connections...")
                await self.db_manager.close()

            # 5. Close Binance client
            if hasattr(self, 'binance_client') and self.binance_client:
                self.logger.info("Closing Binance client...")
                await self.binance_client.close_connection()

            # Send shutdown notification
            if self.telegram_notifier and self.telegram_notifier.enabled:
                await self.telegram_notifier.send_info(
                    message="Fiba Tracker stopped"
                )

            self.logger.info("=" * 80)
            self.logger.info("Fiba Tracker - STOPPED")
            self.logger.info("=" * 80)

        except Exception as e:
            self.logger.error(f"Error during shutdown: {e}", exc_info=True)

    # =========================================================================
    # COMPONENT INITIALIZATION
    # =========================================================================

    async def _initialize_components(self):
        """
        Initialize all components with dependency injection

        Order:
        1. Database Manager (foundation)
        2. Binance Client (for API calls)
        3. Historical Data Loader (shared)
        4. Stream Factory (shared)
        5. Telegram Notifier (shared)
        6. Ticker Manager (core) ← MOVED UP!
        7. Broadcast Manager (service) ← WITH SNAPSHOT CALLBACK!
        8. Ticker Synchronizer (coordination)
        9. Health Checker (monitoring)
        10. REST API Service (interface)
        """
        # 1. Database Manager
        self.db_manager = DBManager(
            host=self.config.DB_HOST,
            port=self.config.DB_PORT,
            user=self.config.DB_USER,
            password=self.config.DB_PASSWORD,
            database=self.config.DB_NAME,
            pool_size=self.config.DB_POOL_SIZE,
            pool_recycle=self.config.DB_POOL_RECYCLE,
            sql_echo=self.config.DB_SQL_ECHO
        )
        self.logger.info("✓ DBManager initialized")

        # 2. Binance Client (for API calls)
        from binance import AsyncClient
        self.binance_client = await AsyncClient.create(
            api_key=None,  # Public API only (no auth needed for candle data)
            api_secret=None
        )
        self.logger.info("✓ Binance AsyncClient initialized")

        # 3. Historical Data Loader
        self.historical_loader = HistoricalDataLoader(
            binance_client=self.binance_client,
            logger=self.logger
        )
        self.logger.info("✓ HistoricalDataLoader initialized")

        # 4. Stream Factory
        self.stream_factory = BinanceStreamFactory(
            binance_client=self.binance_client,
            logger=self.logger
        )
        self.logger.info("✓ BinanceStreamFactory initialized")

        # 5. Telegram Notifier
        self.telegram_notifier = TelegramNotifier(
            bot_token=self.config.TELEGRAM_BOT_TOKEN,
            chat_id=self.config.TELEGRAM_CHAT_ID,
            enabled=self.config.TELEGRAM_ENABLED,
            logger=self.logger,
            rate_limit_seconds=self.config.TELEGRAM_RATE_LIMIT_SECONDS,
            max_retries=self.config.TELEGRAM_MAX_RETRIES
        )
        self.logger.info("✓ TelegramNotifier initialized")

        # ========================================================================
        # 6. Ticker Manager (MOVED BEFORE BroadcastManager!)
        # ========================================================================
        self.ticker_manager = TickerManager(
            db_manager=self.db_manager,
            historical_loader=self.historical_loader,
            stream_factory=self.stream_factory,
            broadcast_callback=None,  # ← Will be set after BroadcastManager creation
            telegram_notifier=self.telegram_notifier,
            logger=self.logger,
            startup_interval=self.config.TICKER_STARTUP_INTERVAL,
            detailed_candle_logging=self.config.DETAILED_CANDLE_LOGGING,
            initial_candles_count=self.config.INITIAL_CANDLES_COUNT,
            max_recovery_candles=self.config.MAX_RECOVERY_CANDLES,
            max_open_fiba_age_candles=self.config.MAX_OPEN_FIBA_AGE_CANDLES,
            min_percentage_for_active=self.config.MIN_PERCENTAGE_FOR_ACTIVE,
            min_bars_for_active=self.config.MIN_BARS_FOR_ACTIVE,
            forming_level=self.config.FORMING_LEVEL,
            bad_begin_level=self.config.BAD_BEGIN_LEVEL,
            bad_begin_multiplier=self.config.BAD_BEGIN_MULTIPLIER,
            bad_pump_multiplier=self.config.BAD_PUMP_MULTIPLIER,
            max_bars_in_fiba=self.config.MAX_BARS_IN_FIBA,
            max_bars_since_extremum=self.config.MAX_BARS_SINCE_EXTREMUM
        )
        self.logger.info("✓ TickerManager initialized")

        # ========================================================================
        # 7. Broadcast Manager (WITH SNAPSHOT CALLBACK!)
        # ========================================================================
        self.broadcast_manager = BroadcastManager(
            host=self.config.WEBSOCKET_HOST,
            port=self.config.WEBSOCKET_PORT,
            logger=self.logger,
            snapshot_callback=self.ticker_manager.get_snapshot_for_broadcast,
            rate_limiting_enabled=self.config.RATE_LIMITING_ENABLED,
            max_connections_per_minute=self.config.WEBSOCKET_MAX_REQUESTS,
            whitelist_file=self.config.WHITELIST_FILE
        )
        self.logger.info("✓ BroadcastManager initialized")

        # Set broadcast_callback in TickerManager now that BroadcastManager exists
        self.ticker_manager.broadcast_callback = self.broadcast_manager.broadcast

        # ========================================================================
        # 8. Ticker Synchronizer
        # ========================================================================
        self.ticker_synchronizer = TickerSynchronizer(
            db_manager=self.db_manager,
            ticker_manager=self.ticker_manager,
            logger=self.logger,
            sync_interval=self.config.TICKER_SYNC_INTERVAL
        )
        self.logger.info("✓ TickerSynchronizer initialized")
        self.ticker_synchronizer.config = self.config

        # 9. Health Checker
        self.health_checker = HealthChecker(
            ticker_manager=self.ticker_manager,
            db_manager=self.db_manager,
            broadcast_manager=self.broadcast_manager,
            logger=self.logger,
            check_interval=self.config.HEALTH_CHECK_INTERVAL,
            error_threshold=self.config.HEALTH_ERROR_THRESHOLD
        )
        self.logger.info("✓ HealthChecker initialized")

        # 10. REST API Service
        self.rest_api_service = RestAPIService(
            ticker_manager=self.ticker_manager,
            health_checker=self.health_checker,
            logger=self.logger,
            host=self.config.REST_API_HOST,
            port=self.config.REST_API_PORT,
            api_prefix=self.config.REST_API_PREFIX,
            cors_origins=self.config.REST_API_CORS_ORIGINS,
            rate_limiting_enabled=self.config.RATE_LIMITING_ENABLED,
            max_requests_per_minute=self.config.REST_API_MAX_REQUESTS,
            whitelist_file=self.config.WHITELIST_FILE,
            admin_api_key=self.config.ADMIN_API_KEY
        )

        # Link broadcast_manager for admin endpoints
        self.rest_api_service.broadcast_manager = self.broadcast_manager

        self.logger.info("✓ RestAPIService initialized")

        self.logger.info("All components initialized successfully")

    async def _start_services(self):
        """
        Start all services

        Order:
        1. Broadcast Manager (WebSocket server)
        2. REST API Service (HTTP server)
        3. Health Checker (monitoring)
        """
        # 1. Start WebSocket server
        await self.broadcast_manager.start()
        self.logger.info("✓ WebSocket server started")

        # 2. Start REST API
        await self.rest_api_service.start()
        self.logger.info("✓ REST API started")

        # 3. Start health checker
        await self.health_checker.start()
        self.logger.info("✓ Health checker started")

    # =========================================================================
    # SIGNAL HANDLING
    # =========================================================================

    def _setup_signal_handlers(self):
        """
        Setup signal handlers for graceful shutdown

        Cross-platform version (Windows + Unix)
        """
        import sys

        def signal_handler(sig, frame):
            """Handle shutdown signal"""
            try:
                sig_name = signal.Signals(sig).name
            except (AttributeError, ValueError):
                sig_name = str(sig)

            self.logger.info(f"Received signal {sig_name}, initiating shutdown...")

            try:
                asyncio.create_task(self.stop())
            except RuntimeError:
                self.logger.warning("Event loop not available, forcing exit")
                sys.exit(0)

        # Register SIGINT (Ctrl+C)
        signal.signal(signal.SIGINT, signal_handler)

        # Register SIGTERM if available (Unix)
        if hasattr(signal, 'SIGTERM'):
            signal.signal(signal.SIGTERM, signal_handler)
            self.logger.info("Signal handlers registered (SIGINT, SIGTERM)")
        else:
            self.logger.info("Signal handlers registered (SIGINT)")


    # =========================================================================
    # UTILITY
    # =========================================================================

    def __repr__(self) -> str:
        """String representation for debugging"""
        status = "running" if self.running else "stopped"
        return f"Application({status})"
