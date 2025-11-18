"""
Raw WebSocket Test - Direct Connection

Test Binance WebSocket without python-binance library
"""

import asyncio
import json
import websockets


async def test_raw_websocket():
    """
    Connect directly to Binance WebSocket
    """
    symbol = 'btcusdt'
    interval = '1h'
    url = f'wss://stream.binance.com:9443/ws/{symbol}@kline_{interval}'

    print(f"Connecting to: {url}")
    print()

    async with websockets.connect(url) as ws:
        print("✅ Connected!")
        print("=" * 80)
        print("Waiting for messages...")
        print("=" * 80)
        print()

        count = 0
        async for message in ws:
            count += 1

            # Parse JSON
            msg = json.loads(message)

            print(f"\n{'=' * 80}")
            print(f"MESSAGE #{count}")
            print(f"{'=' * 80}")

            # Print full message
            print("\nFULL MESSAGE:")
            print(json.dumps(msg, indent=2))

            # Check structure
            print("\nSTRUCTURE:")
            print(f"  Type: {type(msg)}")
            print(f"  Keys: {list(msg.keys())}")

            # Check for important keys
            checks = {
                'e': 'Event type',
                's': 'Symbol',
                'k': 'Kline data'
            }

            print("\nKEY CHECKS:")
            for key, description in checks.items():
                if key in msg:
                    print(f"  ✅ '{key}' ({description}): {msg.get(key) if key != 'k' else 'present'}")
                else:
                    print(f"  ❌ '{key}' ({description}): MISSING")

            # If has kline, show its structure
            if 'k' in msg:
                print("\nKLINE STRUCTURE:")
                kline = msg['k']
                print(f"  Keys: {list(kline.keys())}")
                print(f"  Open time: {kline.get('t')}")
                print(f"  Close time: {kline.get('T')}")
                print(f"  Open: {kline.get('o')}")
                print(f"  High: {kline.get('h')}")
                print(f"  Low: {kline.get('l')}")
                print(f"  Close: {kline.get('c')}")
                print(f"  Is closed: {kline.get('x')}")

            print()

            # Stop after 5 messages
            if count >= 5:
                print("=" * 80)
                print("Captured 5 messages. Analysis complete!")
                print("=" * 80)
                break


if __name__ == "__main__":
    print("""
╔══════════════════════════════════════════════════════════════════╗
║       Raw Binance WebSocket Message Inspector                   ║
║                                                                  ║
║  Direct connection to Binance WebSocket API                     ║
║  Shows actual message format without library abstraction        ║
╚══════════════════════════════════════════════════════════════════╝
    """)

    try:
        asyncio.run(test_raw_websocket())
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback

        traceback.print_exc()