"""
Fiba Tracker - Broadcast Manager

Manages WebSocket broadcasting to connected clients.
Handles client connections, message queuing, and broadcasting.
"""

import asyncio
import logging
import json
from typing import Set, Dict, Any, Optional
from datetime import datetime
import websockets
from websockets.legacy.server import WebSocketServerProtocol
from utils.rate_limiter import RateLimiter, IPWhitelist


class BroadcastManager:
    """
    Manages WebSocket broadcasting to clients

    Responsibilities:
    - Accept WebSocket connections
    - Track connected clients
    - Broadcast messages to all clients
    - Handle client disconnections
    - Message queuing (if needed)

    Message types:
    - ticker_update: Fiba updates from tickers
    - ticker_status: Ticker status changes
    - system: System events

    Usage:
        manager = BroadcastManager(
            host="0.0.0.0",
            port=8765,
            logger=logger
        )

        await manager.start()

        # Broadcast from ticker
        await manager.broadcast({
            'type': 'ticker_update',
            'symbol': 'BTCUSDT',
            'data': {...}
        })

        await manager.stop()
    """

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 8765,
        logger: Optional[logging.Logger] = None,
        max_message_size: int = 10 * 1024 * 1024,  # 10 MB
        snapshot_callback = None,  # Callback to get current state
        rate_limiting_enabled: bool = True,
        max_connections_per_minute: int = 100,
        whitelist_file: Optional[str] = None
    ):
        """
        Initialize broadcast manager

        Args:
            host: WebSocket server host
            port: WebSocket server port
            logger: Logger instance
            max_message_size: Maximum message size in bytes
            snapshot_callback: Optional async function to get initial state snapshot
                               Called when new client connects
        """
        self.host = host
        self.port = port
        self.logger = logger or logging.getLogger(__name__)
        self.max_message_size = max_message_size
        self.snapshot_callback = snapshot_callback

        # Connected clients
        self.clients: Set[WebSocketServerProtocol] = set()

        # Server state
        self.server = None
        self.running = False

        # Statistics
        self.total_messages_sent = 0
        self.total_connections = 0

        # Rate limiting
        self.rate_limiting_enabled = rate_limiting_enabled

        if rate_limiting_enabled:
            self.rate_limiter = RateLimiter(
                max_requests=max_connections_per_minute,
                window_seconds=60,
                logger=logger
            )
            self.ip_whitelist = IPWhitelist(
                whitelist_file=whitelist_file,
                logger=logger
            )
            logger.info("✓ Rate limiting enabled for WebSocket")
        else:
            self.rate_limiter = None
            self.ip_whitelist = None
            logger.info("⚠ Rate limiting DISABLED for WebSocket")

        self.logger.info(
            f"BroadcastManager initialized (ws://{host}:{port})"
        )

    # =========================================================================
    # SERVER LIFECYCLE
    # =========================================================================

    async def start(self):
        """
        Start WebSocket server

        Creates WebSocket server and starts accepting connections.

        Raises:
            RuntimeError: If already running
        """
        if self.running:
            self.logger.warning("BroadcastManager already running")
            return

        self.logger.info(f"Starting WebSocket server on {self.host}:{self.port}")

        try:
            self.server = await websockets.serve(
                self._handle_client,
                self.host,
                self.port,
                max_size=self.max_message_size,
                ping_interval=20,  # Send ping every 20 seconds
                ping_timeout=10    # Close if no pong within 10 seconds
            )

            self.running = True

            self.logger.info(
                f"WebSocket server started on ws://{self.host}:{self.port}"
            )

        except Exception as e:
            self.logger.error(f"Failed to start WebSocket server: {e}", exc_info=True)
            raise

    async def stop(self):
        """
        Stop WebSocket server

        Closes all client connections and stops server.
        """
        if not self.running:
            self.logger.debug("BroadcastManager not running")
            return

        self.logger.info("Stopping WebSocket server...")

        self.running = False

        # Close all client connections
        if self.clients:
            self.logger.info(f"Closing {len(self.clients)} client connection(s)")

            close_tasks = [
                self._close_client(client)
                for client in self.clients.copy()
            ]

            await asyncio.gather(*close_tasks, return_exceptions=True)

        # Close server
        if self.server:
            self.server.close()
            await self.server.wait_closed()

        self.logger.info(
            f"WebSocket server stopped "
            f"(total connections: {self.total_connections}, "
            f"messages sent: {self.total_messages_sent})"
        )

    # =========================================================================
    # BROADCASTING
    # =========================================================================

    async def broadcast(self, message: Dict[str, Any]):
        """
        Broadcast message to all connected clients

        Args:
            message: Message dictionary to broadcast

        Example:
            await broadcast_manager.broadcast({
                'type': 'ticker_update',
                'symbol': 'BTCUSDT',
                'timestamp': 1234567890,
                'long_fiba': {...},
                'short_fiba': {...}
            })
        """
        if not self.clients:
            self.logger.debug("No clients connected, skipping broadcast")
            return

        # Add timestamp if not present
        if 'timestamp' not in message:
            message['timestamp'] = int(datetime.now().timestamp() * 1000)

        # Serialize to JSON
        try:
            json_message = json.dumps(message)
        except Exception as e:
            self.logger.error(f"Failed to serialize message: {e}")
            return

        # Broadcast to all clients
        disconnected_clients = []

        for client in self.clients.copy():
            try:
                await client.send(json_message)
                self.total_messages_sent += 1

            except websockets.exceptions.ConnectionClosed:
                disconnected_clients.append(client)

            except Exception as e:
                self.logger.warning(
                    f"Error sending to client {client.remote_address}: {e}"
                )
                disconnected_clients.append(client)

        # Remove disconnected clients
        for client in disconnected_clients:
            self.clients.discard(client)
            self.logger.debug(
                f"Removed disconnected client {client.remote_address}"
            )

    async def broadcast_ticker_update(
        self,
        symbol: str,
        long_fiba: Dict[str, Any],
        short_fiba: Dict[str, Any]
    ):
        """
        Broadcast ticker update (convenience method)

        Args:
            symbol: Trading pair
            long_fiba: LONG fiba data (serialized)
            short_fiba: SHORT fiba data (serialized)
        """
        await self.broadcast({
            'type': 'ticker_update',
            'symbol': symbol,
            'long_fiba': long_fiba,
            'short_fiba': short_fiba
        })

    async def broadcast_ticker_status(
        self,
        symbol: str,
        status: str,
        message: str
    ):
        """
        Broadcast ticker status change (convenience method)

        Args:
            symbol: Trading pair
            status: Status string (initializing, recovering, streaming, error)
            message: Status message
        """
        await self.broadcast({
            'type': 'ticker_status',
            'symbol': symbol,
            'status': status,
            'message': message
        })

    async def broadcast_system_event(
        self,
        event: str,
        details: Optional[Dict[str, Any]] = None
    ):
        """
        Broadcast system event (convenience method)

        Args:
            event: Event name (startup, shutdown, error, etc.)
            details: Additional event details
        """
        message = {
            'type': 'system',
            'event': event
        }

        if details:
            message['details'] = details

        await self.broadcast(message)

    # =========================================================================
    # CLIENT HANDLING
    # =========================================================================

    async def _handle_client(self, websocket: WebSocketServerProtocol, path=None):
        """
        Handle client connection

        Args:
            websocket: WebSocket connection
            path: Request path
        """
        client_address = websocket.remote_address
        client_ip = client_address[0] if client_address else "unknown"

        # ← ДОБАВИТЬ rate limiting проверку В САМОМ НАЧАЛЕ:
        if self.rate_limiting_enabled:
            # Check IP whitelist
            if self.ip_whitelist and not self.ip_whitelist.is_allowed(client_ip):
                self.logger.warning(f"Blocked connection from {client_ip} (not in whitelist)")
                await websocket.close(code=1008, reason="IP not allowed")
                return

            # Check rate limit
            if self.rate_limiter and not self.rate_limiter.is_allowed(client_ip):
                self.logger.warning(f"Rate limit exceeded for {client_ip}")
                await websocket.close(code=1008, reason="Rate limit exceeded")
                return
        self.logger.info(f"New client connected: {client_address}")

        # Add to clients set
        self.clients.add(websocket)
        self.total_connections += 1

        try:
            # Send welcome message
            await websocket.send(json.dumps({
                'type': 'system',
                'event': 'connected',
                'message': 'Connected to Fiba Tracker',
                'timestamp': int(datetime.now().timestamp() * 1000)
            }))

            # Send initial snapshot if callback provided
            if self.snapshot_callback:
                try:
                    snapshot = self.snapshot_callback()

                    # Отправляем всегда, даже если пустой
                    await websocket.send(json.dumps({
                        'type': 'snapshot',
                        'tickers': snapshot if snapshot else [],
                        'timestamp': int(datetime.now().timestamp() * 1000)
                    }))

                    self.logger.info(
                        f"Sent initial snapshot to {client_address} "
                        f"({len(snapshot) if snapshot else 0} tickers)"
                    )
                except Exception as e:
                    self.logger.error(f"Error sending snapshot: {e}", exc_info=True)

            # Keep connection alive (wait for disconnect)
            async for message in websocket:
                # Echo back (or handle client messages if needed)
                self.logger.debug(f"Received from {client_address}: {message}")

        except websockets.exceptions.ConnectionClosed as e:
            self.logger.info(
                f"Client {client_address} disconnected: {e.code} {e.reason}"
            )

        except Exception as e:
            self.logger.error(
                f"Error handling client {client_address}: {e}",
                exc_info=True
            )

        finally:
            # Remove from clients set
            self.clients.discard(websocket)
            self.logger.info(
                f"Client {client_address} removed "
                f"({len(self.clients)} active connection(s))"
            )

    async def _close_client(self, client: WebSocketServerProtocol):
        """
        Close client connection gracefully

        Args:
            client: WebSocket connection
        """
        try:
            await client.close(code=1000, reason="Server shutdown")
        except Exception as e:
            self.logger.debug(f"Error closing client: {e}")

    # =========================================================================
    # STATUS & STATISTICS
    # =========================================================================

    def get_connected_clients_count(self) -> int:
        """
        Get number of connected clients

        Returns:
            Count of active connections
        """
        return len(self.clients)

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get broadcast statistics

        Returns:
            Dictionary with statistics
        """
        return {
            'running': self.running,
            'active_connections': len(self.clients),
            'total_connections': self.total_connections,
            'total_messages_sent': self.total_messages_sent,
            'host': self.host,
            'port': self.port
        }

    def __repr__(self) -> str:
        """String representation for debugging"""
        status = "running" if self.running else "stopped"
        return (
            f"BroadcastManager({status}, "
            f"{len(self.clients)} clients, "
            f"ws://{self.host}:{self.port})"
        )
