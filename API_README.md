# Fiba Tracker API Reference

Complete API reference for building web interfaces and integrations.

---

## Table of Contents

1. [WebSocket API](#websocket-api)
2. [REST API](#rest-api)
3. [Data Models](#data-models)
4. [Error Handling](#error-handling)
5. [Authentication](#authentication)
6. [Rate Limiting](#rate-limiting)
7. [Best Practices](#best-practices)
8. [Example Implementations](#example-implementations)

---

## WebSocket API

### Connection

**Endpoint**: `ws://host:8765`

**Protocol**: WebSocket (RFC 6455)

**Connection Example**:
```javascript
const ws = new WebSocket('ws://localhost:8765');

ws.onopen = () => {
  console.log('Connected to Fiba Tracker');
};

ws.onmessage = (event) => {
  const message = JSON.parse(event.data);
  handleMessage(message);
};

ws.onerror = (error) => {
  console.error('WebSocket error:', error);
};

ws.onclose = (event) => {
  console.log('Disconnected:', event.code, event.reason);
  // Implement reconnection logic
};
```

---

### Message Flow

```
Client connects
    ↓
Receive "system" message (connected)
    ↓
Receive "snapshot" message (all tickers in STREAMING status)
    ↓
Receive "ticker_update" messages (real-time updates)
    ↓
Receive "ticker_status" messages (status changes)
```

---

### Message Types

#### 1. System Message

**Sent**: On connection

**Format**:
```json
{
  "type": "system",
  "event": "connected",
  "message": "Connected to Fiba Tracker",
  "timestamp": 1699123456789
}
```

**Fields**:
- `type`: Always `"system"`
- `event`: Event name (`"connected"`)
- `message`: Human-readable message
- `timestamp`: Unix timestamp in milliseconds

---

#### 2. Snapshot Message

**Sent**: Immediately after connection (contains all tickers in STREAMING status)

**Format**:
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
        "lowest_lvl": 500,
        "start_price": 34500.00,
        "extremum_price": 36800.00,
        "start_time": 1699120000000,
        "extremum_time": 1699123456789,
        "bars_count": 5,
        "bars_since_extremum": 2,
        "bad_pattern": "none"
      },
      "short_fiba": {
        "status": "forming",
        "percentage": 35.2,
        "current_lvl": 352,
        "lowest_lvl": 0,
        "start_price": 34500.00,
        "extremum_price": 33200.00,
        "start_time": 1699120000000,
        "extremum_time": 1699122000000,
        "bars_count": 3,
        "bars_since_extremum": 1,
        "bad_pattern": "none"
      }
    }
    // ... more tickers
  ],
  "timestamp": 1699123456789
}
```

**Fields**:
- `type`: Always `"snapshot"`
- `tickers`: Array of ticker_update objects (only STREAMING tickers)
- `timestamp`: Unix timestamp in milliseconds

**Important**: 
- Snapshot only includes tickers in STREAMING status
- Tickers in RECOVERING or INITIALIZING status are NOT included
- Empty array means no tickers are ready yet

---

#### 3. Ticker Update Message

**Sent**: Real-time updates when ticker state changes

**Frequency**: Every candle update (1 hour for 1h timeframe)

**Format**:
```json
{
  "type": "ticker_update",
  "symbol": "BTCUSDT",
  "status": "streaming",
  "timestamp": 1699123456789,
  "long_fiba": {
    "status": "active",
    "percentage": 65.5,
    "current_lvl": 655,
    "lowest_lvl": 500,
    "start_price": 34500.00,
    "extremum_price": 36800.00,
    "start_time": 1699120000000,
    "extremum_time": 1699123456789,
    "bars_count": 5,
    "bars_since_extremum": 2,
    "bad_pattern": "none"
  },
  "short_fiba": {
    "status": "idle",
    "percentage": 0.0,
    "current_lvl": 0,
    "lowest_lvl": 0,
    "start_price": 0.0,
    "extremum_price": 0.0,
    "start_time": 0,
    "extremum_time": 0,
    "bars_count": 0,
    "bars_since_extremum": 0,
    "bad_pattern": "none"
  }
}
```

**Fields**:
- `type`: Always `"ticker_update"`
- `symbol`: Trading pair (e.g., "BTCUSDT")
- `status`: Ticker status (`"streaming"`, `"recovering"`, etc.)
- `timestamp`: Unix timestamp in milliseconds
- `long_fiba`: LONG direction fiba data (see Fiba Object below)
- `short_fiba`: SHORT direction fiba data

---

#### 4. Ticker Status Message

**Sent**: During recovery or status changes

**Format**:
```json
{
  "type": "ticker_status",
  "symbol": "BTCUSDT",
  "status": "recovering",
  "message": "Loading historical data...",
  "timestamp": 1699123456789
}
```

**Fields**:
- `type`: Always `"ticker_status"`
- `symbol`: Trading pair
- `status`: Status string (`"recovering"`, `"initializing"`, `"streaming"`, `"error"`)
- `message`: Human-readable status message
- `timestamp`: Unix timestamp in milliseconds

---

### Fiba Object Structure

```typescript
interface FibaData {
  status: 'idle' | 'forming' | 'active' | 'closed_100' | 'closed_timeout' | 'closed_consolidation';
  percentage: number;        // 0.0 to 100.0+
  current_lvl: number;       // 0 to 1000 (level * 10)
  lowest_lvl: number;        // Lowest level reached (for tracking progress)
  start_price: number;       // Starting price
  extremum_price: number;    // Highest (LONG) or lowest (SHORT) price
  start_time: number;        // Unix timestamp (ms)
  extremum_time: number;     // Unix timestamp (ms) - last extremum update
  bars_count: number;        // Total bars in pattern
  bars_since_extremum: number; // Bars since last extremum update
  bad_pattern: 'none' | 'bad_begin' | 'bad_pump';
}
```

**Status Values**:
- `idle`: No active pattern
- `forming`: Pattern active, 0% - 50%
- `active`: Pattern active, 50% - 100%
- `closed_100`: Completed (reached 100%)
- `closed_timeout`: Closed due to timeout
- `closed_consolidation`: Closed due to consolidation

**Percentage Calculation**:
- LONG: `((close - start) / (extremum - start)) * 100`
- SHORT: `((start - close) / (start - extremum)) * 100`

**Levels**:
- `current_lvl`: Current level × 10 (e.g., 655 = 65.5%)
- `lowest_lvl`: Lowest level reached (for retracement tracking)

**Bad Patterns**:
- `bad_begin`: First candle moved too much (filtered out)
- `bad_pump`: Single candle moved too much (pump/dump)
- `none`: Clean pattern

---

### Connection Management

**Ping/Pong**:
- Server sends ping every 20 seconds
- Client must respond with pong
- Connection closed if no pong within 10 seconds

**Reconnection Strategy**:
```javascript
class FibaTracker {
  constructor(url) {
    this.url = url;
    this.reconnectDelay = 1000;
    this.maxReconnectDelay = 30000;
    this.connect();
  }
  
  connect() {
    this.ws = new WebSocket(this.url);
    
    this.ws.onopen = () => {
      console.log('Connected');
      this.reconnectDelay = 1000; // Reset delay
    };
    
    this.ws.onclose = (event) => {
      console.log('Disconnected:', event.code);
      this.scheduleReconnect();
    };
    
    this.ws.onerror = (error) => {
      console.error('WebSocket error:', error);
    };
    
    this.ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      this.handleMessage(msg);
    };
  }
  
  scheduleReconnect() {
    setTimeout(() => {
      console.log('Reconnecting...');
      this.connect();
    }, this.reconnectDelay);
    
    // Exponential backoff
    this.reconnectDelay = Math.min(
      this.reconnectDelay * 2,
      this.maxReconnectDelay
    );
  }
  
  handleMessage(msg) {
    switch(msg.type) {
      case 'snapshot':
        this.handleSnapshot(msg);
        break;
      case 'ticker_update':
        this.handleTickerUpdate(msg);
        break;
      case 'ticker_status':
        this.handleTickerStatus(msg);
        break;
    }
  }
}
```

---

## REST API

### Base URL

```
http://host:8000/api
```

### Authentication

**Public endpoints**: No authentication required

**Admin endpoints**: Require `admin_key` query parameter

---

### Endpoints

#### GET /health

**Description**: System health status

**Response**:
```json
{
  "status": "healthy",
  "uptime_seconds": 3600,
  "tickers": {
    "total": 538,
    "streaming": 536,
    "recovering": 2,
    "error": 0
  },
  "database": {
    "connected": true,
    "latency_ms": 5
  },
  "websocket": {
    "active_connections": 3,
    "total_connections": 15,
    "total_messages_sent": 1234567
  },
  "system": {
    "cpu_percent": 45.2,
    "memory_percent": 62.8
  }
}
```

---

#### GET /tickers

**Description**: List all running tickers

**Response**:
```json
{
  "count": 538,
  "symbols": [
    "BTCUSDT",
    "ETHUSDT",
    "BNBUSDT",
    // ... more symbols
  ]
}
```

---

#### GET /tickers/{symbol}

**Description**: Get current state for specific ticker

**Parameters**:
- `symbol` (path): Trading pair (e.g., "BTCUSDT")

**Response**:
```json
{
  "symbol": "BTCUSDT",
  "status": "streaming",
  "long_fiba": {
    "status": "active",
    "percentage": 65.5,
    "current_lvl": 655,
    "lowest_lvl": 500,
    "start_price": 34500.00,
    "extremum_price": 36800.00,
    "start_time": 1699120000000,
    "extremum_time": 1699123456789,
    "bars_count": 5,
    "bars_since_extremum": 2,
    "bad_pattern": "none"
  },
  "short_fiba": { /* same structure */ }
}
```

**Error**:
- `404 Not Found`: Ticker doesn't exist

---

#### POST /tickers/{symbol}/reset

**Description**: Manually reset fiba pattern

**Parameters**:
- `symbol` (path): Trading pair

**Body**:
```json
{
  "symbol": "BTCUSDT",
  "direction": "LONG"
}
```

**Response**:
```json
{
  "success": true,
  "message": "Reset LONG fiba for BTCUSDT"
}
```

**Errors**:
- `400 Bad Request`: Invalid direction
- `404 Not Found`: Ticker doesn't exist

---

#### GET /statistics

**Description**: System statistics (same as /health)

---

#### GET /version

**Description**: API version info

**Response**:
```json
{
  "api_version": "1.0.0",
  "service": "Fiba Tracker",
  "status": "running"
}
```

---

### Admin Endpoints

#### POST /admin/whitelist/add

**Description**: Add IP to whitelist

**Parameters**:
- `ip` (query): IP address to add
- `admin_key` (query): Admin API key

**Example**:
```bash
curl -X POST "http://localhost:8000/api/admin/whitelist/add?ip=192.168.1.100&admin_key=YOUR_KEY"
```

**Response**:
```json
{
  "success": true,
  "message": "Added 192.168.1.100 to whitelist",
  "ip": "192.168.1.100"
}
```

**Errors**:
- `403 Forbidden`: Invalid admin key
- `400 Bad Request`: Whitelist not enabled

---

#### POST /admin/whitelist/remove

**Description**: Remove IP from whitelist

**Parameters**: Same as add

---

#### GET /admin/whitelist

**Description**: Get current whitelist

**Parameters**:
- `admin_key` (query): Admin API key

**Response**:
```json
{
  "whitelist_enabled": true,
  "allowed_ips": [
    "127.0.0.1",
    "192.168.1.100",
    "203.0.113.50"
  ],
  "count": 3
}
```

---

## Data Models

### Ticker Status

```typescript
type TickerStatus = 
  | 'initializing'  // Loading from database
  | 'recovering'    // Loading historical data
  | 'streaming'     // Active WebSocket connection
  | 'error';        // Error state
```

---

### Fiba Status

```typescript
type FibaStatus = 
  | 'idle'                   // No active pattern
  | 'forming'                // 0% - 50%
  | 'active'                 // 50% - 100%
  | 'closed_100'             // Completed
  | 'closed_timeout'         // Timed out
  | 'closed_consolidation';  // Consolidated
```

---

### Bad Pattern Types

```typescript
type BadPattern = 
  | 'none'       // Clean pattern
  | 'bad_begin'  // Large first candle (filtered)
  | 'bad_pump';  // Pump/dump candle (filtered)
```

---

### Direction

```typescript
type Direction = 'LONG' | 'SHORT';
```

---

## Error Handling

### WebSocket Errors

**Connection Refused**:
- Check server is running
- Check firewall rules
- Check IP whitelist

**Connection Closed** (1008):
- Reason: "IP not allowed" → Add IP to whitelist
- Reason: "Rate limit exceeded" → Wait 60 seconds

**Connection Timeout**:
- Implement reconnection with exponential backoff

---

### REST API Errors

**403 Forbidden**:
```json
{
  "error": "IP not allowed"
}
```

**429 Too Many Requests**:
```json
{
  "error": "Rate limit exceeded"
}
```

**404 Not Found**:
```json
{
  "detail": "Ticker XXXUSDT not found"
}
```

**500 Internal Server Error**:
```json
{
  "detail": "Internal server error message"
}
```

---

## Authentication

### Admin API Key

**Location**: Query parameter

**Parameter**: `admin_key`

**Example**:
```bash
curl "http://localhost:8000/api/admin/whitelist?admin_key=YOUR_SECRET_KEY"
```

**Security**:
- Store key in environment variables
- Never expose in client-side code
- Use HTTPS in production

---

## Rate Limiting

### Limits

**WebSocket**:
- 100 connections per minute per IP
- Enforced at connection time

**REST API**:
- 200 requests per minute per IP
- Enforced per request

### Bypass

**IP Whitelist**:
- Add your IP to `whitelist.txt`
- Or use admin API to add dynamically

**Response Headers** (future):
```
X-RateLimit-Limit: 200
X-RateLimit-Remaining: 195
X-RateLimit-Reset: 1699123456
```

---

## Best Practices

### WebSocket Client

1. **Always implement reconnection**:
   - Use exponential backoff
   - Max delay: 30 seconds

2. **Handle all message types**:
   - Don't ignore unknown types
   - Log for debugging

3. **Validate data**:
   - Check message structure
   - Handle missing fields gracefully

4. **State management**:
   - Store snapshot data
   - Update on ticker_update
   - Mark stale data on disconnect

---

### REST API Client

1. **Use health check**:
   - Check before heavy operations
   - Display system status

2. **Cache responses**:
   - List of tickers rarely changes
   - Cache for 60 seconds

3. **Handle errors gracefully**:
   - Show user-friendly messages
   - Retry on 5xx errors

---

### Performance

1. **WebSocket**:
   - Use single connection
   - Don't reconnect on every page load

2. **Batch operations**:
   - Get all tickers at once (snapshot)
   - Don't poll individual tickers

3. **Update only changed data**:
   - Compare timestamps
   - Update only changed tickers in UI

---

## Example Implementations

### React Hook

```javascript
import { useState, useEffect, useRef } from 'react';

export function useFibaTracker(url) {
  const [tickers, setTickers] = useState({});
  const [connected, setConnected] = useState(false);
  const ws = useRef(null);
  
  useEffect(() => {
    function connect() {
      ws.current = new WebSocket(url);
      
      ws.current.onopen = () => {
        console.log('Connected');
        setConnected(true);
      };
      
      ws.current.onclose = () => {
        console.log('Disconnected');
        setConnected(false);
        setTimeout(connect, 5000); // Reconnect after 5s
      };
      
      ws.current.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        
        if (msg.type === 'snapshot') {
          // Initial state
          const tickersMap = {};
          msg.tickers.forEach(t => {
            tickersMap[t.symbol] = t;
          });
          setTickers(tickersMap);
        }
        else if (msg.type === 'ticker_update') {
          // Update single ticker
          setTickers(prev => ({
            ...prev,
            [msg.symbol]: msg
          }));
        }
      };
    }
    
    connect();
    
    return () => {
      if (ws.current) {
        ws.current.close();
      }
    };
  }, [url]);
  
  return { tickers, connected };
}

// Usage:
function App() {
  const { tickers, connected } = useFibaTracker('ws://localhost:8765');
  
  return (
    <div>
      <div>Status: {connected ? 'Connected' : 'Disconnected'}</div>
      <div>Tickers: {Object.keys(tickers).length}</div>
      
      {Object.values(tickers).map(ticker => (
        <TickerCard key={ticker.symbol} ticker={ticker} />
      ))}
    </div>
  );
}
```

---

### Vue Composable

```javascript
import { ref, onMounted, onUnmounted } from 'vue';

export function useFibaTracker(url) {
  const tickers = ref({});
  const connected = ref(false);
  let ws = null;
  
  function connect() {
    ws = new WebSocket(url);
    
    ws.onopen = () => {
      connected.value = true;
    };
    
    ws.onclose = () => {
      connected.value = false;
      setTimeout(connect, 5000);
    };
    
    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      
      if (msg.type === 'snapshot') {
        const tickersMap = {};
        msg.tickers.forEach(t => {
          tickersMap[t.symbol] = t;
        });
        tickers.value = tickersMap;
      }
      else if (msg.type === 'ticker_update') {
        tickers.value[msg.symbol] = msg;
      }
    };
  }
  
  onMounted(() => {
    connect();
  });
  
  onUnmounted(() => {
    if (ws) {
      ws.close();
    }
  });
  
  return {
    tickers,
    connected
  };
}
```

---

### Plain JavaScript Class

```javascript
class FibaTrackerClient {
  constructor(wsUrl, apiUrl) {
    this.wsUrl = wsUrl;
    this.apiUrl = apiUrl;
    this.tickers = new Map();
    this.listeners = [];
    this.connect();
  }
  
  connect() {
    this.ws = new WebSocket(this.wsUrl);
    
    this.ws.onopen = () => {
      console.log('Connected');
      this.emit('connected');
    };
    
    this.ws.onclose = () => {
      console.log('Disconnected');
      this.emit('disconnected');
      setTimeout(() => this.connect(), 5000);
    };
    
    this.ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      this.handleMessage(msg);
    };
  }
  
  handleMessage(msg) {
    switch(msg.type) {
      case 'snapshot':
        msg.tickers.forEach(t => {
          this.tickers.set(t.symbol, t);
        });
        this.emit('snapshot', msg.tickers);
        break;
        
      case 'ticker_update':
        this.tickers.set(msg.symbol, msg);
        this.emit('ticker_update', msg);
        break;
        
      case 'ticker_status':
        this.emit('ticker_status', msg);
        break;
    }
  }
  
  on(event, callback) {
    this.listeners.push({ event, callback });
  }
  
  emit(event, data) {
    this.listeners
      .filter(l => l.event === event)
      .forEach(l => l.callback(data));
  }
  
  getTicker(symbol) {
    return this.tickers.get(symbol);
  }
  
  getAllTickers() {
    return Array.from(this.tickers.values());
  }
  
  async getHealth() {
    const response = await fetch(`${this.apiUrl}/health`);
    return response.json();
  }
  
  async resetFiba(symbol, direction) {
    const response = await fetch(
      `${this.apiUrl}/tickers/${symbol}/reset`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ symbol, direction })
      }
    );
    return response.json();
  }
}

// Usage:
const client = new FibaTrackerClient(
  'ws://localhost:8765',
  'http://localhost:8000/api'
);

client.on('connected', () => {
  console.log('Client connected');
});

client.on('snapshot', (tickers) => {
  console.log(`Received ${tickers.length} tickers`);
});

client.on('ticker_update', (ticker) => {
  console.log(`${ticker.symbol} updated`);
  updateUI(ticker);
});
```

---

## Testing

### WebSocket Connection Test

```bash
# Using wscat
npm install -g wscat
wscat -c ws://localhost:8765

# You should receive:
# Connected
# < {"type":"system","event":"connected",...}
# < {"type":"snapshot","tickers":[...],...}
```

---

### REST API Test

```bash
# Health check
curl http://localhost:8000/api/health

# Get ticker
curl http://localhost:8000/api/tickers/BTCUSDT

# List tickers
curl http://localhost:8000/api/tickers
```

---

## Support

For questions or issues:
- **GitHub**: https://github.com/yourusername/fiba-tracker
- **Issues**: https://github.com/yourusername/fiba-tracker/issues
- **Documentation**: ARCHITECTURE.md

---

**Last Updated**: 2025-12-18  
**API Version**: 1.0.0