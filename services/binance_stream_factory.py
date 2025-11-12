"""
Fiba Tracker - Binance Stream Factory

Factory for creating Binance WebSocket streams.
Encapsulates stream creation logic and provides easy testability.
"""

import logging
from typing import Any

from binance import BinanceSocketManager


class BinanceStreamFactory:
    """
    Factory for creating Binance WebSocket streams

    Responsibilities:
    - Create kline (candlestick) streams
    - Encapsulate BinanceSocketManager logic
    - Provide clean interface for stream creation
    - Enable easy mocking for tests

    Usage:
        factory = BinanceStreamFactory(binance_client)
        stream = factory.create_kline_stream("BTCUSDT", "1h")

        async with stream as s:
            while True:
                msg = await s.recv()
                # Process message
    """

    def __init__(
            self,
            binance_client: Any,  # python-binance Client instance
            logger: logging.Logger
    ):
        """
        Initialize factory

        Args:
            binance_client: Binance client instance (from python-binance library)
            logger: Logger instance
        """
        self.binance_client = binance_client
        self.logger = logger

    def create_kline_stream(self, symbol: str, interval: str = '1h'):
        """
        Create kline (candlestick) WebSocket stream

        Args:
            symbol: Trading pair (e.g., "BTCUSDT")
            interval: Kline interval (default: "1h")
                Valid intervals: 1m, 3m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 8h, 12h, 1d, 3d, 1w, 1M

        Returns:
            AsyncContextManager for WebSocket stream
            Use with: async with stream as s: ...

        Example:
            stream = factory.create_kline_stream("BTCUSDT", "1h")

            async with stream as s:
                while True:
                    msg = await s.recv()

                    # Message format:
                    # {
                    #   'e': 'kline',
                    #   's': 'BTCUSDT',
                    #   'k': {
                    #     't': 1699123200000,  # Open time
                    #     'o': '34500.00',     # Open
                    #     'h': '34800.00',     # High
                    #     'l': '34400.00',     # Low
                    #     'c': '34750.00',     # Close
                    #     'v': '1234.56',      # Volume
                    #     'x': True            # Is closed?
                    #   }
                    # }

        Note:
            Stream must be used as async context manager.
            Returns AsyncContextManager, not the stream directly.
        """
        self.logger.debug(f"Creating kline stream for {symbol} ({interval})")

        # Create BinanceSocketManager
        bsm = BinanceSocketManager(self.binance_client)

        # Create kline socket
        # Returns AsyncContextManager
        stream = bsm.futures_kline_socket(symbol=symbol, interval=interval)

        self.logger.debug(f"Kline stream created for {symbol}")

        return stream

    def __repr__(self) -> str:
        """String representation for debugging"""
        return f"BinanceStreamFactory(client={self.binance_client})"