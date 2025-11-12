"""
Unit Tests for DBManager

Tests database operations for MariaDB persistence.
Critical for data persistence, recovery, and system reliability.

Test Coverage:
- Initialization and connection
- save_fiba() - persist fibas
- load_fiba() - load by ID
- load_active_fibas() - load open fibas
- load_latest_fibas() - load latest (open or closed)
- close_fiba() - mark as closed
- Model conversions
- Error handling
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.exc import SQLAlchemyError

from database.db_manager import DBManager
from models.fiba import Fiba
from models.enums import Direction, FibaStatus, ExitReason, BadPattern


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def mock_engine():
    """Mock SQLAlchemy engine"""
    engine = AsyncMock()
    engine.dispose = AsyncMock()
    engine.begin = AsyncMock()
    return engine


@pytest.fixture
def mock_session():
    """Mock SQLAlchemy session"""
    session = AsyncMock()
    session.execute = AsyncMock()
    session.merge = AsyncMock()
    session.commit = AsyncMock()
    session.close = AsyncMock()
    return session


@pytest.fixture
def mock_session_maker(mock_session):
    """Mock session maker that returns mock session"""
    maker = MagicMock()
    maker.return_value.__aenter__ = AsyncMock(return_value=mock_session)
    maker.return_value.__aexit__ = AsyncMock(return_value=None)
    return maker


@pytest.fixture
def db_manager(mock_engine, mock_session_maker):
    """DBManager instance with mocked dependencies"""
    with patch('database.db_manager.create_async_engine', return_value=mock_engine):
        with patch('database.db_manager.async_sessionmaker', return_value=mock_session_maker):
            with patch('database.db_manager.get_system_logger', return_value=MagicMock()):
                manager = DBManager(
                    host="localhost",
                    port=3306,
                    user="test_user",
                    password="test_pass",
                    database="test_db"
                )
                return manager


@pytest.fixture
def sample_long_fiba(base_timestamp):
    """Sample LONG fiba (ACTIVE status)"""
    return Fiba(
        fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
        symbol="BTCUSDT",
        direction=Direction.LONG,
        status=FibaStatus.ACTIVE,
        start_price=45000.0,
        extremum_price=50000.0,
        start_time=base_timestamp,
        extremum_time=base_timestamp + 3600000,
        bars_count=10,
        percentage=11.11,
        end_time=None  # Open
    )


@pytest.fixture
def sample_short_fiba(base_timestamp):
    """Sample SHORT fiba (ACTIVE status)"""
    return Fiba(
        fiba_id=f"BTCUSDT_SHORT_{base_timestamp}",
        symbol="BTCUSDT",
        direction=Direction.SHORT,
        status=FibaStatus.ACTIVE,
        start_price=50000.0,
        extremum_price=45000.0,
        start_time=base_timestamp,
        extremum_time=base_timestamp + 3600000,
        bars_count=8,
        percentage=10.00,
        end_time=None  # Open
    )


# =============================================================================
# TEST INITIALIZATION
# =============================================================================

class TestDBManagerInitialization:
    """Test DBManager initialization"""

    def test_initializes_with_correct_config(self):
        """Should initialize with correct configuration"""
        with patch('database.db_manager.create_async_engine') as mock_create:
            with patch('database.db_manager.async_sessionmaker'):
                with patch('database.db_manager.get_system_logger', return_value=MagicMock()):
                    manager = DBManager(
                        host="localhost",
                        port=3306,
                        user="test_user",
                        password="test_pass",
                        database="test_db",
                        pool_size=20
                    )

                    # Should create engine with correct connection string
                    mock_create.assert_called_once()
                    connection_string = mock_create.call_args[0][0]

                    assert "mysql+aiomysql://" in connection_string
                    assert "test_user" in connection_string
                    assert "localhost:3306" in connection_string
                    assert "test_db" in connection_string

    def test_accepts_custom_pool_config(self):
        """Should accept custom pool configuration"""
        with patch('database.db_manager.create_async_engine') as mock_create:
            with patch('database.db_manager.async_sessionmaker'):
                with patch('database.db_manager.get_system_logger', return_value=MagicMock()):
                    manager = DBManager(
                        host="localhost",
                        port=3306,
                        user="user",
                        password="pass",
                        database="db",
                        pool_size=50,
                        pool_recycle=7200
                    )

                    # Verify pool config passed to engine
                    call_kwargs = mock_create.call_args[1]
                    assert call_kwargs['pool_size'] == 50
                    assert call_kwargs['pool_recycle'] == 7200


# =============================================================================
# TEST SAVE FIBA
# =============================================================================

class TestSaveFiba:
    """Test save_fiba() method"""

    @pytest.mark.asyncio
    async def test_saves_active_fiba(
        self,
        db_manager,
        mock_session,
        sample_long_fiba
    ):
        """Should save fiba with ACTIVE status"""
        await db_manager.save_fiba(sample_long_fiba)

        # Should merge (INSERT or UPDATE)
        mock_session.merge.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_saves_bad_fiba(
        self,
        db_manager,
        mock_session,
        base_timestamp
    ):
        """Should save fiba with BAD status"""
        bad_fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.BAD_BEGIN,
            start_price=45000.0,
            extremum_price=46000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bad_pattern=BadPattern.BAD_BEGIN
        )

        await db_manager.save_fiba(bad_fiba)

        # Should save
        mock_session.merge.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_rejects_forming_fiba(
        self,
        db_manager,
        base_timestamp
    ):
        """Should reject fiba with FORMING status"""
        forming_fiba = Fiba(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction=Direction.LONG,
            status=FibaStatus.FORMING,
            start_price=45000.0,
            extremum_price=46000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp
        )

        # Should raise ValueError
        with pytest.raises(ValueError, match="Cannot save FORMING fiba"):
            await db_manager.save_fiba(forming_fiba)

    @pytest.mark.asyncio
    async def test_handles_save_error(
        self,
        db_manager,
        mock_session,
        sample_long_fiba
    ):
        """Should handle database errors on save"""
        # Make save fail
        mock_session.merge.side_effect = SQLAlchemyError("Connection error")

        # Should raise
        with pytest.raises(SQLAlchemyError):
            await db_manager.save_fiba(sample_long_fiba)


# =============================================================================
# TEST LOAD FIBA
# =============================================================================

class TestLoadFiba:
    """Test load_fiba() method"""

    @pytest.mark.asyncio
    async def test_loads_existing_fiba(
        self,
        db_manager,
        mock_session,
        sample_long_fiba
    ):
        """Should load existing fiba by ID"""
        # Mock database response
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = MagicMock(
            fiba_id=sample_long_fiba.fiba_id,
            symbol="BTCUSDT",
            direction="long",  # lowercase!
            status="active",   # lowercase!
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=sample_long_fiba.start_time,
            extremum_time=sample_long_fiba.extremum_time,
            bars_count=10,
            percentage=11.11,
            end_time=None,
            exit_reason=None,
            bad_pattern=None
        )
        mock_session.execute.return_value = mock_result

        # Load fiba
        fiba = await db_manager.load_fiba(sample_long_fiba.fiba_id)

        # Should return Fiba object
        assert fiba is not None
        assert fiba.fiba_id == sample_long_fiba.fiba_id
        assert fiba.symbol == "BTCUSDT"
        assert fiba.direction == Direction.LONG

    @pytest.mark.asyncio
    async def test_returns_none_for_nonexistent_fiba(
        self,
        db_manager,
        mock_session
    ):
        """Should return None if fiba not found"""
        # Mock empty result
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        fiba = await db_manager.load_fiba("NONEXISTENT_ID")

        assert fiba is None


# =============================================================================
# TEST LOAD ACTIVE FIBAS
# =============================================================================

class TestLoadActiveFibas:
    """Test load_active_fibas() method"""

    @pytest.mark.asyncio
    async def test_loads_both_active_fibas(
        self,
        db_manager,
        mock_session,
        base_timestamp
    ):
        """Should load both LONG and SHORT active fibas"""
        # Mock two separate query results
        mock_long_result = MagicMock()
        mock_long_result.scalar_one_or_none.return_value = MagicMock(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction="long",  # lowercase!
            status="active",   # lowercase!
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=10,
            percentage=11.11,
            end_time=None,
            exit_reason=None,
            bad_pattern=None
        )

        mock_short_result = MagicMock()
        mock_short_result.scalar_one_or_none.return_value = MagicMock(
            fiba_id=f"BTCUSDT_SHORT_{base_timestamp}",
            symbol="BTCUSDT",
            direction="short",  # lowercase!
            status="active",    # lowercase!
            start_price=50000.0,
            extremum_price=45000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=8,
            percentage=10.00,
            end_time=None,
            exit_reason=None,
            bad_pattern=None
        )

        # Return different results for each call
        mock_session.execute.side_effect = [mock_long_result, mock_short_result]

        long_fiba, short_fiba = await db_manager.load_active_fibas("BTCUSDT")

        # Should return both
        assert long_fiba is not None
        assert short_fiba is not None
        assert long_fiba.direction == Direction.LONG
        assert short_fiba.direction == Direction.SHORT
        assert long_fiba.end_time is None
        assert short_fiba.end_time is None

    @pytest.mark.asyncio
    async def test_returns_none_for_missing_fibas(
        self,
        db_manager,
        mock_session
    ):
        """Should return (None, None) if no active fibas found"""
        # Mock empty results
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_session.execute.return_value = mock_result

        long_fiba, short_fiba = await db_manager.load_active_fibas("BTCUSDT")

        assert long_fiba is None
        assert short_fiba is None


# =============================================================================
# TEST LOAD LATEST FIBAS
# =============================================================================

class TestLoadLatestFibas:
    """Test load_latest_fibas() method"""

    @pytest.mark.asyncio
    async def test_loads_latest_fibas(
        self,
        db_manager,
        mock_session,
        base_timestamp
    ):
        """Should load latest fibas regardless of open/closed status"""
        # Mock results (one open, one closed)
        mock_long_result = MagicMock()
        mock_long_result.scalar_one_or_none.return_value = MagicMock(
            fiba_id=f"BTCUSDT_LONG_{base_timestamp}",
            symbol="BTCUSDT",
            direction="long",  # lowercase!
            status="active",   # lowercase!
            start_price=45000.0,
            extremum_price=50000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=10,
            percentage=11.11,
            end_time=None,  # Open
            exit_reason=None,
            bad_pattern=None
        )

        mock_short_result = MagicMock()
        mock_short_result.scalar_one_or_none.return_value = MagicMock(
            fiba_id=f"BTCUSDT_SHORT_{base_timestamp}",
            symbol="BTCUSDT",
            direction="short",     # lowercase!
            status="bad_begin",    # lowercase with underscore!
            start_price=50000.0,
            extremum_price=45000.0,
            start_time=base_timestamp,
            extremum_time=base_timestamp,
            bars_count=5,
            percentage=10.00,
            end_time=base_timestamp + 5 * 3600000,  # Closed!
            exit_reason="reset",   # lowercase!
            bad_pattern="bad_begin"  # lowercase with underscore!
        )

        mock_session.execute.side_effect = [mock_long_result, mock_short_result]

        long_fiba, short_fiba = await db_manager.load_latest_fibas("BTCUSDT")

        # Should return both (even though SHORT is closed)
        assert long_fiba is not None
        assert short_fiba is not None
        assert long_fiba.end_time is None  # Open
        assert short_fiba.end_time is not None  # Closed


# =============================================================================
# TEST CLOSE FIBA
# =============================================================================

class TestCloseFiba:
    """Test close_fiba() method"""

    @pytest.mark.asyncio
    async def test_closes_fiba_with_reason(
        self,
        db_manager,
        mock_session,
        sample_long_fiba
    ):
        """Should close fiba with specified reason"""
        await db_manager.close_fiba(
            fiba_id=sample_long_fiba.fiba_id,
            reason=ExitReason.TIMEOUT
        )

        # Should execute UPDATE query
        mock_session.execute.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_handles_close_error(
        self,
        db_manager,
        mock_session,
        sample_long_fiba
    ):
        """Should handle database errors on close"""
        mock_session.execute.side_effect = SQLAlchemyError("Connection error")

        with pytest.raises(SQLAlchemyError):
            await db_manager.close_fiba(
                fiba_id=sample_long_fiba.fiba_id,
                reason=ExitReason.FORCED
            )


# =============================================================================
# TEST CONNECTION MANAGEMENT
# =============================================================================

class TestConnectionManagement:
    """Test connection management"""

    @pytest.mark.asyncio
    async def test_closes_connections(self, db_manager, mock_engine):
        """Should close database connections"""
        await db_manager.close()

        # Should dispose engine
        mock_engine.dispose.assert_called_once()


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
