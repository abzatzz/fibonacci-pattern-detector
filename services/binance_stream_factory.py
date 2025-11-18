"""
Fiba Tracker - Binance Stream Factory

Factory for creating Binance WebSocket streams with proper async handling.
"""

import logging
import asyncio
from typing import Any, Callable, Optional
from datetime import datetime, timezone

from binance import BinanceSocketManager


class BinanceStreamFactory:
    """
    Factory for creating Binance WebSocket streams

    Properly uses python-binance's ReconnectingWebsocket with async context manager
    to enable automatic reconnection and keep-alive handling.

    Responsibilities:
    - Create and manage kline streams
    - Monitor stream health
    - Track statistics
    - Handle graceful shutdown
    """

    def __init__(
            self,
            binance_client: Any,
            logger: logging.Logger
    ):
        """
        Initialize factory

        Args:
            binance_client: Binance AsyncClient instance
            logger: Logger instance
        """
        self.binance_client = binance_client
        self.logger = logger

        # Track active streams
        self._active_streams: dict[str, dict] = {}
        self._stream_tasks: dict[str, asyncio.Task] = {}

    async def start_kline_stream(
            self,
            symbol: str,
            interval: str,
            message_handler: Callable
    ) -> str:
        """
        Start monitored kline stream with automatic reconnection

        Creates a WebSocket stream using python-binance's ReconnectingWebsocket.
        The stream automatically handles:
        - Connection establishment
        - Ping/pong keep-alive
        - Automatic reconnection on disconnect

        Args:
            symbol: Trading pair (e.g., "BTCUSDT")
            interval: Kline interval (e.g., "1h")
            message_handler: Async function(msg) to handle incoming messages

        Returns:
            Stream key string (e.g., "btcusdt@kline_1h")

        Example:
            async def handle_kline(msg):
                print(f"Kline data: {msg}")

            stream_key = await factory.start_kline_stream(
                symbol="BTCUSDT",
                interval="1h",
                message_handler=handle_kline
            )
        """
        stream_key = f"{symbol.lower()}@kline_{interval}"

        # Check if already running
        if stream_key in self._stream_tasks:
            self.logger.warning(f"[{stream_key}] Stream already running")
            return stream_key

        # Initialize tracking
        self._active_streams[stream_key] = {
            'symbol': symbol,
            'interval': interval,
            'last_message_time': None,
            'total_messages': 0,
            'created_at': datetime.now(timezone.utc),
            'status': 'starting'
        }

        # Start listener task
        task = asyncio.create_task(
            self._run_stream_listener(
                stream_key,
                symbol,
                interval,
                message_handler
            ),
            name=f"stream_{stream_key}"
        )
        self._stream_tasks[stream_key] = task

        self.logger.info(f"[{stream_key}] Stream task created")

        return stream_key

    async def _run_stream_listener(
            self,
            stream_key: str,
            symbol: str,
            interval: str,
            message_handler: Callable
    ):
        """
        Run stream listener loop with automatic reconnection

        This method properly uses the ReconnectingWebsocket context manager
        which handles:
        1. WebSocket connection establishment
        2. Automatic ping/pong keep-alive
        3. Automatic reconnection on disconnect
        4. Connection lifecycle management

        Args:
            stream_key: Stream identifier
            symbol: Trading pair symbol
            interval: Kline interval
            message_handler: Callback for processing messages
        """
        info = self._active_streams[stream_key]

        try:
            self.logger.debug(f"[{stream_key}] Creating BinanceSocketManager...")

            # Create BinanceSocketManager
            bsm = BinanceSocketManager(self.binance_client)

            # Create stream (returns ReconnectingWebsocket instance)
            stream = bsm.futures_kline_socket(symbol=symbol, interval=interval)

            self.logger.debug(f"[{stream_key}] Connecting to WebSocket...")

            # CRITICAL: Use async with to properly start the WebSocket
            # This opens the connection and enables automatic reconnection
            async with stream as s:
                info['status'] = 'connected'
                info['last_message_time'] = datetime.now(timezone.utc)

                self.logger.info(f"[{stream_key}] WebSocket connected")

                # Main message loop
                while True:
                    try:
                        # Receive message
                        # ReconnectingWebsocket handles:
                        # - Automatic reconnection if connection drops
                        # - Ping/pong keep-alive messages
                        # - Connection timeout detection
                        msg = await s.recv()

                        # Update tracking
                        now = datetime.now(timezone.utc)
                        info['last_message_time'] = now
                        info['total_messages'] += 1

                        # Log occasionally for monitoring
                        if info['total_messages'] % 100 == 0:
                            self.logger.debug(
                                f"[{stream_key}] Received {info['total_messages']} messages"
                            )

                        # Process message
                        try:
                            await message_handler(msg)
                        except Exception as e:
                            self.logger.error(
                                f"[{stream_key}] Error in message handler: {e}",
                                exc_info=True
                            )
                            # Continue receiving messages even if handler fails

                    except asyncio.CancelledError:
                        self.logger.info(f"[{stream_key}] Listener cancelled")
                        raise  # Re-raise to exit cleanly

                    except Exception as e:
                        self.logger.error(
                            f"[{stream_key}] Error receiving message: {e}",
                            exc_info=True
                        )
                        # The async with context manager will handle reconnection
                        # if this is a connection error
                        raise  # Let the context manager handle it

        except asyncio.CancelledError:
            self.logger.info(f"[{stream_key}] Listener task cancelled")

        except Exception as e:
            self.logger.error(
                f"[{stream_key}] Fatal stream error: {e}",
                exc_info=True
            )

        finally:
            # Cleanup
            info['status'] = 'disconnected'
            info['stopped_at'] = datetime.now(timezone.utc)
            self.logger.info(f"[{stream_key}] Listener stopped")

    async def stop_stream(self, stream_key: str):
        """
        Stop a specific stream

        Args:
            stream_key: Stream identifier (e.g., "btcusdt@kline_1h")
        """
        if stream_key not in self._stream_tasks:
            self.logger.warning(f"[{stream_key}] Stream not found")
            return

        self.logger.info(f"[{stream_key}] Stopping stream...")

        # Cancel task
        task = self._stream_tasks[stream_key]
        task.cancel()

        try:
            await task
        except asyncio.CancelledError:
            pass

        # Cleanup
        del self._stream_tasks[stream_key]

        self.logger.info(f"[{stream_key}] Stream stopped")

    async def stop_all_streams(self):
        """
        Stop all active streams gracefully
        """
        if not self._stream_tasks:
            self.logger.info("No active streams to stop")
            return

        self.logger.info(f"Stopping {len(self._stream_tasks)} stream(s)...")

        # Cancel all tasks
        for stream_key, task in list(self._stream_tasks.items()):
            self.logger.debug(f"[{stream_key}] Cancelling...")
            task.cancel()

        # Wait for all to complete
        await asyncio.gather(
            *self._stream_tasks.values(),
            return_exceptions=True
        )

        # Clear tracking
        self._stream_tasks.clear()

        self.logger.info("All streams stopped")

    def get_stream_stats(self, stream_key: str) -> Optional[dict]:
        """
        Get statistics for a specific stream

        Args:
            stream_key: Stream identifier

        Returns:
            Dict with stream statistics or None if not found

        Example:
            stats = factory.get_stream_stats("btcusdt@kline_1h")
            if stats:
                print(f"Messages: {stats['total_messages']}")
                print(f"Status: {stats['status']}")
        """
        return self._active_streams.get(stream_key)

    def get_all_stats(self) -> dict:
        """
        Get statistics for all active streams

        Returns:
            Dict mapping stream_key -> statistics
        """
        return dict(self._active_streams)

    def is_stream_active(self, stream_key: str) -> bool:
        """
        Check if a stream is currently active

        Args:
            stream_key: Stream identifier

        Returns:
            True if stream exists and is not cancelled
        """
        if stream_key not in self._stream_tasks:
            return False

        task = self._stream_tasks[stream_key]
        return not task.done()

    def get_active_stream_count(self) -> int:
        """
        Get count of currently active streams

        Returns:
            Number of active streams
        """
        return len([
            task for task in self._stream_tasks.values()
            if not task.done()
        ])

    def __repr__(self) -> str:
        """String representation for debugging"""
        active_count = self.get_active_stream_count()
        return (
            f"BinanceStreamFactory("
            f"client={self.binance_client}, "
            f"active_streams={active_count}/{len(self._stream_tasks)})"
        )
