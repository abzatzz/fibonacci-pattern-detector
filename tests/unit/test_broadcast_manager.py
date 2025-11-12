"""
Unit Tests for BroadcastManager

Tests WebSocket broadcast manager.
Handles client connections and message broadcasting.

Test Coverage:
- Initialization
- Client tracking
- Broadcasting messages
- Statistics
- Error handling
- Edge cases

Note: These are UNIT tests - no real WebSocket server started.
Uses mocks to avoid actual network I/O.
"""

import pytest
import json
from unittest.mock import MagicMock, AsyncMock, patch, call
from datetime import datetime

from core.broadcast_manager import BroadcastManager


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def mock_logger():
    """Mock logger"""
    return MagicMock()


@pytest.fixture
def broadcast_manager(mock_logger):
    """BroadcastManager instance with mock logger"""
    return BroadcastManager(
        host="localhost",
        port=8765,
        logger=mock_logger
    )


@pytest.fixture
def mock_websocket():
    """Mock WebSocket client"""
    mock_ws = AsyncMock()
    mock_ws.remote_address = ("127.0.0.1", 12345)
    mock_ws.send = AsyncMock()
    mock_ws.close = AsyncMock()
    return mock_ws


# =============================================================================
# TEST INITIALIZATION
# =============================================================================

class TestBroadcastManagerInitialization:
    """Test BroadcastManager initialization"""

    def test_initializes_with_correct_config(self, mock_logger):
        """Should initialize with correct configuration"""
        manager = BroadcastManager(
            host="0.0.0.0",
            port=9999,
            logger=mock_logger,
            max_message_size=5 * 1024 * 1024
        )

        assert manager.host == "0.0.0.0"
        assert manager.port == 9999
        assert manager.logger is mock_logger
        assert manager.max_message_size == 5 * 1024 * 1024

        # Initial state
        assert len(manager.clients) == 0
        assert manager.running is False
        assert manager.total_messages_sent == 0
        assert manager.total_connections == 0

    def test_uses_default_logger_if_none_provided(self):
        """Should create default logger if none provided"""
        manager = BroadcastManager()

        # Should have a logger
        assert manager.logger is not None

    def test_repr_returns_string(self, broadcast_manager):
        """Should return string representation"""
        result = repr(broadcast_manager)

        assert "BroadcastManager" in result
        assert "stopped" in result  # Not running yet
        assert "0 clients" in result


# =============================================================================
# TEST CLIENT TRACKING
# =============================================================================

class TestClientTracking:
    """Test client connection tracking"""

    def test_add_client(self, broadcast_manager, mock_websocket):
        """Should add client to set"""
        # Manually add client (simulating _handle_client)
        broadcast_manager.clients.add(mock_websocket)
        broadcast_manager.total_connections += 1

        assert len(broadcast_manager.clients) == 1
        assert mock_websocket in broadcast_manager.clients
        assert broadcast_manager.total_connections == 1

    def test_remove_client(self, broadcast_manager, mock_websocket):
        """Should remove client from set"""
        # Add then remove
        broadcast_manager.clients.add(mock_websocket)
        broadcast_manager.clients.discard(mock_websocket)

        assert len(broadcast_manager.clients) == 0
        assert mock_websocket not in broadcast_manager.clients

    def test_multiple_clients(self, broadcast_manager):
        """Should track multiple clients"""
        clients = [AsyncMock() for _ in range(5)]

        for client in clients:
            broadcast_manager.clients.add(client)

        assert len(broadcast_manager.clients) == 5


# =============================================================================
# TEST BROADCASTING
# =============================================================================

class TestBroadcast:
    """Test broadcast() method"""

    @pytest.mark.asyncio
    async def test_broadcasts_to_single_client(
            self,
            broadcast_manager,
            mock_websocket
    ):
        """Should broadcast message to single client"""
        broadcast_manager.clients.add(mock_websocket)

        message = {
            'type': 'test',
            'data': 'hello'
        }

        await broadcast_manager.broadcast(message)

        # Should have sent message
        mock_websocket.send.assert_called_once()

        # Verify JSON message
        sent_message = mock_websocket.send.call_args[0][0]
        parsed = json.loads(sent_message)

        assert parsed['type'] == 'test'
        assert parsed['data'] == 'hello'
        assert 'timestamp' in parsed  # Auto-added

        # Statistics updated
        assert broadcast_manager.total_messages_sent == 1

    @pytest.mark.asyncio
    async def test_broadcasts_to_multiple_clients(
            self,
            broadcast_manager
    ):
        """Should broadcast to all connected clients"""
        # Create 3 mock clients
        clients = [AsyncMock() for _ in range(3)]
        for client in clients:
            broadcast_manager.clients.add(client)

        message = {'type': 'test', 'value': 42}

        await broadcast_manager.broadcast(message)

        # All clients should receive
        for client in clients:
            client.send.assert_called_once()

        # Statistics
        assert broadcast_manager.total_messages_sent == 3

    @pytest.mark.asyncio
    async def test_adds_timestamp_if_missing(
            self,
            broadcast_manager,
            mock_websocket
    ):
        """Should add timestamp if not present in message"""
        broadcast_manager.clients.add(mock_websocket)

        message = {'type': 'test'}

        await broadcast_manager.broadcast(message)

        # Check sent message has timestamp
        sent_message = mock_websocket.send.call_args[0][0]
        parsed = json.loads(sent_message)

        assert 'timestamp' in parsed
        assert isinstance(parsed['timestamp'], int)

    @pytest.mark.asyncio
    async def test_preserves_existing_timestamp(
            self,
            broadcast_manager,
            mock_websocket
    ):
        """Should preserve timestamp if already present"""
        broadcast_manager.clients.add(mock_websocket)

        custom_timestamp = 1234567890123
        message = {
            'type': 'test',
            'timestamp': custom_timestamp
        }

        await broadcast_manager.broadcast(message)

        # Check timestamp preserved
        sent_message = mock_websocket.send.call_args[0][0]
        parsed = json.loads(sent_message)

        assert parsed['timestamp'] == custom_timestamp

    @pytest.mark.asyncio
    async def test_skips_broadcast_if_no_clients(
            self,
            broadcast_manager,
            mock_logger
    ):
        """Should skip broadcast if no clients connected"""
        # No clients
        assert len(broadcast_manager.clients) == 0

        message = {'type': 'test'}

        await broadcast_manager.broadcast(message)

        # Should log debug message
        assert mock_logger.debug.called

        # No messages sent
        assert broadcast_manager.total_messages_sent == 0

    @pytest.mark.asyncio
    async def test_removes_disconnected_clients(
            self,
            broadcast_manager
    ):
        """Should remove clients that fail to receive"""
        # Create client that raises exception
        failing_client = AsyncMock()
        failing_client.send.side_effect = Exception("Connection lost")
        failing_client.remote_address = ("127.0.0.1", 12345)

        working_client = AsyncMock()

        broadcast_manager.clients.add(failing_client)
        broadcast_manager.clients.add(working_client)

        message = {'type': 'test'}

        await broadcast_manager.broadcast(message)

        # Failing client should be removed
        assert failing_client not in broadcast_manager.clients

        # Working client should remain
        assert working_client in broadcast_manager.clients


# =============================================================================
# TEST CONVENIENCE METHODS
# =============================================================================

class TestConvenienceMethods:
    """Test convenience broadcast methods"""

    @pytest.mark.asyncio
    async def test_broadcast_ticker_update(
            self,
            broadcast_manager,
            mock_websocket
    ):
        """Should broadcast ticker update"""
        broadcast_manager.clients.add(mock_websocket)

        await broadcast_manager.broadcast_ticker_update(
            symbol="BTCUSDT",
            long_fiba={'status': 'ACTIVE'},
            short_fiba={'status': 'FORMING'}
        )

        # Should have sent
        mock_websocket.send.assert_called_once()

        # Verify message structure
        sent_message = mock_websocket.send.call_args[0][0]
        parsed = json.loads(sent_message)

        assert parsed['type'] == 'ticker_update'
        assert parsed['symbol'] == 'BTCUSDT'
        assert 'long_fiba' in parsed
        assert 'short_fiba' in parsed

    @pytest.mark.asyncio
    async def test_broadcast_ticker_status(
            self,
            broadcast_manager,
            mock_websocket
    ):
        """Should broadcast ticker status"""
        broadcast_manager.clients.add(mock_websocket)

        await broadcast_manager.broadcast_ticker_status(
            symbol="ETHUSDT",
            status="streaming",
            message="Processing candles"
        )

        # Verify message
        sent_message = mock_websocket.send.call_args[0][0]
        parsed = json.loads(sent_message)

        assert parsed['type'] == 'ticker_status'
        assert parsed['symbol'] == 'ETHUSDT'
        assert parsed['status'] == 'streaming'
        assert parsed['message'] == 'Processing candles'

    @pytest.mark.asyncio
    async def test_broadcast_system_event(
            self,
            broadcast_manager,
            mock_websocket
    ):
        """Should broadcast system event"""
        broadcast_manager.clients.add(mock_websocket)

        await broadcast_manager.broadcast_system_event(
            event="startup",
            details={'version': '1.0.0'}
        )

        # Verify message
        sent_message = mock_websocket.send.call_args[0][0]
        parsed = json.loads(sent_message)

        assert parsed['type'] == 'system'
        assert parsed['event'] == 'startup'
        assert parsed['details']['version'] == '1.0.0'


# =============================================================================
# TEST STATISTICS
# =============================================================================

class TestStatistics:
    """Test statistics methods"""

    def test_get_connected_clients_count(self, broadcast_manager):
        """Should return correct client count"""
        assert broadcast_manager.get_connected_clients_count() == 0

        # Add clients
        clients = [AsyncMock() for _ in range(3)]
        for client in clients:
            broadcast_manager.clients.add(client)

        assert broadcast_manager.get_connected_clients_count() == 3

    def test_get_statistics(self, broadcast_manager):
        """Should return complete statistics"""
        # Set some values
        broadcast_manager.running = True
        broadcast_manager.total_connections = 10
        broadcast_manager.total_messages_sent = 100
        broadcast_manager.clients.add(AsyncMock())

        stats = broadcast_manager.get_statistics()

        assert stats['running'] is True
        assert stats['active_connections'] == 1
        assert stats['total_connections'] == 10
        assert stats['total_messages_sent'] == 100
        assert stats['host'] == 'localhost'
        assert stats['port'] == 8765


# =============================================================================
# TEST ERROR HANDLING
# =============================================================================

class TestErrorHandling:
    """Test error handling"""

    @pytest.mark.asyncio
    async def test_handles_json_serialization_error(
            self,
            broadcast_manager,
            mock_websocket,
            mock_logger
    ):
        """Should handle JSON serialization errors gracefully"""
        broadcast_manager.clients.add(mock_websocket)

        # Create non-serializable message
        class NonSerializable:
            pass

        message = {'type': 'test', 'obj': NonSerializable()}

        await broadcast_manager.broadcast(message)

        # Should log error
        assert mock_logger.error.called

        # Should not send anything
        mock_websocket.send.assert_not_called()

    @pytest.mark.asyncio
    async def test_handles_send_error_gracefully(
            self,
            broadcast_manager,
            mock_logger
    ):
        """Should handle send errors without crashing"""
        # Client that always fails
        failing_client = AsyncMock()
        failing_client.send.side_effect = Exception("Send failed")
        failing_client.remote_address = ("127.0.0.1", 12345)

        broadcast_manager.clients.add(failing_client)

        message = {'type': 'test'}

        # Should not raise exception
        await broadcast_manager.broadcast(message)

        # Client should be removed
        assert len(broadcast_manager.clients) == 0


# =============================================================================
# TEST EDGE CASES
# =============================================================================

class TestEdgeCases:
    """Test edge cases and boundary conditions"""

    @pytest.mark.asyncio
    async def test_broadcast_with_empty_message(
            self,
            broadcast_manager,
            mock_websocket
    ):
        """Should handle empty message"""
        broadcast_manager.clients.add(mock_websocket)

        message = {}

        await broadcast_manager.broadcast(message)

        # Should still send (with timestamp added)
        mock_websocket.send.assert_called_once()

        sent_message = mock_websocket.send.call_args[0][0]
        parsed = json.loads(sent_message)

        assert 'timestamp' in parsed

    @pytest.mark.asyncio
    async def test_broadcast_with_large_message(
            self,
            broadcast_manager,
            mock_websocket
    ):
        """Should handle large messages"""
        broadcast_manager.clients.add(mock_websocket)

        # Large message (but within JSON limits)
        message = {
            'type': 'test',
            'data': 'x' * 10000  # 10KB of data
        }

        await broadcast_manager.broadcast(message)

        # Should send successfully
        mock_websocket.send.assert_called_once()

    def test_repr_when_running(self, broadcast_manager):
        """Should show running status in repr"""
        broadcast_manager.running = True
        broadcast_manager.clients.add(AsyncMock())

        result = repr(broadcast_manager)

        assert "running" in result
        assert "1 clients" in result


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
