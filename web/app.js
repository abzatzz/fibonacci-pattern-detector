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
const UPDATE_AGE_INTERVAL = 1000; // Update "X seconds ago" every second

// ============================================================================
// STATE
// ============================================================================

const state = {
    ws: null,
    connected: false,
    tickers: new Map(), // symbol -> ticker data
    messageCount: 0,
    expandedTickers: new Set(),
    reconnectTimeout: null,
    updateAgeInterval: null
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

function hasDataChanged(oldFiba, newFiba) {
    /**
     * Check if fiba data actually changed (not just timestamp update)
     *
     * Compare key fields that matter for display:
     * - status
     * - percentage
     * - current_lvl
     * - bars_count
     */
    if (!oldFiba) return true;  // New fiba

    return (
        oldFiba.status !== newFiba.status ||
        oldFiba.percentage !== newFiba.percentage ||
        oldFiba.current_lvl !== newFiba.current_lvl ||
        oldFiba.bars_count !== newFiba.bars_count ||
        oldFiba.lowest_lvl !== newFiba.lowest_lvl
    );
}

function handleMessage(message) {
    state.messageCount++;
    updateMessageCount();
    updateLastUpdate();

    console.log('Received:', message.type, message);

    switch (message.type) {
        case 'snapshot':
            handleSnapshot(message);
            break;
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

function handleSnapshot(message) {
    const { tickers } = message;

    console.log(`Received snapshot with ${tickers.length} tickers`);

    // Process each ticker in snapshot
    tickers.forEach(ticker => {
        const { symbol, long_fiba, short_fiba } = ticker;

        // Check if data changed
        const existingTicker = state.tickers.get(symbol);
        const hasChanged = !existingTicker ||
            hasDataChanged(existingTicker.long_fiba, long_fiba) ||
            hasDataChanged(existingTicker.short_fiba, short_fiba);

        // Update or create ticker
        state.tickers.set(symbol, {
            symbol,
            long_fiba,
            short_fiba,
            lastUpdate: Date.now()
        });

        // Render ticker (pass hasChanged flag)
        renderTicker(symbol, hasChanged);
    });

    updateTickerCount();
}

function handleTickerUpdate(message) {
    const { symbol, long_fiba, short_fiba } = message;

    // Check if data actually changed
    const existingTicker = state.tickers.get(symbol);
    const hasChanged = !existingTicker ||
        hasDataChanged(existingTicker.long_fiba, long_fiba) ||
        hasDataChanged(existingTicker.short_fiba, short_fiba);

    // Update or create ticker
    state.tickers.set(symbol, {
        symbol,
        long_fiba,
        short_fiba,
        lastUpdate: Date.now()
    });

    // Render ticker (pass hasChanged flag)
    renderTicker(symbol, hasChanged);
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

function renderTicker(symbol, hasChanged = false) {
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

    // Animate indicator dot ONLY if data actually changed
    if (hasChanged) {
        const indicator = document.getElementById(`${symbol}-indicator`);
        if (indicator) {
            // Remove existing animation class
            indicator.classList.remove('pulse');

            // Force reflow to restart animation
            void indicator.offsetWidth;

            // Add animation class
            indicator.classList.add('pulse');

            // Remove class after animation completes
            setTimeout(() => {
                indicator.classList.remove('pulse');
            }, 2000);
        }
    }
}

function createTickerCard(symbol) {
    const card = document.createElement('div');
    card.className = 'ticker-card';
    card.id = `ticker-${symbol}`;

    card.innerHTML = `
        <div class="ticker-main" onclick="toggleExpand('${symbol}')">
            <div class="ticker-header">
                <div class="ticker-symbol">
                    <span class="update-indicator" id="${symbol}-indicator"></span>
                    ${symbol}
                </div>
                <div class="ticker-update-age" id="${symbol}-update-age">-</div>
            </div>
            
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

    // Update "last update" age
    updateTickerAge(symbol);
}

function updateFibaSummary(elementId, fiba, direction) {
    const element = document.getElementById(elementId);
    if (!element) return;

    const directionLabel = element.querySelector('.fiba-direction');

    element.innerHTML = `
        ${directionLabel.outerHTML}
        <div>
            <span class="fiba-status-badge status-${fiba.status.toLowerCase()}">${fiba.status.toUpperCase()}</span>
        </div>
        <div class="fiba-info">
            <span class="fiba-percentage ${fiba.percentage >= 0 ? 'positive' : 'negative'}">
                ${fiba.percentage.toFixed(2)}%
            </span>
            <span>${formatTimeShort(fiba.start_time)}</span>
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
                <span class="fiba-status-badge status-${fiba.status.toLowerCase()}">${fiba.status.toUpperCase()}</span>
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
            <div class="detail-value time">${formatDateTimeFull(fiba.start_time)}</div>
        </div>
        
        <div class="detail-item">
            <div class="detail-label">Extremum Time</div>
            <div class="detail-value time">${formatDateTimeFull(fiba.extremum_time)}</div>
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
            <div class="detail-value time">${formatDateTimeFull(fiba.end_time)}</div>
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
// UPDATE AGE TRACKING
// ============================================================================

function updateTickerAge(symbol) {
    const ticker = state.tickers.get(symbol);
    if (!ticker) return;

    const ageElement = document.getElementById(`${symbol}-update-age`);
    if (!ageElement) return;

    const ageSeconds = Math.floor((Date.now() - ticker.lastUpdate) / 1000);
    ageElement.textContent = formatUpdateAge(ageSeconds);
}

function updateAllTickerAges() {
    state.tickers.forEach((_, symbol) => {
        updateTickerAge(symbol);
    });
}

function startUpdateAgeTimer() {
    // Update all ticker ages every second
    state.updateAgeInterval = setInterval(() => {
        updateAllTickerAges();
    }, UPDATE_AGE_INTERVAL);
}

function stopUpdateAgeTimer() {
    if (state.updateAgeInterval) {
        clearInterval(state.updateAgeInterval);
        state.updateAgeInterval = null;
    }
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
// UTILITIES - TIME FORMATTING
// ============================================================================

function formatUpdateAge(seconds) {
    if (seconds < 60) {
        return `${seconds}s ago`;
    }

    const minutes = Math.floor(seconds / 60);
    if (minutes < 60) {
        return `${minutes}m ago`;
    }

    const hours = Math.floor(minutes / 60);
    return `${hours}h ago`;
}

function formatTimeShort(timestamp) {
    // Format: "13 ноя 10:30" (UTC, 24-hour)
    const date = new Date(timestamp);

    const months = ['янв', 'фев', 'мар', 'апр', 'май', 'июн',
                    'июл', 'авг', 'сен', 'окт', 'ноя', 'дек'];

    const day = date.getUTCDate();
    const month = months[date.getUTCMonth()];
    const hours = String(date.getUTCHours()).padStart(2, '0');
    const minutes = String(date.getUTCMinutes()).padStart(2, '0');

    return `${day} ${month} ${hours}:${minutes}`;
}

function formatDateTimeFull(timestamp) {
    // Format: "13 ноя 2024 10:30:45" (UTC, 24-hour)
    const date = new Date(timestamp);

    const months = ['янв', 'фев', 'мар', 'апр', 'май', 'июн',
                    'июл', 'авг', 'сен', 'окт', 'ноя', 'дек'];

    const day = date.getUTCDate();
    const month = months[date.getUTCMonth()];
    const year = date.getUTCFullYear();
    const hours = String(date.getUTCHours()).padStart(2, '0');
    const minutes = String(date.getUTCMinutes()).padStart(2, '0');
    const seconds = String(date.getUTCSeconds()).padStart(2, '0');

    return `${day} ${month} ${year} ${hours}:${minutes}:${seconds}`;
}

// ============================================================================
// EVENT LISTENERS
// ============================================================================

document.addEventListener('DOMContentLoaded', () => {
    // Connect WebSocket
    connectWebSocket();

    // Start update age timer
    startUpdateAgeTimer();

    // Button handlers
    document.getElementById('expand-all').onclick = expandAll;
    document.getElementById('collapse-all').onclick = collapseAll;

    // Search handler
    document.getElementById('search').oninput = (e) => {
        searchTickers(e.target.value);
    };
});

// Cleanup on page unload
window.addEventListener('beforeunload', () => {
    stopUpdateAgeTimer();
    if (state.ws) {
        state.ws.close();
    }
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
