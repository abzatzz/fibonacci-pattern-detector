# Fiba Tracker

Real-time Fibonacci retracement level tracking system for Binance USDT perpetual futures.

## Overview

Fiba Tracker monitors ~600 trading pairs simultaneously, detecting Fibonacci structures on 1-hour timeframes and broadcasting updates via WebSocket.

### Features

- ✅ Real-time Fibonacci detection (LONG and SHORT directions)
- ✅ Simultaneous processing of 600+ trading pairs  
- ✅ WebSocket broadcast (updates every 1 second)
- ✅ REST API for management and monitoring
- ✅ Automatic recovery after disconnects
- ✅ Auto-synchronization with Binance (new/delisted tickers)
- ✅ Persistent storage (MariaDB)

## Tech Stack

- **Python 3.11+**
- **MariaDB** - persistence
- **SQLAlchemy** - ORM (async)
- **python-binance** - Binance API
- **FastAPI** - REST API
- **Socket.IO** - WebSocket broadcasting
- **asyncio** - concurrency

## Quick Start

### Prerequisites

- Python 3.11+
- MariaDB 10.6+
- Binance API keys

### Installation

1. Clone repository:
```bash
git clone https://github.com/yourusername/fiba-tracker.git
cd fiba-tracker
```

2. Create virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Configure application:
```bash
cp config/config.example.py config/config.py
# Edit config/config.py with your settings
```

5. Setup database:
```bash
# Start MariaDB via Docker
docker-compose up -d
```

6. Run application:
```bash
python main.py
```

## Documentation

- [Architecture Documentation](ARCHITECTURE.md) - Complete technical specification
- API Documentation - Available after starting the server at `/docs`

## Development Status

🚧 **In Development** - Phase 1 (Foundation)

See [ARCHITECTURE.md](ARCHITECTURE.md) for implementation plan.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Support

- Issues: [GitHub Issues](https://github.com/yourusername/fiba-tracker/issues)
- Documentation: [ARCHITECTURE.md](ARCHITECTURE.md)