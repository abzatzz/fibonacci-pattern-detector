"""
Fiba Tracker - Database Manager

Async database operations for MariaDB using SQLAlchemy.
"""

import time
from typing import List, Optional, Tuple
from urllib.parse import quote_plus
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import select, update, and_
from sqlalchemy.exc import SQLAlchemyError

from database.models import Base, FibaDBModel, TickerInfoDBModel
from models.fiba import Fiba
from models.ticker_info import TickerInfo
from models.enums import Direction, FibaStatus, ExitReason, BadPattern
from utils.logger import get_system_logger


class DBManager:
    """
    Async database manager for MariaDB

    Handles:
    - Fiba persistence (save, load, close)
    - Ticker info loading from main.ticker
    - Connection management
    """

    def __init__(
        self,
        host: str,
        port: int,
        user: str,
        password: str,
        database: str,
        pool_size: int = 20,
        pool_recycle: int = 3600,
        sql_echo: bool = False
    ):
        """
        Initialize database manager

        Args:
            host: Database host
            port: Database port
            user: Database user
            password: Database password (can contain special characters)
            database: Database name
            pool_size: Connection pool size
            pool_recycle: Recycle connections after N seconds
            sql_echo: Enable SQL query logging (default: False)
        """
        # URL-encode password to handle special characters (like @, &, ^, etc.)
        encoded_password = quote_plus(password)

        # Build connection string for aiomysql
        connection_string = (
            f"mysql+aiomysql://{user}:{encoded_password}@{host}:{port}/{database}"
            f"?charset=utf8mb4"
        )

        # Create async engine
        self.engine = create_async_engine(
            connection_string,
            pool_size=pool_size,
            pool_recycle=pool_recycle,
            echo=sql_echo  # SQL debugging from config
        )

        # Create session maker
        self.session_maker = async_sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False
        )

        self.logger = get_system_logger()
        self.logger.info(f"DBManager initialized: {host}:{port}/{database}")

    # =========================================================================
    # INITIALIZATION
    # =========================================================================

    async def init_db(self):
        """
        Create tables if they don't exist

        Creates:
        - fiba_tracker.fiba (if not exists)

        Note:
        - main.ticker table is managed externally and not created here
        - Uses CREATE TABLE IF NOT EXISTS (safe to run multiple times)
        """
        try:
            self.logger.info("Initializing database tables...")

            async with self.engine.begin() as conn:
                # Create all tables defined in Base.metadata
                await conn.run_sync(Base.metadata.create_all)

            # Log which tables were created/verified
            table_names = [table.name for table in Base.metadata.sorted_tables]
            self.logger.info(
                f"Database initialization complete. Tables verified/created: {', '.join(table_names)}"
            )

            # Check if tables actually exist by running a simple query
            await self._verify_tables()

        except SQLAlchemyError as e:
            self.logger.error(f"Failed to initialize database: {e}", exc_info=True)
            raise

    async def _verify_tables(self):
        """
        Verify that required tables exist and are accessible

        Raises:
            SQLAlchemyError: If tables don't exist or are not accessible
        """
        try:
            async with self.session_maker() as session:
                # Try to query fiba table (should be empty or have data)
                result = await session.execute(
                    select(FibaDBModel).limit(1)
                )
                result.scalar()

                self.logger.info("Table verification: fiba_tracker.fiba ✓")

                # Try to query ticker info table (external, should exist)
                try:
                    result = await session.execute(
                        select(TickerInfoDBModel).limit(1)
                    )
                    result.scalar()
                    self.logger.info("Table verification: main.ticker ✓")
                except SQLAlchemyError:
                    self.logger.warning(
                        "Table verification: main.ticker not accessible. "
                        "This table should be created externally."
                    )

        except SQLAlchemyError as e:
            self.logger.error(f"Table verification failed: {e}")
            raise

    async def close(self):
        """Close database connections"""
        await self.engine.dispose()
        self.logger.info("Database connections closed")

    # =========================================================================
    # FIBA OPERATIONS
    # =========================================================================

    async def save_fiba(self, fiba: Fiba):
        """
        Save or update fiba to database

        Only saves if fiba.status != FORMING.
        Uses INSERT ON DUPLICATE KEY UPDATE pattern.

        Args:
            fiba: Fiba to save

        Raises:
            ValueError: If fiba status is FORMING
            SQLAlchemyError: On database error
        """
        if fiba.status == FibaStatus.FORMING:
            raise ValueError(f"Cannot save FORMING fiba: {fiba.fiba_id}")

        try:
            async with self.session_maker() as session:
                # Convert Fiba to DB model
                db_fiba = self._fiba_to_db_model(fiba)

                # Merge (INSERT or UPDATE)
                await session.merge(db_fiba)
                await session.commit()

                self.logger.debug(f"Saved fiba: {fiba.fiba_id}")

        except SQLAlchemyError as e:
            self.logger.error(f"Failed to save fiba {fiba.fiba_id}: {e}", exc_info=True)
            raise

    async def load_fiba(self, fiba_id: str) -> Optional[Fiba]:
        """
        Load fiba by ID

        Args:
            fiba_id: Fiba ID

        Returns:
            Fiba if found, None otherwise
        """
        try:
            async with self.session_maker() as session:
                result = await session.execute(
                    select(FibaDBModel).where(FibaDBModel.fiba_id == fiba_id)
                )
                db_fiba = result.scalar_one_or_none()

                if db_fiba:
                    return self._db_model_to_fiba(db_fiba)
                return None

        except SQLAlchemyError as e:
            self.logger.error(f"Failed to load fiba {fiba_id}: {e}", exc_info=True)
            raise

    async def load_active_fibas(self, symbol: str) -> Tuple[Optional[Fiba], Optional[Fiba]]:
        """
        Load active LONG and SHORT fibas for symbol

        Returns fibas where end_time IS NULL (still open).

        Args:
            symbol: Trading pair

        Returns:
            Tuple of (long_fiba, short_fiba)
            Either or both can be None if not found.
        """
        try:
            async with self.session_maker() as session:
                # Query for LONG fiba
                long_result = await session.execute(
                    select(FibaDBModel).where(
                        and_(
                            FibaDBModel.symbol == symbol,
                            FibaDBModel.direction == Direction.LONG.value,
                            FibaDBModel.end_time.is_(None)
                        )
                    ).order_by(FibaDBModel.start_time.desc()).limit(1)
                )
                long_db_fiba = long_result.scalar_one_or_none()

                # Query for SHORT fiba
                short_result = await session.execute(
                    select(FibaDBModel).where(
                        and_(
                            FibaDBModel.symbol == symbol,
                            FibaDBModel.direction == Direction.SHORT.value,
                            FibaDBModel.end_time.is_(None)
                        )
                    ).order_by(FibaDBModel.start_time.desc()).limit(1)
                )
                short_db_fiba = short_result.scalar_one_or_none()

                # Convert to Fiba dataclasses
                long_fiba = self._db_model_to_fiba(long_db_fiba) if long_db_fiba else None
                short_fiba = self._db_model_to_fiba(short_db_fiba) if short_db_fiba else None

                return (long_fiba, short_fiba)

        except SQLAlchemyError as e:
            self.logger.error(f"Failed to load active fibas for {symbol}: {e}", exc_info=True)
            raise

    async def load_latest_fibas(self, symbol: str) -> Tuple[Optional[Fiba], Optional[Fiba]]:
        """
        Load latest fibas for symbol (open OR closed)

        Gets the most recent fiba for each direction based on start_time,
        regardless of whether it's still open or already closed.

        This is used for smart recovery to determine the correct starting point
        for fetching historical candles.

        Args:
            symbol: Trading pair (e.g., BTCUSDT)

        Returns:
            Tuple of (long_fiba, short_fiba)
            Either or both can be None if not found.

        Logic:
        - Queries for fiba with MAX(start_time) for each direction
        - Returns even if end_time is set (closed fiba)
        - Used to determine recovery strategy
        """
        try:
            async with self.session_maker() as session:
                # Query for latest LONG fiba (by start_time)
                long_result = await session.execute(
                    select(FibaDBModel).where(
                        and_(
                            FibaDBModel.symbol == symbol,
                            FibaDBModel.direction == Direction.LONG.value
                        )
                    ).order_by(FibaDBModel.start_time.desc()).limit(1)
                )
                long_db_fiba = long_result.scalar_one_or_none()

                # Query for latest SHORT fiba (by start_time)
                short_result = await session.execute(
                    select(FibaDBModel).where(
                        and_(
                            FibaDBModel.symbol == symbol,
                            FibaDBModel.direction == Direction.SHORT.value
                        )
                    ).order_by(FibaDBModel.start_time.desc()).limit(1)
                )
                short_db_fiba = short_result.scalar_one_or_none()

                # Convert to Fiba dataclasses
                long_fiba = self._db_model_to_fiba(long_db_fiba) if long_db_fiba else None
                short_fiba = self._db_model_to_fiba(short_db_fiba) if short_db_fiba else None

                if long_fiba:
                    status_str = "open" if long_fiba.end_time is None else "closed"
                    self.logger.debug(
                        f"{symbol}: Found latest LONG fiba ({status_str}): {long_fiba.fiba_id}"
                    )

                if short_fiba:
                    status_str = "open" if short_fiba.end_time is None else "closed"
                    self.logger.debug(
                        f"{symbol}: Found latest SHORT fiba ({status_str}): {short_fiba.fiba_id}"
                    )

                return (long_fiba, short_fiba)

        except SQLAlchemyError as e:
            self.logger.error(f"Failed to load latest fibas for {symbol}: {e}", exc_info=True)
            raise

    async def close_fiba(self, fiba_id: str, reason: ExitReason):
        """
        Close fiba (set end_time and exit_reason)

        Args:
            fiba_id: Fiba ID
            reason: Exit reason (FORCED, RESET, TIMEOUT)
        """
        try:
            current_time = int(time.time() * 1000)

            async with self.session_maker() as session:
                await session.execute(
                    update(FibaDBModel)
                    .where(FibaDBModel.fiba_id == fiba_id)
                    .values(
                        end_time=current_time,
                        exit_reason=reason.value,
                        updated_at=current_time
                    )
                )
                await session.commit()

                self.logger.debug(f"Closed fiba: {fiba_id} with reason: {reason.value}")

        except SQLAlchemyError as e:
            self.logger.error(f"Failed to close fiba {fiba_id}: {e}", exc_info=True)
            raise

    # =========================================================================
    # TICKER INFO OPERATIONS
    # =========================================================================

    async def get_all_ticker_infos(self) -> List[TickerInfo]:
        """
        Load all ticker info from main.ticker table

        This table is managed externally.
        Only loads tickers with status_id = 2 (trading/active).

        Returns:
            List of TickerInfo
        """
        try:
            async with self.session_maker() as session:
                result = await session.execute(
                    select(TickerInfoDBModel)
                    .where(TickerInfoDBModel.status_id == 2)  # Only trading tickers
                    .order_by(TickerInfoDBModel.name)
                )
                db_ticker_infos = result.scalars().all()

                ticker_infos = [
                    TickerInfo(
                        symbol=db_info.name,  # Map name column to symbol
                        price_precision=db_info.price_precision,
                        qty_precision=db_info.qty_precision
                    )
                    for db_info in db_ticker_infos
                ]

                self.logger.debug(f"Loaded {len(ticker_infos)} ticker infos from main.ticker (status_id=2)")
                return ticker_infos

        except SQLAlchemyError as e:
            self.logger.error(f"Failed to load ticker infos: {e}", exc_info=True)
            raise

    # =========================================================================
    # INTERNAL HELPERS
    # =========================================================================

    def _fiba_to_db_model(self, fiba: Fiba) -> FibaDBModel:
        """Convert Fiba dataclass to FibaDBModel"""
        return FibaDBModel(
            fiba_id=fiba.fiba_id,
            symbol=fiba.symbol,
            direction=fiba.direction.value,
            status=fiba.status.value,
            bad_pattern=fiba.bad_pattern.value,
            exit_reason=fiba.exit_reason.value if fiba.exit_reason else None,
            start_price=fiba.start_price,
            extremum_price=fiba.extremum_price,
            percentage=fiba.percentage,
            current_lvl=fiba.current_lvl,
            lowest_lvl=fiba.lowest_lvl,
            start_time=fiba.start_time,
            extremum_time=fiba.extremum_time,
            end_time=fiba.end_time,
            bars_count=fiba.bars_count,
            bars_since_extremum=fiba.bars_since_extremum,
            created_at=fiba.created_at,
            updated_at=fiba.updated_at
        )

    def _db_model_to_fiba(self, db_fiba: FibaDBModel) -> Fiba:
        """Convert FibaDBModel to Fiba dataclass"""
        return Fiba(
            fiba_id=db_fiba.fiba_id,
            symbol=db_fiba.symbol,
            direction=Direction(db_fiba.direction),
            status=FibaStatus(db_fiba.status),
            bad_pattern=BadPattern(db_fiba.bad_pattern) if db_fiba.bad_pattern else None,
            exit_reason=ExitReason(db_fiba.exit_reason) if db_fiba.exit_reason else None,
            start_price=db_fiba.start_price,
            extremum_price=db_fiba.extremum_price,
            percentage=db_fiba.percentage,
            current_lvl=db_fiba.current_lvl,
            lowest_lvl=db_fiba.lowest_lvl,
            start_time=db_fiba.start_time,
            extremum_time=db_fiba.extremum_time,
            end_time=db_fiba.end_time,
            bars_count=db_fiba.bars_count,
            bars_since_extremum=db_fiba.bars_since_extremum,
            created_at=db_fiba.created_at,
            updated_at=db_fiba.updated_at
        )
