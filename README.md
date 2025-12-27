# Fiba Tracker

Real-time Fibonacci retracement pattern detection and monitoring system for Binance USDT perpetual futures.

![Status](https://img.shields.io/badge/status-production-green)
![Python](https://img.shields.io/badge/python-3.11+-blue)
![License](https://img.shields.io/badge/license-MIT-blue)

---

## 🎯 Overview

Fiba Tracker monitors **538 USDT perpetual futures pairs** simultaneously on Binance, detecting Fibonacci retracement patterns on 1-hour timeframes and broadcasting real-time updates via WebSocket.

### Key Features

- ✅ **Real-time Pattern Detection**: LONG and SHORT Fibonacci structures
- ✅ **Massive Scale**: 538 trading pairs processed simultaneously
- ✅ **WebSocket Broadcasting**: Sub-100ms latency updates
- ✅ **REST API**: Full management and monitoring interface
- ✅ **Auto-Recovery**: Graceful handling of disconnects and errors
- ✅ **Auto-Sync**: Automatic detection of new/delisted tickers on Binance
- ✅ **Persistent Storage**: MariaDB with complete pattern history
- ✅ **Rate Limiting**: IP-based protection with dynamic whitelist
- ✅ **Production Ready**: Comprehensive logging, health checks, notifications

---

## 📊 System Metrics

| Metric | Value |
|--------|-------|
| **Tickers Monitored** | 538 pairs |
| **Timeframe** | 1 hour candles |
| **Update Latency** | <100ms |
| **Memory Usage** | ~1.2 GB |
| **CPU Usage (idle)** | 5-10% |
| **Database Writes** | 10-50/min |
| **WebSocket Capacity** | 100+ concurrent clients |

---

## 🏗️ Architecture

### Tech Stack

- **Python 3.11+** - Core application
- **MariaDB 10.6+** - Persistent storage
- **SQLAlchemy (async)** - Database ORM
- **python-binance** - Binance API integration
- **FastAPI** - REST API framework
- **websockets** - WebSocket server
- **asyncio** - Concurrent task management

### Architecture Pattern

**Actor Model** - Each ticker operates as an independent actor with its own WebSocket connection, state management, and pattern detection logic.

### Core Components

```
Application (Orchestrator)
├── Ticker Manager (538 Ticker Actors)
│   ├── Ticker Task (per ticker)
│   │   ├── WebSocket Stream (Binance)
│   │   ├── Fiba Updater (Pattern Detection)
│   │   └── Ticker Recoverer (State Recovery)
│   └── ...
├── Broadcast Manager (WebSocket Server)
├── REST API Service (FastAPI)
├── Health Checker (Monitoring)
├── Ticker Synchronizer (Auto-sync)
└── Telegram Notifier (Alerts)
```

---

## 🚀 Quick Start

### Prerequisites

- Python 3.11 or higher
- MariaDB 10.6 or higher
- Binance API keys (optional - public data only)
- Linux server (Ubuntu 20.04+ recommended)

### Installation

1. **Clone repository**:
```bash
git clone https://github.com/abzatzz/fibonacci-pattern-detector.git
cd fiba-tracker
```

2. **Create virtual environment**:
```bash
python3 -m venv .venv
source .venv/bin/activate
```

3. **Install dependencies**:
```bash
pip install -r requirements.txt
```

4. **Configure application**:
```bash
cp settings.example.py settings.py
nano settings.py  # Edit with your settings
```

5. **Setup database**:
```sql
CREATE DATABASE fiba_tracker;
-- Tables will be created automatically on first run
```

6. **Run application**:
```bash
python main.py
```

---

## ⚙️ Configuration

### Main Settings (`settings.py`)

```python
# Binance API (optional - only for private endpoints)
BINANCE_API_KEY = "your_api_key"
BINANCE_API_SECRET = "your_api_secret"
BINANCE_TESTNET = False

# Database
DB_HOST = "localhost"
DB_PORT = 3306
DB_USER = "root"
DB_PASSWORD = "your_password"
DB_NAME = "fiba_tracker"

# WebSocket & REST API
WEBSOCKET_HOST = "0.0.0.0"
WEBSOCKET_PORT = 8765
REST_API_HOST = "0.0.0.0"
REST_API_PORT = 8000

# Rate Limiting & Security
RATE_LIMITING_ENABLED = True
WHITELIST_FILE = "whitelist.txt"
ADMIN_API_KEY = "your_admin_key"

# Logging
LOG_LEVEL = "INFO"
DETAILED_CANDLE_LOGGING = False  # WARNING: Huge logs if True
```

### Fibonacci Detection Parameters

```python
# Pattern detection
MIN_PERCENTAGE_FOR_ACTIVE = 10.0    # 10% minimum move
MIN_BARS_FOR_ACTIVE = 2             # Minimum candles
FORMING_LEVEL = 500                 # 50% level
MAX_BARS_IN_FIBA = 300              # Timeout threshold
MAX_BARS_SINCE_EXTREMUM = 200      # Consolidation threshold

# Bad pattern filters
BAD_BEGIN_MULTIPLIER = 2.0          # Filter spike starts
BAD_PUMP_MULTIPLIER = 2.5           # Filter pump candles
```

---

## 📡 WebSocket API

### Connection

```javascript
const ws = new WebSocket('ws://localhost:8765');

ws.onmessage = (event) => {
  const msg = JSON.parse(event.data);
  
  switch(msg.type) {
    case 'snapshot':
      // Initial state of all tickers (on connect)
      console.log(`Received ${msg.tickers.length} tickers`);
      break;
      
    case 'ticker_update':
      // Real-time update
      console.log(`${msg.symbol}: LONG ${msg.long_fiba.percentage}%`);
      break;
      
    case 'ticker_status':
      // Status change (recovering, streaming, etc.)
      console.log(`${msg.symbol}: ${msg.status}`);
      break;
  }
};
```

### Message Types

**Snapshot** (on connect):
```json
{
  "type": "snapshot",
  "tickers": [
    {
      "type": "ticker_update",
      "symbol": "BTCUSDT",
      "status": "streaming",
      "timestamp": 1699123456789,
      "long_fiba": {
        "status": "active",
        "percentage": 65.5,
        "current_lvl": 655,
        "start_price": 34500.00,
        "extremum_price": 36800.00,
        "bars_count": 5
      },
      "short_fiba": { /* same structure */ }
    }
  ]
}
```

**Ticker Update** (real-time):
```json
{
  "type": "ticker_update",
  "symbol": "BTCUSDT",
  "status": "streaming",
  "timestamp": 1699123456789,
  "long_fiba": { /* fiba data */ },
  "short_fiba": { /* fiba data */ }
}
```

---

## 🔌 REST API

### Base URL
```
http://localhost:8000/api
```

### Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | System health status |
| GET | `/tickers` | List all tickers |
| GET | `/tickers/{symbol}` | Get ticker state |
| POST | `/tickers/{symbol}/reset` | Reset fiba pattern |
| GET | `/statistics` | System statistics |
| GET | `/version` | API version info |

### Admin Endpoints (Protected)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/admin/whitelist/add` | Add IP to whitelist |
| POST | `/admin/whitelist/remove` | Remove IP from whitelist |
| GET | `/admin/whitelist` | Get current whitelist |

### Examples

**Get Health**:
```bash
curl http://localhost:8000/api/health
```

**Get Ticker State**:
```bash
curl http://localhost:8000/api/tickers/BTCUSDT
```

**Add IP to Whitelist**:
```bash
curl -X POST "http://localhost:8000/api/admin/whitelist/add?ip=192.168.1.100&admin_key=YOUR_KEY"
```

**Interactive API Docs**: `http://localhost:8000/docs`

---

## 🔒 Security

### Rate Limiting

- **WebSocket**: 100 connections/minute per IP
- **REST API**: 200 requests/minute per IP
- Token bucket algorithm with automatic cleanup

### IP Whitelist

**File-based** (`whitelist.txt`):
```
# Comments start with #
127.0.0.1
192.168.1.100
```

**Features**:
- ✅ Read on EVERY connection (instant updates!)
- ✅ No restart needed
- ✅ API for dynamic management
- ✅ Shared between WebSocket and REST API

**Manage via API**:
```bash
# Add IP
curl -X POST "http://localhost:8000/api/admin/whitelist/add?ip=1.2.3.4&admin_key=KEY"

# Remove IP
curl -X POST "http://localhost:8000/api/admin/whitelist/remove?ip=1.2.3.4&admin_key=KEY"
```

**Manage via file** (instant update):
```bash
echo "1.2.3.4" >> whitelist.txt
```

---

## 📊 Monitoring

### Health Check

```bash
curl http://localhost:8000/api/health
```

**Response**:
```json
{
  "status": "healthy",
  "uptime_seconds": 3600,
  "tickers": {
    "total": 538,
    "streaming": 536,
    "recovering": 2
  },
  "database": {
    "connected": true
  },
  "websocket": {
    "active_connections": 3
  }
}
```

### Logs

**Structure**:
```
logs/
└── 2025-12-18_10-30-00/
    ├── system/
    │   └── app.log          # System logs
    └── tickers/
        ├── BTCUSDT/
        │   └── ticker.log   # Per-ticker logs
        └── ...
```

**View Logs**:
```bash
# System logs
tail -f logs/*/system/app.log

# Specific ticker
tail -f logs/*/tickers/BTCUSDT/ticker.log
```

### Telegram Notifications

```python
# Configure in settings.py
TELEGRAM_ENABLED = True
TELEGRAM_BOT_TOKEN = "your_bot_token"
TELEGRAM_CHAT_ID = "your_chat_id"
```

**Automatic notifications for**:
- Application startup/shutdown
- Ticker errors
- Critical failures

---

## 🔧 Production Deployment

### With systemd

Create `/etc/systemd/system/fiba-tracker.service`:
```ini
[Unit]
Description=Fiba Tracker
After=network.target mariadb.service

[Service]
Type=simple
User=root
WorkingDirectory=/path/to/fiba-tracker
ExecStart=/path/to/fiba-tracker/.venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**Start**:
```bash
systemctl enable fiba-tracker
systemctl start fiba-tracker
systemctl status fiba-tracker
```

### With screen

```bash
screen -S fiba_tracker
cd /path/to/fiba-tracker
python main.py

# Detach: Ctrl+A, D
# Reattach: screen -r fiba_tracker
```

---

## 📈 Performance

### Resource Usage

- **Memory**: ~1.2 GB (538 tickers)
- **CPU (idle)**: 5-10%
- **CPU (active)**: 30-50%
- **Disk**: ~500 MB/day logs (with rotation)

### Optimization Tips

1. **Reduce log size**:
   ```python
   DETAILED_CANDLE_LOGGING = False  # Reduces logs by 10x
   LOG_LEVEL = "WARNING"            # Only errors/warnings
   ```

2. **Increase startup speed**:
   ```python
   TICKER_STARTUP_INTERVAL = 0.5  # Faster startup (but watch Binance limits)
   ```

3. **Database optimization**:
   ```python
   DB_POOL_SIZE = 30  # More connections for parallel operations
   ```

---

## 📚 Documentation

- **[ARCHITECTURE.md](ARCHITECTURE.md)** - Complete technical documentation
- **[API_README.md](API_README.md)** - Detailed API reference for web interface development
- **[API Docs](http://localhost:8000/docs)** - Interactive Swagger documentation

---

## 🐛 Troubleshooting

### Common Issues

**WebSocket timeout errors**:
- Ensure using async context manager properly
- Check Binance API connectivity

**Large log files**:
- Set `DETAILED_CANDLE_LOGGING = False`
- Implement log rotation

**Rate limit errors**:
- Increase `TICKER_STARTUP_INTERVAL`
- Check Binance API limits

**High memory usage**:
- Normal for 538 tickers
- Monitor with `htop` or health endpoint

---

## 🤝 Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## 💬 Support

- **Issues**: [GitHub Issues](https://github.com/abzatzz/fibonacci-pattern-detector/issues)
- **Documentation**: See [ARCHITECTURE.md](ARCHITECTURE.md)
- **API Reference**: See [API_README.md](API_README.md)

---

## 🙏 Acknowledgments

- **Binance** for providing excellent API and WebSocket infrastructure
- **python-binance** library for robust Binance API integration
- **FastAPI** for modern REST API framework

## 📞 Contact

**Vadim Dolghin** — Python Backend Developer

- GitHub: [@abzatzz](https://github.com/abzatzz)
- LinkedIn: [vadim-dolghin](https://linkedin.com/in/vadim-dolghin)
- Telegram: [@Abzatzz](https://t.me/Abzatzz)
- Email: vadim.dolghin.dev@gmail.com

Open for freelance projects and contract work.