"""
Fiba Tracker - Database Models

SQLAlchemy ORM models for MariaDB tables.

Tables created by DBManager.init_db():
- fiba_tracker.fibas (FibaDBModel) - Created automatically
  Stores all fibas with status != FORMING

External tables (NOT created by this app):
- main.ticker (TickerInfoDBModel) - Managed externally
  Read-only access to active trading tickers
"""

from sqlalchemy import Column, String, Float, Integer, BigInteger, Index
from sqlalchemy.ext.declarative import declarative_base


Base = declarative_base()


class FibaDBModel(Base):
    """
    SQLAlchemy model for fibas table (fiba_tracker.fibas)

    AUTO-CREATED on first run by DBManager.init_db()

    Stores all fibas with status != FORMING.
    Corresponds to models.fiba.Fiba dataclass.
    """
    __tablename__ = 'fibas'

    # =========================================================================
    # PRIMARY KEY
    # =========================================================================
    fiba_id = Column(String(64), primary_key=True)

    # =========================================================================
    # IDENTITY
    # =========================================================================
    symbol = Column(String(20), nullable=False)
    direction = Column(String(10), nullable=False)  # 'long' or 'short'
    status = Column(String(20), nullable=False)     # 'active', 'bad_begin', etc.
    bad_pattern = Column(String(20), nullable=False, default='none')  # Bad pattern marking
    exit_reason = Column(String(20), nullable=True)  # 'forced', 'reset', 'timeout'

    # =========================================================================
    # PRICES
    # =========================================================================
    start_price = Column(Float, nullable=False)
    extremum_price = Column(Float, nullable=False)
    percentage = Column(Float, nullable=False)
    current_lvl = Column(Integer, nullable=False, default=0)  # Current Fibonacci level
    lowest_lvl = Column(Integer, nullable=False, default=0)   # Deepest retracement level

    # =========================================================================
    # TIMESTAMPS (milliseconds)
    # =========================================================================
    start_time = Column(BigInteger, nullable=False)
    extremum_time = Column(BigInteger, nullable=False)
    end_time = Column(BigInteger, nullable=True)  # NULL if still active

    # =========================================================================
    # COUNTERS
    # =========================================================================
    bars_count = Column(Integer, nullable=False)
    bars_since_extremum = Column(Integer, nullable=False)

    # =========================================================================
    # METADATA
    # =========================================================================
    created_at = Column(BigInteger, nullable=False)
    updated_at = Column(BigInteger, nullable=False)

    # =========================================================================
    # INDEXES
    # =========================================================================
    __table_args__ = (
        # Query active fibas for a symbol
        Index('idx_symbol_direction', 'symbol', 'direction'),

        # Query fibas by symbol and status
        Index('idx_symbol_status', 'symbol', 'status'),

        # Query all active fibas
        Index('idx_status', 'status'),

        # Query fibas by time range
        Index('idx_start_time', 'start_time'),

        # Query open fibas (end_time IS NULL)
        Index('idx_end_time', 'end_time'),
    )

    def __repr__(self) -> str:
        """String representation for debugging"""
        return (
            f"<FibaDBModel(fiba_id='{self.fiba_id}', "
            f"symbol='{self.symbol}', "
            f"direction='{self.direction}', "
            f"status='{self.status}')>"
        )


class TickerInfoDBModel(Base):
    """
    SQLAlchemy model for main.ticker table (external, read-only)

    This table is managed externally.
    Application only reads from it.

    Only tickers with status_id = 2 (trading) are used.
    """
    __tablename__ = 'ticker'
    __table_args__ = {'schema': 'main'}  # External schema

    id = Column(Integer, primary_key=True)
    name = Column(String(20), nullable=False)  # Trading pair (BTCUSDT)
    price_precision = Column(Integer, nullable=False)
    qty_precision = Column(Integer, nullable=False)
    status_id = Column(Integer, nullable=False)  # 2 = trading

    # Other columns exist in table but are not used by this application

    def __repr__(self) -> str:
        """String representation for debugging"""
        return (
            f"<TickerInfoDBModel(name='{self.name}', "
            f"price_precision={self.price_precision}, "
            f"qty_precision={self.qty_precision}, "
            f"status_id={self.status_id})>"
        )
