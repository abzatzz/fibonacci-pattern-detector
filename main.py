"""
Fiba Tracker - Entry Point

Main entry point for the application.
Loads configuration and starts the application.
"""

import asyncio
import sys

# Import configuration
try:
    import settings as config
except ImportError:
    print("ERROR: settings.py not found!")
    print("Please create settings.py based on settings.example.py")
    sys.exit(1)

from shared.application import Application


async def main():
    """
    Main entry point

    Flow:
    1. Create Application instance
    2. Start application
    3. Keep running until shutdown signal
    """
    # Create application
    app = Application(config)

    try:
        # Start application
        await app.start()

        # Keep running until stopped
        while app.running:
            await asyncio.sleep(1)

    except KeyboardInterrupt:
        # Ctrl+C pressed
        print("\nReceived KeyboardInterrupt, shutting down...")

    except Exception as e:
        print(f"Fatal error: {e}")
        import traceback
        traceback.print_exc()

    finally:
        # Ensure cleanup
        await app.stop()


if __name__ == "__main__":
    """
    Run application

    Usage:
        python main.py

    Requirements:
        - config.py must exist (copy from config.example.py)
        - Database must be accessible
        - All dependencies installed (see requirements.txt)
    """
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nShutdown complete")
    except Exception as e:
        print(f"Failed to start: {e}")
        sys.exit(1)
