"""
Fiba Tracker - Ticker Info Model

Represents static ticker information loaded from main.ticker table.
This data is managed externally and read-only for this application.
"""

from dataclasses import dataclass
from typing import Dict, Any


@dataclass
class TickerInfo:
    """
    Static ticker information (from main.ticker table)

    This data is loaded from external database table and used for:
    - Price/quantity formatting
    - Display precision
    """
    symbol: str  # Trading pair (e.g., BTCUSDT)
    price_precision: int  # Decimal places for price (2 = 0.01)
    qty_precision: int  # Decimal places for quantity (3 = 0.001)

    def round_price(self, price: float) -> float:
        """
        Round price to correct precision

        Args:
            price: Price to round

        Returns:
            Rounded price as float

        Example:
            ticker_info.price_precision = 2
            round_price(34567.891234) -> 34567.89
        """
        return round(price, self.price_precision)

    def round_qty(self, quantity: float) -> float:
        """
        Round quantity to correct precision

        Args:
            quantity: Quantity to round

        Returns:
            Rounded quantity as float

        Example:
            ticker_info.qty_precision = 3
            round_qty(1.23456789) -> 1.235
        """
        return round(quantity, self.qty_precision)

    @classmethod
    def from_db_row(cls, row: Dict[str, Any]) -> 'TickerInfo':
        """
        Create TickerInfo from database row

        Args:
            row: Dictionary with database columns
                {
                    'symbol': 'BTCUSDT',
                    'price_precision': 2,
                    'qty_precision': 3
                }

        Returns:
            TickerInfo instance
        """
        return cls(
            symbol=row['symbol'],
            price_precision=int(row['price_precision']),
            qty_precision=int(row['qty_precision'])
        )

    def to_dict(self) -> Dict[str, Any]:
        """
        Serialize to dictionary

        Returns:
            Dictionary with all ticker info
        """
        return {
            'symbol': self.symbol,
            'price_precision': self.price_precision,
            'qty_precision': self.qty_precision
        }

    def __repr__(self) -> str:
        """String representation for debugging"""
        return (
            f"TickerInfo({self.symbol} "
            f"price_prec={self.price_precision} "
            f"qty_prec={self.qty_precision})"
        )
