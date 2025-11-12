"""
Test database connection (async version - FIXED)
"""
import asyncio
from urllib.parse import quote_plus
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text  # <-- ДОБАВИЛИ!

DB_HOST = "51.91.27.194"
DB_PORT = 1871
DB_USER = "remote"
DB_PASSWORD = "nDD@&HcsEdJ^oLRMlK"
DB_NAME = "fiba_tracker"

async def test_connection():
    print("Testing async database connection...")
    print(f"Host: {DB_HOST}:{DB_PORT}")
    print(f"User: {DB_USER}")
    print(f"Database: {DB_NAME}")
    print()

    # URL-encode password
    encoded_password = quote_plus(DB_PASSWORD)

    # Create connection string
    connection_string = (
        f"mysql+aiomysql://{DB_USER}:{encoded_password}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )

    try:
        # Create engine
        engine = create_async_engine(
            connection_string,
            pool_size=5,
            pool_recycle=3600,
            echo=False
        )

        print("✅ Engine created")

        # Test connection
        async with engine.connect() as conn:
            # Use text() wrapper for raw SQL
            result = await conn.execute(text("SELECT VERSION()"))
            version = result.scalar()
            print(f"✅ Connected! Database version: {version}")

            result = await conn.execute(text("SHOW TABLES"))
            tables = result.fetchall()
            print(f"✅ Tables count: {len(tables)}")
            if tables:
                print("Tables:")
                for table in tables:
                    print(f"  - {table[0]}")

        await engine.dispose()
        print()
        print("✅ DATABASE CONNECTION TEST PASSED!")
        print()
        print("🎉 Your database is accessible and working!")

    except Exception as e:
        print(f"❌ Test FAILED: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_connection())
