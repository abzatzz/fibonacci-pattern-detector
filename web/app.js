/**
 * Fiba Tracker Dashboard - Client Application
 *
 * Handles:
 * - WebSocket connection to broadcast server
 * - Real-time ticker updates
 * - Dynamic UI rendering
 * - Ticker expansion/collapse
 */

// ============================================================================
// CONFIG
// ============================================================================

const WS_URL = 'ws://localhost:8765';
const RECONNECT_INTERVAL = 3000; // 3 seconds

// ============================================================================
// STATE
// ============================================================================

const state = {
    ws: null,
    connected: false,
    tickers: new Map(), // symbol -> ticker data
    messageCount: 0,
    expandedTickers: new Set(),
    reconnectTimeout: null
};

// ============================================================================
// WEBSOCKET
// ============================================================================

function connectWebSocket() {
    console.log('Connecting to WebSocket...', WS_URL);

    state.ws = new WebSocket(WS_URL);

    state.ws.onopen = () => {
        console.log('WebSocket connected');
        state.connected = true;
        updateConnectionStatus();

        // Clear reconnect timeout
        if (state.reconnectTimeout) {
            clearTimeout(state.reconnectTimeout);
            state.reconnectTimeout = null;
        }
    };

    state.ws.onclose = () => {
        console.log('WebSocket disconnected');
        state.connected = false;
        updateConnectionStatus();

        // Attempt reconnect
        state.reconnectTimeout = setTimeout(connectWebSocket, RECONNECT_INTERVAL);
    };

    state.ws.onerror = (error) => {
        console.error('WebSocket error:', error);
    };

    state.ws.onmessage = (event) => {
        handleMessage(JSON.parse(event.data));
    };
}

// ============================================================================
// MESSAGE HANDLING
// ============================================================================

function handleMessage(message) {
    state.messageCount++;
    updateMessageCount();
    updateLastUpdate();

    console.log('Received:', message.type, message);

    switch (message.type) {
        case 'ticker_update':
            handleTickerUpdate(message);
            break;
        case 'ticker_status':
            handleTickerStatus(message);
            break;
        case 'system':
            handleSystemEvent(message);
            break;
        default:
            console.warn('Unknown message type:', message.type);
    }
}

function handleTickerUpdate(message) {
    const { symbol, long_fiba, short_fiba } = message;

    // Update or create ticker
    state.tickers.set(symbol, {
        symbol,
        long_fiba,
        short_fiba,
        lastUpdate: Date.now()
    });

    // Render ticker
    renderTicker(symbol);
    updateTickerCount();
}

function handleTickerStatus(message) {
    const { symbol, status, message: statusMessage } = message;
    console.log(`Ticker ${symbol}: ${status} - ${statusMessage}`);

    // You can add status indicators here if needed
}

function handleSystemEvent(message) {
    const { event, details } = message;
    console.log(`System event: ${event}`, details);
}

// ============================================================================
// RENDERING
// ============================================================================

function renderTicker(symbol) {
    const ticker = state.tickers.get(symbol);
    if (!ticker) return;

    const container = document.getElementById('tickers-container');
    let card = document.getElementById(`ticker-${symbol}`);

    // Create card if doesn't exist
    if (!card) {
        card = createTickerCard(symbol);
        container.appendChild(card);
    }

    // Update card content
    updateTickerCard(card, ticker);

    // Flash animation
    card.classList.add('updated');
    setTimeout(() => card.classList.remove('updated'), 500);
}

function createTickerCard(symbol) {
    const card = document.createElement('div');
    card.className = 'ticker-card';
    card.id = `ticker-${symbol}`;

    card.innerHTML = `
        <div class="ticker-main" onclick="toggleExpand('${symbol}')">
            <div class="ticker-symbol">${symbol}</div>
            
            <!-- LONG Fiba Summary -->
            <div class="fiba-summary" id="${symbol}-long-summary">
                <div class="fiba-direction long">LONG</div>
                <!-- Content filled by updateTickerCard -->
            </div>
            
            <!-- SHORT Fiba Summary -->
            <div class="fiba-summary" id="${symbol}-short-summary">
                <div class="fiba-direction short">SHORT</div>
                <!-- Content filled by updateTickerCard -->
            </div>
            
            <!-- Expand Button -->
            <div class="expand-btn" id="${symbol}-expand-btn">▶</div>
        </div>
        
        <!-- Details (hidden by default) -->
        <div class="ticker-details" id="${symbol}-details">
            <div class="ticker-details-content">
                <!-- LONG Details -->
                <div class="fiba-detail">
                    <div class="fiba-detail-header">
                        <div class="fiba-detail-title long">LONG Position</div>
                    </div>
                    <div class="fiba-detail-body" id="${symbol}-long-detail">
                        <!-- Content filled by updateTickerCard -->
                    </div>
                </div>
                
                <!-- SHORT Details -->
                <div class="fiba-detail">
                    <div class="fiba-detail-header">
                        <div class="fiba-detail-title short">SHORT Position</div>
                    </div>
                    <div class="fiba-detail-body" id="${symbol}-short-detail">
                        <!-- Content filled by updateTickerCard -->
                    </div>
                </div>
            </div>
        </div>
    `;

    return card;
}

function updateTickerCard(card, ticker) {
    const { symbol, long_fiba, short_fiba } = ticker;

    // Update LONG summary
    updateFibaSummary(`${symbol}-long-summary`, long_fiba, 'long');

    // Update SHORT summary
    updateFibaSummary(`${symbol}-short-summary`, short_fiba, 'short');

    // Update LONG details
    updateFibaDetail(`${symbol}-long-detail`, long_fiba);

    // Update SHORT details
    updateFibaDetail(`${symbol}-short-detail`, short_fiba);
}

function updateFibaSummary(elementId, fiba, direction) {
    const element = document.getElementById(elementId);
    if (!element) return;

    const directionLabel = element.querySelector('.fiba-direction');

    element.innerHTML = `
        ${directionLabel.outerHTML}
        <div>
            <span class="fiba-status-badge status-${fiba.status}">${fiba.status}</span>
        </div>
        <div class="fiba-info">
            <span class="fiba-percentage ${fiba.percentage >= 0 ? 'positive' : 'negative'}">
                ${fiba.percentage.toFixed(2)}%
            </span>
            <span>${formatTime(fiba.start_time)}</span>
            <span>${fiba.bars_count} bars</span>
        </div>
    `;
}

function updateFibaDetail(elementId, fiba) {
    const element = document.getElementById(elementId);
    if (!element) return;

    element.innerHTML = `
        <div class="detail-item">
            <div class="detail-label">Fiba ID</div>
            <div class="detail-value">${fiba.fiba_id}</div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Status</div>
            <div class="detail-value">
                <span class="fiba-status-badge status-${fiba.status}">${fiba.status}</span>
            </div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Start Price</div>
            <div class="detail-value price">${fiba.start_price.toFixed(2)}</div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Extremum Price</div>
            <div class="detail-value price">${fiba.extremum_price.toFixed(2)}</div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Percentage</div>
            <div class="detail-value ${fiba.percentage >= 0 ? 'positive' : 'negative'}">
                ${fiba.percentage.toFixed(2)}%
            </div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Current Level</div>
            <div class="detail-value">${fiba.current_lvl}</div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Lowest Level</div>
            <div class="detail-value">${fiba.lowest_lvl}</div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Bars Count</div>
            <div class="detail-value">${fiba.bars_count}</div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Bars Since Extremum</div>
            <div class="detail-value">${fiba.bars_since_extremum}</div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Start Time</div>
            <div class="detail-value time">${formatDateTime(fiba.start_time)}</div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Extremum Time</div>
            <div class="detail-value time">${formatDateTime(fiba.extremum_time)}</div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Bad Pattern</div>
            <div class="detail-value">${fiba.bad_pattern}</div>
        </div>
        
        ${fiba.exit_reason ? `
        <div class="detail-item">
            <div class="detail-label">Exit Reason</div>
            <div class="detail-value">${fiba.exit_reason}</div>
        </div>
        ` : ''}
        
        ${fiba.end_time ? `
        <div class="detail-item">
            <div class="detail-label">End Time</div>
            <div class="detail-value time">${formatDateTime(fiba.end_time)}</div>
        </div>
        ` : ''}
    `;
}

// ============================================================================
// UI INTERACTIONS
// ============================================================================

function toggleExpand(symbol) {
    const details = document.getElementById(`${symbol}-details`);
    const btn = document.getElementById(`${symbol}-expand-btn`);

    if (state.expandedTickers.has(symbol)) {
        // Collapse
        details.classList.remove('expanded');
        btn.classList.remove('expanded');
        state.expandedTickers.delete(symbol);
    } else {
        // Expand
        details.classList.add('expanded');
        btn.classList.add('expanded');
        state.expandedTickers.add(symbol);
    }
}

function expandAll() {
    state.tickers.forEach((_, symbol) => {
        const details = document.getElementById(`${symbol}-details`);
        const btn = document.getElementById(`${symbol}-expand-btn`);
        details.classList.add('expanded');
        btn.classList.add('expanded');
        state.expandedTickers.add(symbol);
    });
}

function collapseAll() {
    state.tickers.forEach((_, symbol) => {
        const details = document.getElementById(`${symbol}-details`);
        const btn = document.getElementById(`${symbol}-expand-btn`);
        details.classList.remove('expanded');
        btn.classList.remove('expanded');
        state.expandedTickers.delete(symbol);
    });
}

function searchTickers(query) {
    const lowerQuery = query.toLowerCase();

    state.tickers.forEach((_, symbol) => {
        const card = document.getElementById(`ticker-${symbol}`);
        if (!card) return;

        if (symbol.toLowerCase().includes(lowerQuery)) {
            card.style.display = 'block';
        } else {
            card.style.display = 'none';
        }
    });
}

// ============================================================================
// UI UPDATES
// ============================================================================

function updateConnectionStatus() {
    const statusEl = document.getElementById('ws-status');

    if (state.connected) {
        statusEl.textContent = 'Connected';
        statusEl.className = 'status-connected';
    } else {
        statusEl.textContent = 'Disconnected';
        statusEl.className = 'status-disconnected';
    }
}

function updateTickerCount() {
    document.getElementById('ticker-count').textContent =
        `${state.tickers.size} Ticker${state.tickers.size !== 1 ? 's' : ''}`;
}

function updateMessageCount() {
    document.getElementById('message-count').textContent = state.messageCount;
}

function updateLastUpdate() {
    document.getElementById('last-update').textContent =
        new Date().toLocaleTimeString();
}

// ============================================================================
// UTILITIES
// ============================================================================

function formatTime(timestamp) {
    const date = new Date(timestamp);
    return date.toLocaleTimeString('en-US', {
        hour: '2-digit',
        minute: '2-digit'
    });
}

function formatDateTime(timestamp) {
    const date = new Date(timestamp);
    return date.toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit'
    });
}

// ============================================================================
// EVENT LISTENERS
// ============================================================================

document.addEventListener('DOMContentLoaded', () => {
    // Connect WebSocket
    connectWebSocket();

    // Button handlers
    document.getElementById('expand-all').onclick = expandAll;
    document.getElementById('collapse-all').onclick = collapseAll;

    // Search handler
    document.getElementById('search').oninput = (e) => {
        searchTickers(e.target.value);
    };
});

// ============================================================================
// EXPORTS (for debugging in console)
// ============================================================================

window.fibaTracker = {
    state,
    connectWebSocket,
    expandAll,
    collapseAll,
    searchTickers
};