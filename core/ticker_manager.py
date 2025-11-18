"""
Fiba Tracker - Ticker Manager

Manages all ticker actors (TickerTask instances).
Handles creation, startup, shutdown, and global operations.
"""

import asyncio
import logging
import time
from typing import Dict, Optional, List, Callable, Any

from models.ticker_info import TickerInfo
from models.ticker_dynamic import TickerDynamic
from models.enums import Direction, TickerStatus
from core.ticker_task import TickerTask
from core.ticker_recoverer import TickerRecoverer
from core.fiba_updater import FibaUpdater
from core.historical_data_loader import HistoricalDataLoader
from database.db_manager import DBManager
from services.binance_stream_factory import BinanceStreamFactory
from utils.logger import get_ticker_logger


class TickerManager:
    """
    Manages all ticker actors

    Responsibilities:
    - Create TickerTask for each ticker
    - Sequential startup (respects WebSocket connection limits)
    - Global operations (get states, reset fibas)
    - Graceful shutdown

    Usage:
        manager = TickerManager(...)
        await manager.start_all_tickers(ticker_infos)

        # Get state
        state = manager.get_ticker_state("BTCUSDT")

        # Reset fiba
        await manager.reset_fiba("BTCUSDT", Direction.LONG)

        # Shutdown
        await manager.stop_all_tickers()
    """

    def __init__(
        self,
        db_manager: DBManager,
        historical_loader: HistoricalDataLoader,
        stream_factory: BinanceStreamFactory,
        broadcast_callback: Optional[Callable],
        telegram_notifier,  # TelegramNotifier
        logger: logging.Logger,
        startup_interval: float = 1.2,
        detailed_candle_logging: bool = False,
        initial_candles_count: int = 200,
        max_recovery_candles: int = 200,
        max_open_fiba_age_candles: int = 900,
        min_percentage_for_active: float = 10.0,
        min_bars_for_active: int = 2,
        forming_level: int = 500,
        bad_begin_level: int = 400,
        bad_begin_multiplier: float = 2.0,
        bad_pump_multiplier: float = 2.5,
        max_bars_in_fiba: int = 300,
        max_bars_since_extremum: int = 200
    ):
        """
        Initialize ticker manager

        Args:
            db_manager: Database manager (shared)
            historical_loader: Historical data loader (shared)
            stream_factory: Binance stream factory (shared)
            broadcast_callback: Callback for broadcasting updates
            telegram_notifier: Telegram notifier for errors
            logger: System logger
            startup_interval: Delay between ticker startups (seconds)

            Fiba detection parameters:
            initial_candles_count: Initial candles on first start
            max_recovery_candles: Max candles on recovery
            max_open_fiba_age_candles: Max age for open fibas
            min_percentage_for_active: Min % for FORMING → ACTIVE
            min_bars_for_active: Min bars for ACTIVE
            forming_level: Forming level (500 = 50%)
            bad_begin_level: Bad begin level (400 = 40%)
            bad_begin_multiplier: Bad begin multiplier
            bad_pump_multiplier: Bad pump multiplier
            max_bars_in_fiba: Max bars before timeout
            max_bars_since_extremum: Max bars without extremum update
        """
        self.db_manager = db_manager
        self.historical_loader = historical_loader
        self.stream_factory = stream_factory
        self.broadcast_callback = broadcast_callback
        self.telegram_notifier = telegram_notifier
        self.logger = logger
        self.startup_interval = startup_interval
        self.detailed_candle_logging = detailed_candle_logging

        # Store fiba detection parameters
        self.initial_candles_count = initial_candles_count
        self.max_recovery_candles = max_recovery_candles
        self.max_open_fiba_age_candles = max_open_fiba_age_candles
        self.min_percentage_for_active = min_percentage_for_active
        self.min_bars_for_active = min_bars_for_active
        self.forming_level = forming_level
        self.bad_begin_level = bad_begin_level
        self.bad_begin_multiplier = bad_begin_multiplier
        self.bad_pump_multiplier = bad_pump_multiplier
        self.max_bars_in_fiba = max_bars_in_fiba
        self.max_bars_since_extremum = max_bars_since_extremum

        # Ticker tasks storage
        self.tickers: Dict[str, TickerTask] = {}

        # Create shared TickerRecoverer (one instance for all)
        self.ticker_recoverer = TickerRecoverer(
            db_manager=db_manager,
            historical_loader=historical_loader,
            logger=logger,
            initial_candles_count=initial_candles_count,
            max_recovery_candles=max_recovery_candles,
            max_open_fiba_age_candles=max_open_fiba_age_candles
        )

        self.logger.info("TickerManager initialized")

    # =========================================================================
    # STARTUP & SHUTDOWN
    # =========================================================================

    async def start_all_tickers(self, ticker_infos: List[TickerInfo]):
        """
        Start all tickers sequentially

        Respects WebSocket connection limits (300 connections per 5 minutes).
        Uses startup_interval (default 1.2 sec) between each ticker.

        Args:
            ticker_infos: List of ticker configurations

        Flow:
            For each ticker (sequential):
            1. Create TickerTask
            2. Start ticker (recovery + WebSocket)
            3. Store in self.tickers
            4. Wait startup_interval
        """
        total = len(ticker_infos)
        self.logger.info(f"Starting {total} tickers sequentially...")

        for i, ticker_info in enumerate(ticker_infos):
            try:
                # Create ticker task
                ticker_task = self._create_ticker_task(ticker_info)

                # Start ticker (recovery + WebSocket)
                await ticker_task.start()

                # Store in dict
                self.tickers[ticker_info.symbol] = ticker_task

                self.logger.info(
                    f"Started ticker {i+1}/{total}: {ticker_info.symbol}"
                )

            except Exception as e:
                self.logger.error(
                    f"Failed to start {ticker_info.symbol}: {e}",
                    exc_info=True
                )

                # Notify Telegram
                if self.telegram_notifier:
                    await self.telegram_notifier.send_error(
                        f"Failed to start ticker {ticker_info.symbol}",
                        error=e
                    )

            # Wait before next ticker
            if i < total - 1:
                await asyncio.sleep(self.startup_interval)

        self.logger.info(
            f"Startup complete: {len(self.tickers)}/{total} tickers running "
            f"(took {total * self.startup_interval:.0f} seconds)"
        )

    async def stop_all_tickers(self):
        """
        Stop all tickers gracefully

        Stops all tickers in parallel for faster shutdown.
        """
        if not self.tickers:
            self.logger.info("No tickers to stop")
            return

        total = len(self.tickers)
        self.logger.info(f"Stopping {total} tickers...")

        # Stop all in parallel
        tasks = [
            ticker_task.stop()
            for ticker_task in self.tickers.values()
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Log errors
        errors = [r for r in results if isinstance(r, Exception)]
        if errors:
            self.logger.error(f"Errors during shutdown: {len(errors)}")

        # Clear dict
        self.tickers.clear()

        self.logger.info(f"All {total} tickers stopped")

    async def start_ticker(self, ticker_info: TickerInfo):
        """
        Start single ticker

        Args:
            ticker_info: Ticker configuration

        Raises:
            ValueError: If ticker already running
        """
        if ticker_info.symbol in self.tickers:
            raise ValueError(f"Ticker {ticker_info.symbol} already running")

        self.logger.info(f"Starting ticker: {ticker_info.symbol}")

        # Create and start
        ticker_task = self._create_ticker_task(ticker_info)
        await ticker_task.start()

        # Store
        self.tickers[ticker_info.symbol] = ticker_task

        self.logger.info(f"Ticker {ticker_info.symbol} started")

    async def stop_ticker(self, symbol: str):
        """
        Stop single ticker

        Args:
            symbol: Trading pair

        Raises:
            ValueError: If ticker not found
        """
        if symbol not in self.tickers:
            raise ValueError(f"Ticker {symbol} not found")

        self.logger.info(f"Stopping ticker: {symbol}")

        ticker_task = self.tickers[symbol]
        await ticker_task.stop()

        # Remove from dict
        del self.tickers[symbol]

        self.logger.info(f"Ticker {symbol} stopped")

    # =========================================================================
    # TICKER CREATION
    # =========================================================================

    def _create_ticker_task(self, ticker_info: TickerInfo) -> TickerTask:
        """
        Create TickerTask instance for ticker

        Creates ticker-specific instances:
        - Logger (ticker-specific)
        - FibaUpdater (ticker-specific)

        Shares:
        - TickerRecoverer (shared)
        - DBManager (shared)
        - StreamFactory (shared)
        - BroadcastCallback (shared)
        - TelegramNotifier (shared)

        Args:
            ticker_info: Ticker configuration

        Returns:
            TickerTask instance
        """
        # Create ticker-specific logger
        ticker_logger = get_ticker_logger(ticker_info.symbol)

        # Create ticker-specific FibaUpdater
        fiba_updater = FibaUpdater(
            logger=ticker_logger,
            db_manager=self.db_manager,
            detailed_logging=self.detailed_candle_logging,
            min_percentage_for_active=self.min_percentage_for_active,
            min_bars_for_active=self.min_bars_for_active,
            forming_level=self.forming_level,
            bad_begin_level=self.bad_begin_level,
            bad_begin_multiplier=self.bad_begin_multiplier,
            bad_pump_multiplier=self.bad_pump_multiplier,
            max_bars_in_fiba=self.max_bars_in_fiba,
            max_bars_since_extremum=self.max_bars_since_extremum
        )

        # Create TickerTask
        ticker_task = TickerTask(
            ticker_info=ticker_info,
            stream_factory=self.stream_factory,  # Shared
            ticker_recoverer=self.ticker_recoverer,  # Shared
            fiba_updater=fiba_updater,  # Ticker-specific
            db_manager=self.db_manager,  # Shared
            broadcast_callback=self.broadcast_callback,  # Shared
            telegram_notifier=self.telegram_notifier,  # Shared
            logger=ticker_logger  # Ticker-specific
        )

        return ticker_task

    # =========================================================================
    # STATE MANAGEMENT
    # =========================================================================

    def get_ticker_state(self, symbol: str) -> Optional[TickerDynamic]:
        """
        Get current state for ticker

        Args:
            symbol: Trading pair

        Returns:
            TickerDynamic or None if ticker not found
        """
        ticker_task = self.tickers.get(symbol)
        if not ticker_task:
            return None

        return ticker_task.get_state()

    def get_all_states(self) -> Dict[str, TickerDynamic]:
        """
        Get states for all tickers

        Returns:
            Dict of {symbol: TickerDynamic}
        """
        states = {}

        for symbol, ticker_task in self.tickers.items():
            state = ticker_task.get_state()
            if state:
                states[symbol] = state

        return states

    def get_snapshot_for_broadcast(self) -> List[Dict[str, Any]]:
        """
        Get snapshot of all tickers for WebSocket broadcast

        Returns snapshot in format ready for clients:
        [
            {
                'symbol': 'BTCUSDT',
                'status': 'streaming',
                'long_fiba': {...},
                'short_fiba': {...}
            },
            ...
        ]

        Returns:
            List of ticker snapshots
        """
        snapshot = []

        for symbol, ticker_task in self.tickers.items():
            state = ticker_task.get_state()

            # Only include tickers in STREAMING status with valid state
            if state and state.status == TickerStatus.STREAMING:
                snapshot.append({
                    'type': 'ticker_update',
                    'symbol': symbol,
                    'status': state.status.value,
                    'timestamp': int(time.time() * 1000),
                    'long_fiba': state.long_fiba.to_dict(),
                    'short_fiba': state.short_fiba.to_dict()
                })

        return snapshot

    def get_running_tickers(self) -> List[str]:
        """
        Get list of running ticker symbols

        Returns:
            List of symbols
        """
        return list(self.tickers.keys())

    def get_ticker_count(self) -> int:
        """
        Get number of running tickers

        Returns:
            Count
        """
        return len(self.tickers)

    # =========================================================================
    # FIBA OPERATIONS
    # =========================================================================

    async def reset_fiba(self, symbol: str, direction: Direction):
        """
        Manually reset fiba for ticker

        Args:
            symbol: Trading pair
            direction: LONG or SHORT

        Raises:
            ValueError: If ticker not found
        """
        if symbol not in self.tickers:
            raise ValueError(f"Ticker {symbol} not found")

        self.logger.info(f"Resetting {direction.value} fiba for {symbol}")

        ticker_task = self.tickers[symbol]
        await ticker_task.reset_fiba(direction)

        self.logger.info(f"{symbol} {direction.value} fiba reset complete")

    def __repr__(self) -> str:
        """String representation for debugging"""
        return f"TickerManager({len(self.tickers)} tickers running)"
