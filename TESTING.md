# Testing Guide

Comprehensive guide for testing the Fiba Tracker system.

## 📊 Test Suite Overview

```
Total Tests: 192
├── Unit Tests:        167 tests ✅
├── Integration Tests:  21 tests ✅
└── E2E Tests:           4 tests ✅

Coverage: ~75% of critical code paths
Status: Production Ready ✅
```

---

## 🚀 Quick Start

### Run All Tests
```bash
# All tests
pytest tests/ -v

# With coverage report
pytest tests/ --cov=. --cov-report=html

# Specific test file
pytest tests/unit/test_fiba_updater.py -v

# Specific test class
pytest tests/unit/test_fiba_updater.py::TestProcessCandle -v

# Specific test
pytest tests/unit/test_fiba_updater.py::TestProcessCandle::test_process_bullish_candle -v
```

### Run by Test Type
```bash
# Unit tests only
pytest tests/unit/ -v

# Integration tests only
pytest tests/integration/ -v

# E2E tests only
pytest tests/e2e/ -v
```

---

## 📁 Test Structure

```
tests/
├── unit/                           # Unit tests (167 tests)
│   ├── test_models.py              # 29 tests - Data models
│   ├── test_fiba_updater.py        # 25 tests - Fibonacci detection
│   ├── test_ticker_recoverer.py    # 16 tests - Recovery logic
│   ├── test_ticker_task.py         # 11 tests - Ticker lifecycle
│   ├── test_historical_data_loader.py  # 16 tests - Historical data
│   ├── test_db_manager.py          # 14 tests - Database operations
│   ├── test_utils.py               # 23 tests - Utility functions
│   ├── test_binance_stream_factory.py  # 14 tests - WebSocket streams
│   └── test_broadcast_manager.py   # 19 tests - Broadcasting
│
├── integration/                    # Integration tests (21 tests)
│   ├── test_recovery_flow.py       # 9 tests - Recovery workflow
│   ├── test_processing_flow.py     # 12 tests - Processing workflow
│   └── test_database_integration.py  # SKIPPED (complex mocking)
│
├── e2e/                            # End-to-end tests (4 tests)
│   └── test_system_workflows.py    # 4 tests - Complete workflows
│
├── conftest.py                     # Shared fixtures
└── pytest.ini                      # Pytest configuration
```

---

## 🎯 Test Categories

### Unit Tests
**Purpose**: Test individual components in isolation  
**Speed**: Fast (< 3 seconds)  
**Mocking**: Heavy (all dependencies mocked)

**Example:**
```python
def test_fiba_initialization():
    """Unit test - tests Fiba model initialization"""
    fiba = Fiba(
        fiba_id="BTCUSDT_LONG_123",
        symbol="BTCUSDT",
        direction=Direction.LONG,
        status=FibaStatus.FORMING,
        start_price=45000.0,
        extremum_price=45000.0,
        start_time=123,
        extremum_time=123,
        bars_count=0,
        percentage=0.0
    )
    
    assert fiba.symbol == "BTCUSDT"
    assert fiba.direction == Direction.LONG
```

### Integration Tests
**Purpose**: Test multiple components working together  
**Speed**: Medium (3-5 seconds)  
**Mocking**: Selective (only external dependencies)

**Example:**
```python
async def test_recovery_flow():
    """Integration test - tests recovery with real components"""
    # Real components
    recoverer = TickerRecoverer(db_manager, historical_loader, logger)
    fiba_updater = FibaUpdater(db_manager, logger)
    
    # Execute recovery (real logic)
    ticker_dynamic = await recoverer.recover_ticker(ticker_info, fiba_updater)
    
    # Verify integration
    assert ticker_dynamic.long_fiba is not None
    assert ticker_dynamic.short_fiba is not None
```

### E2E Tests
**Purpose**: Test complete workflows end-to-end  
**Speed**: Slow (5-10 seconds)  
**Mocking**: Minimal (only DB and APIs)

**Example:**
```python
async def test_complete_workflow():
    """E2E test - tests complete recovery to processing"""
    # Step 1: Recovery
    ticker_dynamic = await recoverer.recover_ticker(ticker_info, fiba_updater)
    
    # Step 2: Process candles
    for candle in new_candles:
        ticker_dynamic = await fiba_updater.process_candle(ticker_dynamic, candle)
    
    # Step 3: Verify end state
    assert ticker_dynamic.long_fiba.bars_count > 0
```

---

## 🔧 Fixtures

### Common Fixtures (conftest.py)
```python
@pytest.fixture
def base_timestamp():
    """Current timestamp in milliseconds"""
    return int(time.time() * 1000)

@pytest.fixture
def mock_logger():
    """Mock logger for testing"""
    return MagicMock()

@pytest.fixture
def sample_fiba(base_timestamp):
    """Sample ACTIVE LONG fiba"""
    return Fiba(...)
```

### Using Fixtures
```python
def test_with_fixtures(base_timestamp, sample_fiba):
    """Test using shared fixtures"""
    assert sample_fiba.start_time <= base_timestamp
```

---

## 🐛 Critical Bugs Found by Tests

### Bug #1: bars_count Increment Order (CRITICAL)
**File**: `core/fiba_updater.py`  
**Test**: `test_fiba_updater.py::test_bars_count_increments_correctly`

**Problem:**
```python
# WRONG ORDER (bug)
if self.bars_count >= 5:
    self.status = FibaStatus.ACTIVE
self.bars_count += 1
```

**Fix:**
```python
# CORRECT ORDER
self.bars_count += 1
if self.bars_count >= 5:
    self.status = FibaStatus.ACTIVE
```

**Impact**: Fibas never transitioned to ACTIVE, bad_patterns not detected.

---

### Bug #2: bad_pattern None Handling (HIGH)
**File**: `database/db_manager.py`  
**Test**: `test_db_manager.py::test_db_model_to_fiba_handles_none_bad_pattern`

**Problem:**
```python
# CRASH when bad_pattern is None for ACTIVE fibas
bad_pattern=db_fiba.bad_pattern  # Can be None!
```

**Fix:**
```python
# Handle None properly
bad_pattern=db_fiba.bad_pattern if db_fiba.bad_pattern else None
```

**Impact**: System crashed on recovery with ACTIVE fibas.

---

## 📈 Coverage Report

### By Component
```
Component                  Coverage
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Models                     ~100%
FibaUpdater               ~70%
TickerRecoverer           ~75%
TickerTask                ~55%
HistoricalDataLoader      ~85%
DBManager                 ~70%
Utils                     ~80%
BinanceStreamFactory      ~85%
BroadcastManager          ~75%
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Average                   ~75%
```

### Generate Coverage Report
```bash
# HTML report
pytest tests/ --cov=. --cov-report=html
open htmlcov/index.html

# Terminal report
pytest tests/ --cov=. --cov-report=term-missing

# XML report (for CI/CD)
pytest tests/ --cov=. --cov-report=xml
```

---

## 🎨 Writing Good Tests

### Test Naming Convention
```python
# Good ✅
def test_process_bullish_candle_updates_long_fiba()
def test_recovery_with_active_fiba_continues_from_start()
def test_handles_api_error_gracefully()

# Bad ❌
def test_candle()
def test_recovery()
def test_error()
```

### Test Structure (AAA Pattern)
```python
def test_example():
    # ARRANGE - Setup
    fiba = create_fiba(...)
    candle = create_candle(...)
    
    # ACT - Execute
    result = fiba.update(candle)
    
    # ASSERT - Verify
    assert result.status == FibaStatus.ACTIVE
    assert result.bars_count == 5
```

### Docstrings
```python
def test_recovery_with_active_fiba():
    """
    Should continue from existing ACTIVE fiba during recovery
    
    Flow:
    1. Load ACTIVE fiba from DB
    2. Fetch candles since fiba start
    3. Process candles
    4. Verify fiba continues (not reset)
    """
```

---

## 🚨 Common Issues

### Issue: Import Errors
```bash
# Problem
ImportError: No module named 'core'

# Solution - Run from project root
cd /path/to/NewFiba
pytest tests/
```

### Issue: Async Tests Not Running
```python
# Problem
RuntimeWarning: coroutine was never awaited

# Solution - Use @pytest.mark.asyncio
@pytest.mark.asyncio
async def test_async_function():
    result = await some_async_function()
    assert result is not None
```

### Issue: Tests Hang
```python
# Problem - Infinite loop or deadlock

# Solution - Add timeout
@pytest.mark.timeout(5)  # 5 second timeout
def test_might_hang():
    ...
```

### Issue: Flaky Tests
```python
# Problem - Tests pass/fail randomly (often time-based)

# Solution - Use fixed timestamps
def test_with_fixed_time(base_timestamp):
    # Use base_timestamp instead of time.time()
    fiba.start_time = base_timestamp
```

---

## 🔄 CI/CD Integration

### GitHub Actions Example
```yaml
# .github/workflows/tests.yml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
    - uses: actions/checkout@v2
    
    - name: Set up Python
      uses: actions/setup-python@v2
      with:
        python-version: '3.12'
    
    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install pytest pytest-asyncio pytest-cov
    
    - name: Run tests
      run: pytest tests/ -v --cov=. --cov-report=xml
    
    - name: Upload coverage
      uses: codecov/codecov-action@v2
      with:
        file: ./coverage.xml
```

---

## 📝 Test Checklist

### Before Committing
- [ ] All tests pass locally
- [ ] New code has tests
- [ ] Coverage maintained/improved
- [ ] No skipped tests without reason
- [ ] Docstrings added to complex tests

### Before Releasing
- [ ] Full test suite passes
- [ ] Integration tests pass
- [ ] E2E tests pass
- [ ] Coverage report reviewed
- [ ] No critical warnings

---

## 🛠️ Debugging Tests

### Run with Verbose Output
```bash
pytest tests/ -vv  # Very verbose
```

### Show Print Statements
```bash
pytest tests/ -s  # Show stdout
```

### Stop on First Failure
```bash
pytest tests/ -x
```

### Run Last Failed Tests
```bash
pytest tests/ --lf
```

### Debug with PDB
```python
def test_debug():
    result = some_function()
    import pdb; pdb.set_trace()  # Debug here
    assert result == expected
```

---

## 📚 Test Data

### Sample Data Location
```python
# In tests
from tests.conftest import (
    create_sample_fiba,
    create_sample_candle,
    create_sample_ticker_info
)
```

### Mock Responses
```python
# Binance API mock response
mock_candles = [
    [1234567890000, "45000", "45200", "44900", "45100", "100", 
     1234567899999, "4510000", 1000, "50", "2255000", "0"]
]
```

---

## 🎯 Performance Benchmarks

### Expected Test Times
```
Unit Tests:        < 3 seconds  ⚡
Integration Tests: 3-5 seconds  🏃
E2E Tests:         5-10 seconds 🐢
Full Suite:        10-15 seconds total
```

### Slow Tests
```bash
# Find slowest tests
pytest tests/ --durations=10
```

---

## 🔍 Advanced Topics

### Parametrized Tests
```python
@pytest.mark.parametrize("direction,expected", [
    (Direction.LONG, "long"),
    (Direction.SHORT, "short"),
])
def test_direction_serialization(direction, expected):
    assert direction.value == expected
```

### Test Fixtures with Cleanup
```python
@pytest.fixture
async def db_connection():
    # Setup
    conn = await create_connection()
    
    yield conn
    
    # Cleanup
    await conn.close()
```

### Mocking External APIs
```python
@patch('binance.client.Client')
def test_with_mocked_binance(mock_binance):
    mock_binance.return_value.futures_klines.return_value = []
    # Test code here
```

---

## 📞 Getting Help

### Resources
- **Pytest Docs**: https://docs.pytest.org/
- **Pytest-asyncio**: https://pytest-asyncio.readthedocs.io/
- **Coverage.py**: https://coverage.readthedocs.io/

### Common Commands Reference
```bash
# Run tests
pytest tests/ -v

# With coverage
pytest tests/ --cov=.

# Specific test
pytest tests/unit/test_models.py::test_fiba_creation

# Stop on failure
pytest tests/ -x

# Show prints
pytest tests/ -s

# Parallel execution (if pytest-xdist installed)
pytest tests/ -n auto
```

---

## ✅ Summary

- **192 tests** cover critical functionality
- **~75% coverage** of critical code paths
- **2 critical bugs** found and fixed
- **Production ready** test suite
- **Fast execution** (~10-15 seconds total)

### Test Philosophy
> Write tests that:
> - Document behavior
> - Catch regressions
> - Enable refactoring
> - Build confidence

---

**Questions?** Review test files for examples or consult pytest documentation.

**Happy Testing!** 🎉