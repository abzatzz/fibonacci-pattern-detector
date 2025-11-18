"""
Test Futures Klines WebSocket Format

Check what python-binance futures_klines() returns
"""

import asyncio
from binance import AsyncClient, BinanceSocketManager
import json

async def test_futures_klines():
    """Test futures klines WebSocket"""
    print("Creating Binance client...")
    client = await AsyncClient.create()

    print("Creating socket manager...")
    bsm = BinanceSocketManager(client)

    symbol = 'BTCUSDT'
    interval = '1h'

    print(f"\nConnecting to FUTURES klines for {symbol}...")

    # Use futures_kline_socket (like in your code)
    ts = bsm.futures_kline_socket(symbol=symbol, interval=interval)

    # Start the socket
    await ts.__aenter__()

    print(f"✅ Connected!")
    print("=" * 80)
    print("Waiting for messages...")
    print("=" * 80)
    print()

    try:
        count = 0
        while count < 5:
            # Receive message
            msg = await ts.recv()
            count += 1

            print(f"\n{'=' * 80}")
            print(f"MESSAGE #{count}")
            print(f"{'=' * 80}")

            # Print full message
            print("\nFULL MESSAGE:")
            print(json.dumps(msg, indent=2))

            # Check structure
            print("\nSTRUCTURE:")
            print(f"  Type: {type(msg)}")

            if isinstance(msg, dict):
                print(f"  Top-level keys: {list(msg.keys())}")

                # Check for 'k' key at top level
                if 'k' in msg:
                    print(f"  ✅ Has 'k' key at TOP LEVEL")
                    print(f"  Kline keys: {list(msg['k'].keys())}")

                # Check for 'data' key (common wrapper)
                if 'data' in msg:
                    print(f"  ⚠️  Has 'data' wrapper!")
                    data = msg['data']
                    print(f"  Data type: {type(data)}")
                    if isinstance(data, dict):
                        print(f"  Data keys: {list(data.keys())}")
                        if 'k' in data:
                            print(f"  ✅ 'k' is inside 'data'!")
                            print(f"  Kline keys: {list(data['k'].keys())}")

                # Check for 'stream' key
                if 'stream' in msg:
                    print(f"  Stream name: {msg['stream']}")

                # Check event type
                if 'e' in msg:
                    print(f"  Event type: {msg['e']}")
                elif 'data' in msg and isinstance(msg['data'], dict) and 'e' in msg['data']:
                    print(f"  Event type (in data): {msg['data']['e']}")

            print()

        print("=" * 80)
        print("Captured 5 messages. Done!")
        print("=" * 80)

    finally:
        # Clean exit
        await ts.__aexit__(None, None, None)
        await client.close_connection()

    print("\n✅ Test complete!")

if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════════════╗
║          Binance FUTURES Klines Format Test                      ║
║                                                                  ║
║  Testing python-binance futures_kline_socket()                  ║
║  This is what your code actually uses!                          ║
╚══════════════════════════════════════════════════════════════════╝
    """)

    asyncio.run(test_futures_klines())