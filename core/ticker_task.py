"""
Fiba Tracker - Ticker Task

Actor for single ticker.
Manages lifecycle: recovery → WebSocket stream → processing → reconnect.
"""

import asyncio
import time
import logging
from typing import Callable, Optional

from models.ticker_info import TickerInfo
from models.ticker_dynamic import TickerDynamic
from models.candle import Candle
from models.enums import TickerStatus, Direction, ExitReason
from core.ticker_recoverer import TickerRecoverer
from core.fiba_updater import FibaUpdater
from database.db_manager import DBManager
from services.binance_stream_factory import BinanceStreamFactory


class TickerTask:
    """
    Actor for single ticker

    Responsibilities:
    - Lifecycle management (start → recover → stream → stop)
    - WebSocket stream handling
    - Candle processing via FibaUpdater
    - Reconnect logic with linear backoff
    - State broadcasting
    - Error handling with Telegram notifications

    States:
    - INITIALIZING: Created, not started
    - RECOVERING: Loading historical data
    - STREAMING: Active, processing WebSocket messages
    - ERROR: Fatal error, requires restart
    """

    def __init__(
        self,
        ticker_info: TickerInfo,
        stream_factory: BinanceStreamFactory,
        ticker_recoverer: TickerRecoverer,
        fiba_updater: FibaUpdater,
        db_manager: DBManager,
        broadcast_callback: Callable,
        telegram_notifier,  # TelegramNotifier (will be implemented later)
        logger: logging.Logger
    ):
        """
        Initialize ticker task

        Args:
            ticker_info: Static ticker configuration
            stream_factory: Factory for creating WebSocket streams
            ticker_recoverer: Recovery logic (load from DB + historical data)
            fiba_updater: Fiba processing logic
            db_manager: Database manager
            broadcast_callback: Async function to broadcast updates
            telegram_notifier: Telegram notifier for errors
            logger: Ticker-specific logger
        """
        self.ticker_info = ticker_info
        self.symbol = ticker_info.symbol
        self.stream_factory = stream_factory
        self.ticker_recoverer = ticker_recoverer
        self.fiba_updater = fiba_updater
        self.db_manager = db_manager
        self.broadcast_callback = broadcast_callback
        self.telegram_notifier = telegram_notifier
        self.logger = logger

        # State
        self.ticker_dynamic: Optional[TickerDynamic] = None
        self.stream_key: Optional[str] = None
        self.running = False

        # Reconnect tracking
        self.disconnect_time: Optional[int] = None
        self.reconnect_attempts = 0

        # Reconnect delays (linear backoff)
        self.reconnect_delays = [1, 2, 3, 5, 10, 15, 30, 60]  # seconds

        self.logger.info(f"{self.symbol}: TickerTask initialized")

    # =========================================================================
    # LIFECYCLE
    # =========================================================================

    async def start(self):
        """
        Start ticker task

        Flow:
        1. Set status to RECOVERING
        2. Recover state (load from DB + historical data)
        3. Broadcast recovery status
        4. Start WebSocket stream
        5. Set status to STREAMING
        6. Broadcast initial state

        Raises:
            Exception: If recovery or stream start fails
        """
        if self.running:
            self.logger.warning(f"{self.symbol}: Already running")
            return

        self.running = True
        self.logger.info(f"{self.symbol}: Starting ticker task")

        try:
            # 1. Recovery phase
            await self._recover()

            # 2. Start WebSocket stream
            await self._start_stream()

            self.logger.info(f"{self.symbol}: Ticker task started successfully")

        except Exception as e:
            self.logger.error(f"{self.symbol}: Failed to start: {e}", exc_info=True)
            self.running = False

            # Notify Telegram
            if self.telegram_notifier:
                await self.telegram_notifier.send_error(
                    f"Failed to start ticker {self.symbol}: {e}",
                    error=e
                )

            raise

    async def stop(self):
        """
        Stop ticker task

        Flow:
        1. Set running flag to False
        2. Cancel stream task
        3. Close WebSocket stream
        4. Cleanup

        Note:
            Active fibas remain in DB (not closed)
        """
        if not self.running:
            self.logger.warning(f"{self.symbol}: Already stopped")
            return

        self.logger.info(f"{self.symbol}: Stopping ticker task")

        self.running = False

        # Close stream
        if self.stream_key:
            try:
                await self.stream_factory.stop_stream(self.stream_key)
                self.stream_key = None
            except Exception as e:
                self.logger.warning(f"{self.symbol}: Error stopping stream: {e}")

        self.logger.info(f"{self.symbol}: Ticker task stopped")

    # =========================================================================
    # RECOVERY
    # =========================================================================

    async def _recover(self):
        """
        Recover ticker state

        Flow:
        1. Set status to RECOVERING
        2. Broadcast status
        3. Use TickerRecoverer to load state
        4. Mark as synced

        Updates:
            self.ticker_dynamic with recovered state
        """
        self.logger.info(f"{self.symbol}: Starting recovery")

        # Broadcast recovering status (before we have ticker_dynamic)
        # Create minimal message
        status_message = {
            'type': 'ticker_status',
            'symbol': self.symbol,
            'status': 'recovering',
            'message': 'Loading historical data...',
            'timestamp': int(time.time() * 1000)
        }
        await self.broadcast_callback(status_message)

        # Recover via TickerRecoverer (creates full TickerDynamic)
        self.ticker_dynamic = await self.ticker_recoverer.recover_ticker(
            ticker_info=self.ticker_info,
            ticker_logger=self.logger,
            fiba_updater=self.fiba_updater
        )

        self.logger.info(
            f"{self.symbol}: Recovery complete - "
            f"LONG: {self.ticker_dynamic.long_fiba.status.value} "
            f"({self.ticker_dynamic.long_fiba.percentage:.2f}%), "
            f"SHORT: {self.ticker_dynamic.short_fiba.status.value} "
            f"({self.ticker_dynamic.short_fiba.percentage:.2f}%)"
        )

    # =========================================================================
    # WEBSOCKET STREAM
    # =========================================================================

    async def _start_stream(self):
        """
        Start WebSocket stream

        Uses factory.start_kline_stream which properly manages WebSocket lifecycle
        """
        self.logger.info(f"{self.symbol}: Starting WebSocket stream")

        # Set status to STREAMING (IMPORTANT!)
        self.ticker_dynamic.status = TickerStatus.STREAMING
        await self._broadcast_ticker_update()

        # Start stream via factory (handles async with internally)
        # Factory will call _handle_kline_message for each incoming message
        self.stream_key = await self.stream_factory.start_kline_stream(
            symbol=self.symbol,
            interval='1h',
            message_handler=self._handle_kline_message
        )

        self.logger.info(f"{self.symbol}: WebSocket stream started: {self.stream_key}")

    async def _handle_kline_message(self, msg: dict):
        """
        Handle incoming kline message from WebSocket

        Called by BinanceStreamFactory for each message.

        Args:
            msg: WebSocket message containing kline data
        """
        try:
            # Extract data wrapper (futures WebSocket format)
            data = msg.get('data')
            if not data:
                self.logger.warning(f"{self.symbol}: No data in message")
                return

            # Extract kline from data
            kline = data.get('k')
            if not kline:
                self.logger.warning(f"{self.symbol}: No kline in data")
                return

            # Build Candle object
            candle = Candle(
                timestamp=kline['t'],
                open=float(kline['o']),
                high=float(kline['h']),
                low=float(kline['l']),
                close=float(kline['c']),
                volume=float(kline['v'])
            )

            # Process via FibaUpdater
            self.ticker_dynamic = await self.fiba_updater.process_candle(
                ticker_dynamic=self.ticker_dynamic,
                candle=candle,
                ticker_info=self.ticker_info
            )

            # Broadcast update
            await self._broadcast_ticker_update()

        except Exception as e:
            self.logger.error(f"{self.symbol}: Error handling kline: {e}", exc_info=True)
            # Don't re-raise - let stream continue

    async def _on_kline_update(self, msg: dict):
        """
        Process kline update from WebSocket

        Args:
            msg: WebSocket message
                Format from futures_kline_socket():
                {
                  'stream': 'btcusdt@kline_1h',
                  'data': {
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
                }
        """
        try:
            # Extract data wrapper (futures WebSocket format)
            data = msg.get('data')
            if not data:
                self.logger.warning(f"{self.symbol}: No data in message")
                return

            # Extract kline from data
            kline = data.get('k')
            if not kline:
                self.logger.warning(f"{self.symbol}: No kline in data")
                return

            # Create Candle object
            candle = Candle.from_binance(kline)

            self.logger.debug(
                f"{self.symbol}: Processing candle at {candle.timestamp}"
            )

            # Process via FibaUpdater
            self.ticker_dynamic = await self.fiba_updater.process_candle(
                self.ticker_dynamic,
                candle,
                self.ticker_info
            )

            # Broadcast update
            await self._broadcast_ticker_update()

        except Exception as e:
            self.logger.error(
                f"{self.symbol}: Fatal error in _on_kline_update: {e}",
                exc_info=True
            )

            # Stop ticker on FibaUpdater error
            await self._handle_fatal_error(e)

    # =========================================================================
    # RECONNECT LOGIC
    # =========================================================================

    async def _handle_disconnect(self):
        """
        Handle WebSocket disconnect

        Strategy:
        - Track disconnect time
        - Attempt reconnect with linear backoff
        - If disconnect > 5 minutes → full recovery
        - If reconnect fails after max attempts → notify Telegram
        """
        self.disconnect_time = int(time.time() * 1000)

        self.logger.warning(f"{self.symbol}: WebSocket disconnected")

        # Attempt reconnect with linear backoff
        await self._reconnect_with_retry()

    async def _reconnect_with_retry(self):
        """
        Reconnect with linear backoff

        Tries reconnect with increasing delays:
        1s, 2s, 3s, 5s, 10s, 15s, 30s, 60s

        If disconnect duration > 5 minutes → full recovery
        """
        # Safety check
        if self.disconnect_time is None:
            self.logger.warning(f"{self.symbol}: disconnect_time is None, setting to now")
            self.disconnect_time = int(time.time() * 1000)

        for attempt, delay in enumerate(self.reconnect_delays):
            if not self.running:
                self.logger.info(f"{self.symbol}: Stopped during reconnect")
                return

            self.reconnect_attempts = attempt + 1

            self.logger.info(
                f"{self.symbol}: Reconnect attempt {self.reconnect_attempts}/{len(self.reconnect_delays)}"
            )

            try:
                # Calculate disconnect duration
                disconnect_duration = int(time.time() * 1000) - self.disconnect_time
                disconnect_duration_sec = disconnect_duration // 1000

                # Check if need full recovery (> 5 minutes)
                if disconnect_duration_sec > 300:
                    self.logger.warning(
                        f"{self.symbol}: Disconnect duration {disconnect_duration_sec}s > 5min, "
                        f"performing full recovery"
                    )
                    await self._recover()

                # Reconnect stream
                await self._start_stream()

                # Success!
                self.logger.info(
                    f"{self.symbol}: Reconnected successfully after {self.reconnect_attempts} attempts"
                )

                # Reset counters
                self.disconnect_time = None
                self.reconnect_attempts = 0

                return

            except Exception as e:
                self.logger.warning(
                    f"{self.symbol}: Reconnect attempt {self.reconnect_attempts} failed: {e}"
                )

                # Wait before next attempt
                if attempt < len(self.reconnect_delays) - 1:
                    self.logger.info(f"{self.symbol}: Waiting {delay}s before next attempt")
                    await asyncio.sleep(delay)

        # Failed all reconnect attempts
        self.logger.error(
            f"{self.symbol}: Failed to reconnect after {len(self.reconnect_delays)} attempts"
        )

        # Notify Telegram
        if self.telegram_notifier:
            await self.telegram_notifier.send_error(
                f"Ticker {self.symbol} failed to reconnect after {len(self.reconnect_delays)} attempts"
            )

        # Stop ticker
        self.running = False

    # =========================================================================
    # ERROR HANDLING
    # =========================================================================

    async def _handle_fatal_error(self, error: Exception):
        """
        Handle fatal error (FibaUpdater failure)

        Actions:
        1. Stop ticker
        2. Set status to ERROR
        3. Broadcast error status
        4. Notify Telegram

        Args:
            error: Exception that occurred
        """
        self.logger.error(
            f"{self.symbol}: Fatal error, stopping ticker: {error}",
            exc_info=True
        )

        # Set status to ERROR
        if self.ticker_dynamic:
            self.ticker_dynamic.status = TickerStatus.ERROR
            await self._broadcast_status(f"Fatal error: {error}")

        # Notify Telegram
        if self.telegram_notifier:
            await self.telegram_notifier.send_error(
                f"Ticker {self.symbol} stopped due to fatal error",
                error=error
            )

        # Stop ticker
        await self.stop()

    # =========================================================================
    # BROADCASTING
    # =========================================================================

    async def _broadcast_ticker_update(self):
        """
        Broadcast ticker_update message

        Only broadcasts when status == STREAMING

        Message format:
            {
              "type": "ticker_update",
              "symbol": "BTCUSDT",
              "status": "streaming",
              "timestamp": 1699123200000,
              "long_fiba": { ... },
              "short_fiba": { ... }
            }
        """
        if not self.ticker_dynamic:
            return

        # Only broadcast updates when STREAMING
        if self.ticker_dynamic.status != TickerStatus.STREAMING:
            return

        message = {
            'type': 'ticker_update',
            'symbol': self.symbol,
            'status': self.ticker_dynamic.status.value,
            'timestamp': int(time.time() * 1000),
            'long_fiba': self.ticker_dynamic.long_fiba.to_dict(),
            'short_fiba': self.ticker_dynamic.short_fiba.to_dict()
        }

        await self.broadcast_callback(message)

    async def _broadcast_status(self, message: str):
        """
        Broadcast ticker_status message

        Used for INITIALIZING, RECOVERING, ERROR states

        Args:
            message: Status message

        Message format:
            {
              "type": "ticker_status",
              "symbol": "BTCUSDT",
              "status": "recovering",
              "message": "Loading historical data...",
              "timestamp": 1699123200000
            }
        """
        if not self.ticker_dynamic:
            return

        status_message = {
            'type': 'ticker_status',
            'symbol': self.symbol,
            'status': self.ticker_dynamic.status.value,
            'message': message,
            'timestamp': int(time.time() * 1000)
        }

        await self.broadcast_callback(status_message)

    # =========================================================================
    # STATE MANAGEMENT
    # =========================================================================

    def get_state(self) -> Optional[TickerDynamic]:
        """
        Get current ticker state

        Returns:
            TickerDynamic or None if not initialized
        """
        return self.ticker_dynamic

    async def reset_fiba(self, direction: Direction):
        """
        Manually reset fiba for direction

        Used by REST API endpoint.

        Args:
            direction: LONG or SHORT

        Flow:
        1. Close current fiba in DB (with FORCED reason)
        2. Create new FORMING fiba
        3. Broadcast update
        """
        if not self.ticker_dynamic:
            raise ValueError(f"{self.symbol}: Ticker not initialized")

        self.logger.info(f"{self.symbol}: Manual reset requested for {direction.value}")

        # Get current fiba
        if direction == Direction.LONG:
            current_fiba = self.ticker_dynamic.long_fiba
        else:
            current_fiba = self.ticker_dynamic.short_fiba

        # Close in DB if should be saved
        if current_fiba.should_save_to_db():
            await self.db_manager.close_fiba(
                fiba_id=current_fiba.fiba_id,
                reason=ExitReason.FORCED
            )

        # Create new FORMING fiba
        from models.fiba import Fiba, generate_fiba_id
        from models.enums import FibaStatus, BadPattern

        current_time = int(time.time() * 1000)

        new_fiba = Fiba(
            fiba_id=generate_fiba_id(self.symbol, direction, current_time),
            symbol=self.symbol,
            direction=direction,
            status=FibaStatus.FORMING,
            bad_pattern=BadPattern.NONE,
            start_price=0.0,
            extremum_price=0.0,
            percentage=0.0,
            current_lvl=0,
            lowest_lvl=0,
            start_time=current_time,
            extremum_time=current_time,
            bars_count=0,
            bars_since_extremum=0,
            created_at=current_time,
            updated_at=current_time
        )

        # Update ticker dynamic
        if direction == Direction.LONG:
            self.ticker_dynamic.long_fiba = new_fiba
        else:
            self.ticker_dynamic.short_fiba = new_fiba

        # Broadcast update
        await self._broadcast_ticker_update()

        self.logger.info(f"{self.symbol}: {direction.value} fiba reset complete")

    def __repr__(self) -> str:
        """String representation for debugging"""
        status = self.ticker_dynamic.status.value if self.ticker_dynamic else "not_initialized"
        return f"TickerTask({self.symbol} {status} running={self.running})"
