"""
Fiba Tracker - Candle Model

Represents a single OHLCV candle (1 hour timeframe).
"""

from dataclasses import dataclass
from typing import Dict, Any


@dataclass
class Candle:
    """
    OHLCV candle data structure

    All prices are in quote currency (USDT for perpetual futures).
    Timestamp is in milliseconds (Binance standard).
    """
    timestamp: int  # Open time (milliseconds since epoch)
    open: float  # Opening price
    high: float  # Highest price
    low: float  # Lowest price
    close: float  # Closing price
    volume: float  # Trading volume

    @property
    def is_bullish(self) -> bool:
        """
        Check if candle is bullish (closed higher or equal to open)

        Returns:
            True if close >= open, False otherwise
        """
        return self.close >= self.open

    @classmethod
    def from_binance(cls, kline_data: Dict[str, Any]) -> 'Candle':
        """
        Create Candle from Binance kline data

        Args:
            kline_data: Dictionary with Binance kline format
                {
                    't': 1699123200000,  # Open time
                    'o': '34500.00',     # Open
                    'h': '34800.00',     # High
                    'l': '34400.00',     # Low
                    'c': '34750.00',     # Close
                    'v': '1234.56'       # Volume
                }

        Returns:
            Candle instance
        """
        return cls(
            timestamp=int(kline_data['t']),
            open=float(kline_data['o']),
            high=float(kline_data['h']),
            low=float(kline_data['l']),
            close=float(kline_data['c']),
            volume=float(kline_data['v'])
        )

    @classmethod
    def from_rest_api(cls, kline_list: list) -> 'Candle':
        """
        Create Candle from Binance REST API kline format

        Args:
            kline_list: List format from REST API
                [
                    1699123200000,  # Open time
                    '34500.00',     # Open
                    '34800.00',     # High
                    '34400.00',     # Low
                    '34750.00',     # Close
                    '1234.56',      # Volume
                    ...             # Other fields (ignored)
                ]

        Returns:
            Candle instance
        """
        return cls(
            timestamp=int(kline_list[0]),
            open=float(kline_list[1]),
            high=float(kline_list[2]),
            low=float(kline_list[3]),
            close=float(kline_list[4]),
            volume=float(kline_list[5])
        )

    def to_dict(self) -> Dict[str, Any]:
        """
        Serialize candle to dictionary

        Returns:
            Dictionary with all candle data
        """
        return {
            'timestamp': self.timestamp,
            'open': self.open,
            'high': self.high,
            'low': self.low,
            'close': self.close,
            'volume': self.volume,
            'is_bullish': self.is_bullish
        }

    def __repr__(self) -> str:
        """String representation for debugging"""
        direction = "↑" if self.is_bullish else "↓"
        return (
            f"Candle({direction} O:{self.open:.2f} H:{self.high:.2f} "
            f"L:{self.low:.2f} C:{self.close:.2f} V:{self.volume:.2f})"
        )
