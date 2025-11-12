# Web Dashboard - Visual Examples

## 📸 Layout Examples

### Main View (Collapsed)

```
╔══════════════════════════════════════════════════════════════════════════════╗
║  🚀 Fiba Tracker - Live Dashboard          [Connected] [3 Tickers]          ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  [Expand All] [Collapse All]  [Search: _______________]                     ║
╠══════════════════════════════════════════════════════════════════════════════╣
║ ┌──────────────────────────────────────────────────────────────────────┐   ║
║ │ 📊 BTCUSDT                                                          ▶│   ║
║ │                                                                       │   ║
║ │  LONG                          SHORT                                 │   ║
║ │  [ACTIVE] 12.45%               [FORMING] 0.00%                       │   ║
║ │  14:32  •  25 bars             14:45  •  0 bars                      │   ║
║ └──────────────────────────────────────────────────────────────────────┘   ║
║                                                                               ║
║ ┌──────────────────────────────────────────────────────────────────────┐   ║
║ │ 📊 ETHUSDT                                                          ▶│   ║
║ │                                                                       │   ║
║ │  LONG                          SHORT                                 │   ║
║ │  [FORMING] 0.00%               [ACTIVE] -8.23%                       │   ║
║ │  14:50  •  2 bars              14:30  •  18 bars                     │   ║
║ └──────────────────────────────────────────────────────────────────────┘   ║
║                                                                               ║
║ ┌──────────────────────────────────────────────────────────────────────┐   ║
║ │ 📊 BNBUSDT                                                          ▶│   ║
║ │                                                                       │   ║
║ │  LONG                          SHORT                                 │   ║
║ │  [BAD_BEGIN] 5.67%             [TIMEOUT] 15.34%                      │   ║
║ │  13:15  •  45 bars             12:00  •  200 bars                    │   ║
║ └──────────────────────────────────────────────────────────────────────┘   ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  Last Update: 14:52:30                        Messages Received: 1,234       ║
╚══════════════════════════════════════════════════════════════════════════════╝
```

---

### Expanded View (Single Ticker)

```
╔══════════════════════════════════════════════════════════════════════════════╗
║ ┌──────────────────────────────────────────────────────────────────────┐   ║
║ │ 📊 BTCUSDT                                                          ▼│   ║
║ │                                                                       │   ║
║ │  LONG                          SHORT                                 │   ║
║ │  [ACTIVE] 12.45%               [FORMING] 0.00%                       │   ║
║ │  14:32  •  25 bars             14:45  •  0 bars                      │   ║
║ ├───────────────────────────────────────────────────────────────────────┤   ║
║ │ ┌─────────────────────────────┐ ┌─────────────────────────────────┐ │   ║
║ │ │ LONG POSITION               │ │ SHORT POSITION                  │ │   ║
║ │ ├─────────────────────────────┤ ├─────────────────────────────────┤ │   ║
║ │ │                             │ │                                 │ │   ║
║ │ │ Fiba ID                     │ │ Fiba ID                         │ │   ║
║ │ │ BTCUSDT_LONG_1699123000000  │ │ BTCUSDT_SHORT_1699124500000     │ │   ║
║ │ │                             │ │                                 │ │   ║
║ │ │ Status: [ACTIVE]            │ │ Status: [FORMING]               │ │   ║
║ │ │                             │ │                                 │ │   ║
║ │ │ Start Price: 45,000.00      │ │ Start Price: 47,500.00          │ │   ║
║ │ │ Extremum Price: 48,000.00   │ │ Extremum Price: 47,500.00       │ │   ║
║ │ │                             │ │                                 │ │   ║
║ │ │ Percentage: 12.45%          │ │ Percentage: 0.00%               │ │   ║
║ │ │ Current Level: 382          │ │ Current Level: 0                │ │   ║
║ │ │ Lowest Level: 500           │ │ Lowest Level: 0                 │ │   ║
║ │ │                             │ │                                 │ │   ║
║ │ │ Bars Count: 25              │ │ Bars Count: 0                   │ │   ║
║ │ │ Bars Since Extremum: 5      │ │ Bars Since Extremum: 0          │ │   ║
║ │ │                             │ │                                 │ │   ║
║ │ │ Start Time:                 │ │ Start Time:                     │ │   ║
║ │ │ Nov 5, 14:32:00             │ │ Nov 5, 14:45:00                 │ │   ║
║ │ │                             │ │                                 │ │   ║
║ │ │ Extremum Time:              │ │ Extremum Time:                  │ │   ║
║ │ │ Nov 5, 14:40:00             │ │ Nov 5, 14:45:00                 │ │   ║
║ │ │                             │ │                                 │ │   ║
║ │ │ Bad Pattern: none           │ │ Bad Pattern: none               │ │   ║
║ │ │                             │ │                                 │ │   ║
║ │ └─────────────────────────────┘ └─────────────────────────────────┘ │   ║
║ └───────────────────────────────────────────────────────────────────────┘   ║
╚══════════════════════════════════════════════════════════════════════════════╝
```

---

## 🎨 Color Scheme

### Status Badges

**FORMING** (Blue):
```
┌─────────────┐
│  FORMING    │ 🔵 Blue (#4299e1)
└─────────────┘
New fiba starting, less than 5 bars
```

**ACTIVE** (Green):
```
┌─────────────┐
│   ACTIVE    │ 🟢 Green (#48bb78)
└─────────────┘
Valid fiba, percentage >= 10%, bars >= 5
```

**BAD_BEGIN** (Orange):
```
┌─────────────┐
│ BAD_BEGIN   │ 🟠 Orange (#ed8936)
└─────────────┘
First candle too aggressive
```

**BAD_PUMP** (Red):
```
┌─────────────┐
│  BAD_PUMP   │ 🔴 Red (#f56565)
└─────────────┘
Single candle pump detected
```

**TIMEOUT** (Gray):
```
┌─────────────┐
│  TIMEOUT    │ ⚪ Gray (#718096)
└─────────────┘
Fiba too old, closed
```

---

## 📊 Data Flow

```
Backend (Python)                WebSocket               Frontend (JS)
┌──────────────┐               ┌──────┐               ┌───────────────┐
│              │               │      │               │               │
│ TickerTask   │──broadcast──▶│ WS   │──message──▶   │ app.js        │
│              │               │      │               │               │
│ • BTCUSDT    │               │ :8765│               │ • Parse msg   │
│ • ETHUSDT    │               │      │               │ • Update UI   │
│ • ...        │               │      │               │ • Render      │
│              │               │      │               │               │
└──────────────┘               └──────┘               └───────────────┘
     │                                                        │
     │                                                        │
     ▼                                                        ▼
┌──────────────┐                                    ┌───────────────┐
│ BroadcastMgr │                                    │ index.html    │
│              │                                    │ • Structure   │
│ • Manages WS │                                    │               │
│ • Broadcasts │                                    │ styles.css    │
│              │                                    │ • Theming     │
└──────────────┘                                    │               │
                                                    └───────────────┘
```

---

## 🔄 Update Cycle

```
1. TickerTask processes new candle
   └─▶ Updates fiba state
       └─▶ Calls _broadcast_ticker_update()

2. BroadcastManager receives message
   └─▶ Serializes to JSON
       └─▶ Sends to all connected WebSocket clients

3. Frontend app.js receives message
   └─▶ handleMessage()
       └─▶ handleTickerUpdate()
           └─▶ Updates state.tickers Map
               └─▶ renderTicker()
                   └─▶ Updates DOM
                       └─▶ User sees update! ✨
```

---

## 💡 Example Scenarios

### Scenario 1: New Ticker Starts
```
1. Backend initializes BTCUSDT
2. WebSocket broadcasts: ticker_status "initializing"
3. Dashboard receives but doesn't display (no ticker_update yet)
4. Backend completes recovery
5. WebSocket broadcasts: ticker_update with fibas
6. Dashboard creates new ticker card
7. User sees: 📊 BTCUSDT [FORMING] [FORMING]
```

### Scenario 2: Fiba Transitions to ACTIVE
```
1. LONG fiba reaches 5 bars + 10%
2. Backend: status FORMING → ACTIVE
3. WebSocket broadcasts ticker_update
4. Dashboard updates badge color: 🔵 → 🟢
5. User sees status change animation
```

### Scenario 3: Bad Pattern Detected
```
1. Backend detects pump candle
2. Fiba marked as BAD_PUMP
3. WebSocket broadcasts ticker_update
4. Dashboard updates badge: 🟢 → 🔴
5. Badge shows "BAD_PUMP" in red
```

---

## 🎯 Interaction Examples

### Expand/Collapse
```
Click on ticker row:
┌────────────┐
│ BTCUSDT  ▶│  ──click──▶  ┌────────────┐
└────────────┘              │ BTCUSDT  ▼│
                            │ [Details] │
                            └────────────┘
```

### Search Filter
```
Search: "BTC"

Before:                     After:
┌────────────┐             ┌────────────┐
│ BTCUSDT    │             │ BTCUSDT    │ ✅ Shown
├────────────┤             └────────────┘
│ ETHUSDT    │
├────────────┤             (ETHUSDT hidden)
│ BNBUSDT    │             (BNBUSDT hidden)
└────────────┘
```

---

## 📱 Responsive Behavior

### Desktop (>1024px)
```
┌─────────────────────────────────────────────────┐
│ Symbol │  LONG Summary  │  SHORT Summary  │ ▶  │
└─────────────────────────────────────────────────┘
```

### Tablet (768-1024px)
```
┌────────────────────────────────┐
│ Symbol  │  LONG  │  SHORT  │ ▶ │
└────────────────────────────────┘
```

### Mobile (<768px)
```
┌──────────────┐
│ Symbol     ▶ │
├──────────────┤
│ LONG         │
│ [Summary]    │
├──────────────┤
│ SHORT        │
│ [Summary]    │
└──────────────┘
```

---

**Ready to use!** 🚀