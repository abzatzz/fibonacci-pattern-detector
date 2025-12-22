"""
Fiba Tracker - Ticker Synchronizer

Synchronizes running tickers with main.ticker table.
Handles initial load and periodic sync with database.
"""

import asyncio
import logging
import re
from typing import List, Set

from sqlalchemy import select

from models.ticker_info import TickerInfo
from database.models import TickerInfoDBModel
from database.db_manager import DBManager
from core.ticker_manager import TickerManager


class TickerSynchronizer:
    """
    Synchronizes running tickers with database

    Responsibilities:
    - Load ticker configs from main.ticker table
    - Initial sync on application startup
    - Periodic sync (detect added/removed tickers)
    - Start new tickers automatically
    - Stop removed tickers automatically

    Usage:
        synchronizer = TickerSynchronizer(
            db_manager=db_manager,
            ticker_manager=ticker_manager,
            logger=logger,
            sync_interval=60
        )

        # Initial load
        ticker_infos = await synchronizer.initial_sync()
        await ticker_manager.start_all_tickers(ticker_infos)

        # Start periodic sync
        await synchronizer.start()

        # Later...
        await synchronizer.stop()
    """

    def __init__(
            self,
            db_manager: DBManager,
            ticker_manager: TickerManager,
            logger: logging.Logger,
            sync_interval: int = 60
    ):
        """
        Initialize synchronizer

        Args:
            db_manager: Shared database manager
            ticker_manager: Manages all ticker tasks
            logger: System logger
            sync_interval: Seconds between sync cycles (default: 60)
        """
        self.db_manager = db_manager
        self.ticker_manager = ticker_manager
        self.logger = logger
        self.sync_interval = sync_interval

        # Runtime state
        self.running = False
        self.sync_task = None
        self.config = None

        self.logger.info(
            f"TickerSynchronizer initialized (sync_interval={sync_interval}s)"
        )

    # =========================================================================
    # PUBLIC API
    # =========================================================================

    def _filter_tickers(
            self,
            ticker_infos: List[TickerInfo],
            verbose: bool = True  # ← ДОБАВИТЬ параметр
    ) -> List[TickerInfo]:
        """
        Filter tickers based on configuration rules

        Args:
            ticker_infos: List of tickers from database
            verbose: Log all filter results (False = only log if filtered)

        Returns:
            Filtered list of tickers
        """
        filtered = []
        skipped = {}

        # Get config settings
        strict_ascii = getattr(self.config, 'STRICT_ASCII_FILTER', True)
        require_usdt = getattr(self.config, 'REQUIRE_USDT_SUFFIX', True)
        blacklist = getattr(self.config, 'TICKER_BLACKLIST', [])
        log_filtered = getattr(self.config, 'LOG_FILTERED_TICKERS', True)

        # Build regex pattern
        if require_usdt:
            pattern = re.compile(r'^[A-Z0-9]+USDT$')
        else:
            pattern = re.compile(r'^[A-Z0-9]+$')

        for ticker in ticker_infos:
            symbol = ticker.symbol

            # Check 1: Manual blacklist
            if symbol in blacklist:
                skipped[symbol] = 'blacklisted'
                continue

            # Check 2: Strict ASCII filter
            if strict_ascii:
                if not pattern.match(symbol):
                    if not symbol.isascii():
                        skipped[symbol] = 'non-ASCII'
                    elif require_usdt and not symbol.endswith('USDT'):
                        skipped[symbol] = 'no USDT suffix'
                    else:
                        skipped[symbol] = 'invalid chars'
                    continue

            # Passed all filters
            filtered.append(ticker)

        # Logging
        if log_filtered:
            if skipped:
                # Always log if something was filtered
                self.logger.info(
                    f"Ticker filter: {len(filtered)} passed, {len(skipped)} filtered"
                )

                # Group by reason
                reasons = {}
                for symbol, reason in skipped.items():
                    reasons.setdefault(reason, []).append(symbol)

                for reason, symbols in sorted(reasons.items()):
                    count = len(symbols)
                    sample = ', '.join(sorted(symbols)[:10])
                    if count > 10:
                        sample += f' (+{count - 10} more)'

                    self.logger.info(f"  Filtered ({reason}): {sample}")

            elif verbose:
                # Only log "0 filtered" if verbose=True (initial sync)
                self.logger.info(f"Ticker filter: {len(filtered)} passed, 0 filtered")
            # else: silent (periodic sync, nothing filtered)

        return filtered

    async def initial_sync(self) -> List[TickerInfo]:
        """
        Initial synchronization on startup

        Returns:
            List of filtered TickerInfo objects
        """
        self.logger.info("Performing initial sync with database...")

        ticker_infos = await self.db_manager.get_all_ticker_infos()
        self.logger.info(f"Loaded {len(ticker_infos)} tickers from database")

        # Apply filters (verbose=True для startup)
        filtered_tickers = self._filter_tickers(ticker_infos, verbose=True)

        self.logger.info(
            f"Initial sync complete: {len(filtered_tickers)} tickers ready to start"
        )

        return filtered_tickers

    async def start(self):
        """
        Start periodic synchronization

        Creates background task that runs every sync_interval seconds.
        Compares database state with running tickers and syncs them.

        Call this AFTER starting initial tickers via TickerManager.

        Raises:
            RuntimeError: If already running
        """
        if self.running:
            self.logger.warning("Synchronizer already running")
            return

        self.running = True
        self.sync_task = asyncio.create_task(self._sync_loop())

        self.logger.info(
            f"Periodic synchronization started (every {self.sync_interval}s)"
        )

    async def stop(self):
        """
        Stop periodic synchronization

        Gracefully cancels background task.
        """
        if not self.running:
            self.logger.debug("Synchronizer not running, nothing to stop")
            return

        self.logger.info("Stopping synchronizer...")

        self.running = False

        if self.sync_task:
            self.sync_task.cancel()
            try:
                await self.sync_task
            except asyncio.CancelledError:
                pass

        self.logger.info("Synchronizer stopped")

    async def force_sync(self):
        """
        Manually trigger sync (for debugging/testing)

        Can be called via REST API or admin interface.
        Useful for:
        - Testing without waiting for interval
        - Admin forcing sync after DB changes
        - Debugging synchronization issues
        """
        self.logger.info("Force sync triggered manually")
        await self._perform_sync()

    # =========================================================================
    # PRIVATE IMPLEMENTATION
    # =========================================================================

    async def _sync_loop(self):
        """
        Background task that performs periodic sync

        Runs every sync_interval seconds.
        Handles exceptions to prevent task death.
        """
        self.logger.debug("Sync loop started")

        while self.running:
            try:
                # Wait for interval
                await asyncio.sleep(self.sync_interval)

                # Check if still running (might have been stopped during sleep)
                if not self.running:
                    break

                # Perform sync
                await self._perform_sync()

            except asyncio.CancelledError:
                self.logger.debug("Sync loop cancelled")
                break

            except Exception as e:
                self.logger.error(
                    f"Error in sync loop: {e}",
                    exc_info=True
                )
                # Continue running despite error
                # Next sync attempt will happen after interval

        self.logger.debug("Sync loop stopped")

    async def _perform_sync(self):
        """
        Perform single sync operation

        Flow:
        1. Load current database state (active tickers)
        2. Get currently running tickers from TickerManager
        3. Calculate diff (to_start, to_stop)
        4. Stop removed tickers (in DB but removed or status changed)
        5. Start new tickers (added to DB)

        This method is separated from _sync_loop() for:
        - Testability (can call directly in tests)
        - Manual trigger via force_sync()
        - Clear single responsibility
        """
        self.logger.debug("Performing sync...")

        try:
            # 1. Load current DB state
            db_tickers = await self.db_manager.get_all_ticker_infos()

            # Apply filters (verbose=False для periodic sync)
            db_tickers = self._filter_tickers(db_tickers, verbose=False)

            db_symbols: Set[str] = {t.symbol for t in db_tickers}

            # 2. Get currently running tickers
            running_symbols: Set[str] = set(self.ticker_manager.get_running_tickers())

            # 3. Calculate diff
            to_start = db_symbols - running_symbols  # In DB but not running
            to_stop = running_symbols - db_symbols  # Running but not in DB

            # 4. Stop removed tickers
            for symbol in to_stop:
                try:
                    self.logger.info(
                        f"Stopping ticker {symbol} (removed from DB or status changed)"
                    )
                    await self.ticker_manager.stop_ticker(symbol)

                except Exception as e:
                    self.logger.error(
                        f"Failed to stop ticker {symbol}: {e}",
                        exc_info=True
                    )

            # 5. Start new tickers
            for symbol in to_start:
                try:
                    # Find TickerInfo for this symbol
                    ticker_info = next(
                        (t for t in db_tickers if t.symbol == symbol),
                        None
                    )

                    if not ticker_info:
                        self.logger.error(
                            f"Could not find TickerInfo for {symbol} (should not happen)"
                        )
                        continue

                    self.logger.info(
                        f"Starting ticker {symbol} (added to DB)"
                    )

                    await self.ticker_manager.start_ticker(ticker_info)

                    # Delay between starts to avoid connection spam
                    # Same as sequential startup in TickerManager
                    await asyncio.sleep(1.2)

                except Exception as e:
                    self.logger.error(
                        f"Failed to start ticker {symbol}: {e}",
                        exc_info=True
                    )

            # Log summary
            if to_start or to_stop:
                self.logger.info(
                    f"Sync complete: started {len(to_start)} ticker(s), "
                    f"stopped {len(to_stop)} ticker(s)"
                )
            else:
                self.logger.debug("Sync complete: no changes detected")

        except Exception as e:
            self.logger.error(f"Sync failed: {e}", exc_info=True)

    def __repr__(self) -> str:
        """String representation for debugging"""
        status = "running" if self.running else "stopped"
        return f"TickerSynchronizer({status}, interval={self.sync_interval}s)"
