"""
Fiba Tracker - Historical Data Loader

Loads historical candles from Binance Futures REST API.
Simple implementation without queueing - concurrency controlled by caller.
"""

import logging
import time
from typing import List

from models.candle import Candle
from utils.time_utils import format_bar_time


class HistoricalDataLoader:
    """
    Loads historical candles from Binance Futures REST API

    Simple, focused implementation for recovery phase.
    No internal queueing - concurrency managed by Application (sequential calls).
    """

    def __init__(
            self,
            binance_client,  # Custom Binance HTTP client (passed from Application)
            logger: logging.Logger,
            timeout: int = 10
    ):
        """
        Initialize loader

        Args:
            binance_client: Binance HTTP client (shared instance from Application)
            logger: Logger instance
            timeout: Request timeout in seconds
        """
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
        Fetch recent historical candles from Binance

        Args:
            symbol: Trading pair (e.g., "BTCUSDT")
            interval: Timeframe (default: "1h")
            limit: Number of candles to fetch (max 1500, default 200)

        Returns:
            List of Candle objects, sorted by timestamp (oldest first)

        Raises:
            Exception: On HTTP errors or invalid response

        API Endpoint:
            GET /fapi/v1/klines

        Example response from Binance:
            [
              [
                1499040000000,      // 0: Open time
                "0.01634000",       // 1: Open
                "0.80000000",       // 2: High
                "0.01575800",       // 3: Low
                "0.01577100",       // 4: Close
                "148976.11427815",  // 5: Volume
                1499644799999,      // 6: Close time
                "2434.19055334",    // 7: Quote asset volume
                308,                // 8: Number of trades
                "141484.11427815",  // 9: Taker buy base asset volume
                "2279.19055334",    // 10: Taker buy quote asset volume
                "0"                 // 11: Ignore
              ]
            ]
        """
        try:
            self.logger.debug(
                f"Fetching {limit} candles for {symbol} ({interval})"
            )

            # Make request via shared Binance client
            response = await self.binance_client.futures_klines(
                symbol=symbol,
                interval=interval,
                limit=limit
            )

            # Parse response
            candles = [self._parse_kline(kline_data) for kline_data in response]

            self.logger.info(
                f"Fetched {len(candles)} candles for {symbol}: "
                f"[{candles[0].timestamp} - {candles[-1].timestamp}]"
            )

            return candles

        except Exception as e:
            self.logger.error(
                f"Failed to fetch candles for {symbol}: {e}",
                exc_info=True
            )
            raise

    async def fetch_candles_since(
            self,
            symbol: str,
            start_time: int,
            interval: str = "1h",
            max_candles: int = 200
    ) -> List[Candle]:
        """
        Fetch candles from specific start time to now

        Args:
            symbol: Trading pair
            start_time: Start timestamp in milliseconds
            interval: Timeframe (default: "1h")
            max_candles: Maximum number of candles to fetch (for safety)

        Returns:
            List of Candle objects from start_time to now

        Note:
            If period is too long (> max_candles), fetches only recent max_candles.
        """
        try:
            self.logger.info(
                f"Fetching candles for {symbol} since {format_bar_time(start_time)} : {start_time}"
            )

            # Make request with startTime parameter
            response = await self.binance_client.futures_klines(
                symbol=symbol,
                interval=interval,
                limit=max_candles
            )

            # Parse response
            candles = [self._parse_kline(kline_data) for kline_data in response]

            # Safety limit: trim if too many candles
            if len(candles) > max_candles:
                self.logger.warning(
                    f"{symbol}: Got {len(candles)} candles, trimming to {max_candles}"
                )
                candles = candles[-max_candles:]  # Keep most recent

            if candles:
                self.logger.info(
                    f"Fetched {len(candles)} candles for {symbol} "
                    f"from {start_time}: [{candles[0].timestamp} - {candles[-1].timestamp}]"
                )
            else:
                self.logger.warning(
                    f"No candles found for {symbol} since {start_time}"
                )

            return candles

        except Exception as e:
            self.logger.error(
                f"Failed to fetch candles since {start_time} for {symbol}: {e}",
                exc_info=True
            )
            raise

    @staticmethod
    def _parse_kline(kline_data: list) -> Candle:
        """
        Parse raw Binance kline data to Candle object

        Args:
            kline_data: Raw kline array from Binance API

        Returns:
            Candle object

        Format:
            [open_time, open, high, low, close, volume, close_time, ...]
        """
        return Candle.from_rest_api(kline_data)
