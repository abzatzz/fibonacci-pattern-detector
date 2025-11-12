# Fiba Tracker - Web Dashboard

Real-time web dashboard for monitoring Fibonacci retracement patterns across cryptocurrency tickers.

---

## 📊 Features

### Real-time Updates
- **WebSocket Connection**: Live data stream from Fiba Tracker backend
- **Auto-reconnect**: Automatically reconnects on connection loss
- **Instant Updates**: See fiba changes as they happen

### Ticker Display
- **Compact View**: Main row shows symbol + LONG/SHORT summaries
- **Expandable Details**: Click any ticker to see full fiba details
- **Status Badges**: Color-coded status indicators (FORMING, ACTIVE, BAD_BEGIN, etc.)
- **Search**: Filter tickers by symbol

### Data Visualization
- **LONG Position**: Green-themed, bullish patterns
- **SHORT Position**: Red-themed, bearish patterns
- **Percentage Display**: Shows move percentage with color coding
- **Time Information**: Start time, extremum time, bars count
- **Detailed Metrics**: All fiba fields available in expanded view

---

## 🚀 Quick Start

### 1. Start Fiba Tracker Backend
```bash
cd NewFiba
python main.py
```

Backend will start WebSocket server on `ws://localhost:8765`

### 2. Open Dashboard
```bash
cd web
# Option A: Python HTTP server
python -m http.server 8080

# Option B: Open directly in browser (if CORS allows)
# Open index.html in your browser
```

### 3. Access Dashboard
Open browser: `http://localhost:8080`

---

## 📁 Files

```
web/
├── index.html      # Main HTML structure
├── styles.css      # Modern dark theme styling
├── app.js          # WebSocket client & UI logic
└── README.md       # This file
```

---

## 🎨 UI Components

### Header
- **Connection Status**: Shows WebSocket connection state
- **Ticker Count**: Number of active tickers

### Controls
- **Expand All**: Open all ticker details
- **Collapse All**: Close all ticker details
- **Search**: Filter by symbol (e.g., "BTC", "ETH")

### Ticker Card (Main Row)
```
┌─────────────────────────────────────────────────────────────┐
│ 📊 BTCUSDT  │  LONG: ACTIVE 12.5% 14:32 25 bars  │  SHORT:│▶│
└─────────────────────────────────────────────────────────────┘
```

### Ticker Card (Expanded)
```
┌─────────────────────────────────────────────────────────────┐
│ 📊 BTCUSDT  │  LONG: ACTIVE 12.5% 14:32 25 bars  │  SHORT:│▼│
├─────────────────────────────────────────────────────────────┤
│ LONG Position Details         │ SHORT Position Details      │
│ • Fiba ID                     │ • Fiba ID                   │
│ • Status                      │ • Status                    │
│ • Prices                      │ • Prices                    │
│ • Levels                      │ • Levels                    │
│ • Time information            │ • Time information          │
│ • Bad pattern                 │ • Bad pattern               │
└─────────────────────────────────────────────────────────────┘
```

---

## 🔌 WebSocket Messages

### Message Format

**ticker_update** (main data):
```json
{
  "type": "ticker_update",
  "symbol": "BTCUSDT",
  "status": "streaming",
  "timestamp": 1699123200000,
  "long_fiba": {
    "fiba_id": "BTCUSDT_LONG_1699123000000",
    "symbol": "BTCUSDT",
    "direction": "long",
    "status": "active",
    "bad_pattern": "none",
    "start_price": 45000.0,
    "extremum_price": 48000.0,
    "percentage": 6.67,
    "current_lvl": 382,
    "lowest_lvl": 500,
    "start_time": 1699120000000,
    "extremum_time": 1699122000000,
    "bars_count": 15,
    "bars_since_extremum": 5
  },
  "short_fiba": { ... }
}
```

**ticker_status** (lifecycle events):
```json
{
  "type": "ticker_status",
  "symbol": "BTCUSDT",
  "status": "recovering",
  "message": "Loading historical data..."
}
```

**system** (system events):
```json
{
  "type": "system",
  "event": "startup",
  "details": {}
}
```

---

## 🎨 Status Colors

| Status | Color | Meaning |
|--------|-------|---------|
| **FORMING** | 🔵 Blue | New fiba starting |
| **ACTIVE** | 🟢 Green | Valid fiba in progress |
| **BAD_BEGIN** | 🟠 Orange | Invalid start detected |
| **BAD_PUMP** | 🔴 Red | Pump candle detected |
| **TIMEOUT** | ⚪ Gray | Fiba too old, closed |

---

## ⚙️ Configuration

### Change WebSocket URL

Edit `app.js`:
```javascript
const WS_URL = 'ws://your-host:your-port';
```

### Change Reconnect Interval

Edit `app.js`:
```javascript
const RECONNECT_INTERVAL = 5000; // 5 seconds
```

---

## 🔍 Debugging

### Check WebSocket Connection

Open browser console (F12):
```javascript
// Check connection state
fibaTracker.state.connected

// View all tickers
fibaTracker.state.tickers

// Manually reconnect
fibaTracker.connectWebSocket()
```

### Common Issues

**"WebSocket connection failed"**
- Check Fiba Tracker backend is running
- Verify WebSocket port (default: 8765)
- Check firewall settings

**"No tickers appearing"**
- Wait for tickers to initialize (may take 1-2 minutes)
- Check backend logs for errors
- Verify tickers are in `main.ticker` database table

**"Styles not loading"**
- Ensure all files (html, css, js) are in same directory
- Check browser console for 404 errors
- Try hard refresh (Ctrl+Shift+R)

---

## 📱 Responsive Design

Dashboard adapts to different screen sizes:
- **Desktop** (>1024px): Full grid layout
- **Tablet** (768-1024px): Simplified grid
- **Mobile** (<768px): Single column, stacked layout

---

## 🎯 Future Enhancements

Potential additions:
- [ ] Charts/graphs for price movement
- [ ] Historical fiba viewer
- [ ] Filters by status, percentage, time
- [ ] Export data to CSV
- [ ] Alert notifications
- [ ] Dark/Light theme toggle
- [ ] Performance metrics graphs

---

## 🤝 Contributing

To add features:
1. Edit `index.html` for structure
2. Edit `styles.css` for styling
3. Edit `app.js` for logic

---

## 📄 License

Same as Fiba Tracker main project.

---

**Happy Monitoring! 📊🚀**