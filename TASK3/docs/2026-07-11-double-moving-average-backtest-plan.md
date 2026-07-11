# Double Moving Average Backtest Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an executed, reproducible Jupyter Notebook and a self-contained offline HTML dashboard for a no-lookahead 5/15 double-moving-average strategy on the existing 10-stock Yahoo Finance snapshot.

**Architecture:** A pure Python strategy module owns the reference data validation, signal, execution, trade-ledger, benchmark, and metric logic. A dependency-free JavaScript core mirrors the same interfaces for browser recomputation and Node parity tests; build scripts embed the fixed snapshot, JavaScript, CSS, and Plotly runtime into one HTML file and generate/execute the Notebook from deterministic source cells.

**Tech Stack:** Python 3.11/3.12, pandas 3.0, NumPy through pandas, Plotly 6.x, nbformat/nbclient, pytest, vanilla JavaScript, Node.js 24.

## Global Constraints

- Input is `data/ten-stocks-3y/50812d4f557b1a3b1ecf86078036f5c4f505ba399c4917e7a62f1ea0da2aaaef/snapshots/fa0c54d02be274616d517ec7517932e1dd7ee09cf3fa610a07a2f78a78fa4d30/normalized.csv`.
- Defaults are short window 5, long window 15, initial capital CNY 100,000, one-way fee 0.10%, annual risk-free rate 0, and 252 annual trading days.
- A close-confirmed signal executes only at the next trading day's open; no same-day or future data may affect the signal.
- Trading is long-only, all-in/all-out, integer shares, no leverage, no shorting, and fees apply on both buy and sell.
- An open position is marked at the final close without a fictional exit; win rate uses closed round trips only.
- The HTML must be one offline file with no CDN or server dependency.
- Python and JavaScript dates/trade counts must match exactly; floating metrics must match at absolute tolerance `1e-9`.
- Existing TASK1/TASK2 artifacts and unrelated market-data acquisition behavior must remain unchanged.

## File Structure

- Create `src/market_data_pipeline/strategies/__init__.py`: public strategy exports.
- Create `src/market_data_pipeline/strategies/moving_average.py`: Python reference engine and result types.
- Create `tests/test_moving_average_strategy.py`: unit tests for data, signals, execution, fees, metrics, and benchmark.
- Create `web/double_ma_core.js`: environment-neutral JavaScript backtest core exported to Node and the browser.
- Create `web/double_ma_app.js`: DOM controls, Plotly figures, tables, empty/error states, and recomputation.
- Create `web/double_ma_dashboard.css`: dashboard design tokens, layout, responsiveness, focus, and reduced-motion rules.
- Create `tests/js/run_double_ma_core.mjs`: Node JSON-in/JSON-out wrapper around the JavaScript engine.
- Create `tests/test_double_ma_js_parity.py`: Python-to-JavaScript parity tests on synthetic and real data.
- Create `scripts/build_double_ma_dashboard.py`: embed snapshot, Plotly, core/app JavaScript, and CSS into the final HTML.
- Create `scripts/build_double_ma_notebook.py`: generate the reader-facing Notebook with deterministic cells.
- Create `notebooks/double-moving-average-backtest.ipynb`: executed analysis artifact.
- Create `outputs/double-moving-average-dashboard.html`: generated self-contained dashboard.
- Create `tests/test_double_ma_artifacts.py`: structural, execution, and offline-resource artifact tests.
- Modify `pyproject.toml`: add Plotly as an explicit runtime dependency.
- Modify `requirements.lock.txt`: pin the installed Plotly release.

---

### Task 1: Python reference strategy engine

**Files:**
- Create: `src/market_data_pipeline/strategies/__init__.py`
- Create: `src/market_data_pipeline/strategies/moving_average.py`
- Create: `tests/test_moving_average_strategy.py`

**Interfaces:**
- Consumes: normalized rows with `symbol`, `trade_date`, `open`, `close` and optional OHLCV columns.
- Produces: `StrategyParams`, `BacktestResult`, `validate_market_data(frame)`, `prepare_symbol(frame, symbol, params)`, `run_backtest(frame, symbol, params)`, and `summarize_universe(frame, params)`.

- [ ] **Step 1: Write failing validation and signal tests**

```python
import pandas as pd
import pytest

from market_data_pipeline.strategies.moving_average import (
    StrategyParams,
    prepare_symbol,
    validate_market_data,
)


def sample_frame(closes: list[float], opens: list[float] | None = None) -> pd.DataFrame:
    opens = opens or closes
    return pd.DataFrame({
        "symbol": "TEST",
        "trade_date": pd.date_range("2026-01-01", periods=len(closes), freq="D"),
        "open": opens,
        "close": closes,
    })


def test_rejects_duplicate_symbol_date() -> None:
    frame = pd.concat([sample_frame([10]), sample_frame([10])], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate"):
        validate_market_data(frame)


def test_marks_cross_and_never_signals_before_long_window() -> None:
    prepared = prepare_symbol(
        sample_frame([5, 4, 3, 4, 6, 7]),
        "TEST",
        StrategyParams(short_window=2, long_window=3),
    )
    assert not prepared.loc[:1, "signal"].any()
    assert prepared.loc[4, "signal"] == 1
```

- [ ] **Step 2: Run the focused tests and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_moving_average_strategy.py -v`

Expected: collection fails because `market_data_pipeline.strategies.moving_average` does not exist.

- [ ] **Step 3: Add parameter/result types, validation, and signal preparation**

```python
@dataclass(frozen=True)
class StrategyParams:
    short_window: int = 5
    long_window: int = 15
    initial_capital: float = 100_000.0
    fee_rate: float = 0.001
    annual_risk_free_rate: float = 0.0
    annual_trading_days: int = 252

    def __post_init__(self) -> None:
        if self.short_window < 1 or self.long_window <= self.short_window:
            raise ValueError("long_window must be greater than short_window >= 1")
        if self.initial_capital <= 0 or not 0 <= self.fee_rate < 1:
            raise ValueError("initial_capital and fee_rate are invalid")


def prepare_symbol(frame: pd.DataFrame, symbol: str, params: StrategyParams) -> pd.DataFrame:
    data = validate_market_data(frame)
    data = data.loc[data["symbol"] == symbol].sort_values("trade_date").reset_index(drop=True)
    if data.empty:
        raise ValueError(f"unknown symbol: {symbol}")
    data["short_ma"] = data["close"].rolling(params.short_window).mean()
    data["long_ma"] = data["close"].rolling(params.long_window).mean()
    bullish = data["short_ma"] > data["long_ma"]
    data["signal"] = 0
    data.loc[bullish & ~bullish.shift(1, fill_value=False), "signal"] = 1
    data.loc[~bullish & bullish.shift(1, fill_value=False) & data["long_ma"].notna(), "signal"] = -1
    return data
```

- [ ] **Step 4: Run tests and verify GREEN**

Run: `.venv\Scripts\python.exe -m pytest tests/test_moving_average_strategy.py -v`

Expected: validation and signal tests pass.

- [ ] **Step 5: Add failing execution, fee, and no-lookahead tests**

```python
def test_signal_executes_at_next_open_with_integer_shares_and_fee() -> None:
    result = run_backtest(
        sample_frame([5, 4, 3, 4, 6, 7], [5, 4, 3, 4, 10, 12]),
        "TEST",
        StrategyParams(short_window=2, long_window=3, initial_capital=100, fee_rate=0.01),
    )
    buy = result.trades.iloc[0]
    assert buy["signal_date"] == pd.Timestamp("2026-01-05")
    assert buy["trade_date"] == pd.Timestamp("2026-01-06")
    assert buy["price"] == 12
    assert buy["shares"] == 8
    assert buy["fee"] == pytest.approx(0.96)
    assert result.equity.iloc[-1]["cash"] == pytest.approx(3.04)


def test_open_position_is_marked_not_force_sold() -> None:
    result = run_backtest(sample_frame([5, 4, 3, 4, 6, 7]), "TEST", StrategyParams(2, 3))
    assert list(result.trades["side"]) == ["BUY"]
    assert result.metrics["win_rate"] is None
    assert result.open_position is True
```

- [ ] **Step 6: Verify execution tests fail because `run_backtest` is missing**

Run: `.venv\Scripts\python.exe -m pytest tests/test_moving_average_strategy.py -v`

Expected: FAIL at import or call of `run_backtest`.

- [ ] **Step 7: Implement next-open account simulation and metrics**

```python
@dataclass
class BacktestResult:
    symbol: str
    params: StrategyParams
    series: pd.DataFrame
    equity: pd.DataFrame
    trades: pd.DataFrame
    metrics: dict[str, float | int | None]
    benchmark: pd.DataFrame
    benchmark_metrics: dict[str, float | int | None]
    open_position: bool


def calculate_metrics(equity: pd.Series, params: StrategyParams, closed_pnls: list[float], fills: int) -> dict:
    returns = equity.pct_change().dropna()
    years = max((len(equity) - 1) / params.annual_trading_days, 1 / params.annual_trading_days)
    cumulative = equity.iloc[-1] / params.initial_capital - 1
    annual_return = (equity.iloc[-1] / params.initial_capital) ** (1 / years) - 1
    volatility = returns.std(ddof=1) * params.annual_trading_days ** 0.5 if len(returns) > 1 else 0.0
    daily_rf = (1 + params.annual_risk_free_rate) ** (1 / params.annual_trading_days) - 1
    sharpe = ((returns.mean() - daily_rf) / returns.std(ddof=1) * params.annual_trading_days ** 0.5
              if len(returns) > 1 and returns.std(ddof=1) > 0 else None)
    drawdown = equity / equity.cummax() - 1
    return {"cumulative_return": cumulative, "annual_return": annual_return,
            "annual_volatility": volatility, "sharpe": sharpe,
            "max_drawdown": drawdown.min(),
            "win_rate": (sum(pnl > 0 for pnl in closed_pnls) / len(closed_pnls)) if closed_pnls else None,
            "fill_count": fills, "round_trip_count": len(closed_pnls)}
```

`run_backtest` must queue each day's `signal` and execute it only on index `i + 1` at `open`, keep cash non-negative, store BUY/SELL ledger rows, and compute a same-start buy-and-hold benchmark.

- [ ] **Step 8: Run strategy tests and the existing suite**

Run: `.venv\Scripts\python.exe -m pytest tests/test_moving_average_strategy.py -v`

Expected: all new tests pass.

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: existing and new tests pass with zero failures.

- [ ] **Step 9: Commit the Python engine**

```powershell
git add src/market_data_pipeline/strategies tests/test_moving_average_strategy.py
git commit -m "feat: add no-lookahead moving average backtest"
```

### Task 2: JavaScript engine and cross-language parity

**Files:**
- Create: `web/double_ma_core.js`
- Create: `tests/js/run_double_ma_core.mjs`
- Create: `tests/test_double_ma_js_parity.py`

**Interfaces:**
- Consumes: JSON rows using ISO `trade_date` strings and a camelCase parameter object.
- Produces: `DoubleMA.validateParams`, `DoubleMA.prepareSymbol`, `DoubleMA.runBacktest`, and `DoubleMA.summarizeUniverse`; `runBacktest` returns JSON with `series`, `equity`, `trades`, `metrics`, `benchmark`, `benchmarkMetrics`, and `openPosition`.

- [ ] **Step 1: Write a failing Node smoke/parity test**

```python
def run_js(payload: dict) -> dict:
    completed = subprocess.run(
        [NODE, ROOT / "tests/js/run_double_ma_core.mjs"],
        input=json.dumps(payload), text=True, capture_output=True, check=True,
    )
    return json.loads(completed.stdout)


def test_javascript_executes_signal_on_same_next_open_as_python() -> None:
    frame = sample_parity_frame()
    params = StrategyParams(short_window=2, long_window=3, initial_capital=100, fee_rate=0.01)
    py = run_backtest(frame, "TEST", params)
    js = run_js({"rows": json.loads(frame.to_json(orient="records", date_format="iso")),
                 "symbol": "TEST", "params": params_to_js(params)})
    assert js["trades"][0]["tradeDate"][:10] == py.trades.iloc[0]["trade_date"].date().isoformat()
    assert js["trades"][0]["shares"] == int(py.trades.iloc[0]["shares"])
    assert js["metrics"]["cumulativeReturn"] == pytest.approx(py.metrics["cumulative_return"], abs=1e-9)
```

- [ ] **Step 2: Run and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_double_ma_js_parity.py -v`

Expected: FAIL because the Node wrapper/core files do not exist.

- [ ] **Step 3: Implement the dependency-free JavaScript core**

```javascript
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.DoubleMA = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";
  function rollingMean(values, window) {
    const out = Array(values.length).fill(null);
    let sum = 0;
    for (let i = 0; i < values.length; i += 1) {
      sum += values[i];
      if (i >= window) sum -= values[i - window];
      if (i >= window - 1) out[i] = sum / window;
    }
    return out;
  }
  function runBacktest(rows, symbol, params) {
    validateParams(params);
    const series = prepareSymbol(rows, symbol, params);
    let cash = params.initialCapital;
    let shares = 0;
    let entry = null;
    const trades = [];
    const equity = series.map((row) => ({ tradeDate: row.tradeDate, cash, shares, equity: cash }));
    for (let i = 0; i < series.length - 1; i += 1) {
      const signalRow = series[i];
      const fillRow = series[i + 1];
      if (signalRow.signal === 1 && shares === 0) {
        const quantity = Math.floor(cash / (fillRow.open * (1 + params.feeRate)));
        if (quantity > 0) {
          const fee = quantity * fillRow.open * params.feeRate;
          cash -= quantity * fillRow.open + fee;
          shares = quantity;
          entry = { signalDate: signalRow.tradeDate, tradeDate: fillRow.tradeDate,
                    price: fillRow.open, shares: quantity, fee };
          trades.push({ ...entry, side: "BUY" });
        }
      } else if (signalRow.signal === -1 && shares > 0) {
        const fee = shares * fillRow.open * params.feeRate;
        const proceeds = shares * fillRow.open - fee;
        cash += proceeds;
        trades.push({ signalDate: signalRow.tradeDate, tradeDate: fillRow.tradeDate,
                      side: "SELL", price: fillRow.open, shares, fee,
                      netPnl: proceeds - entry.shares * entry.price - entry.fee });
        shares = 0;
        entry = null;
      }
      equity[i + 1] = { tradeDate: fillRow.tradeDate, cash, shares,
                        equity: cash + shares * fillRow.close };
    }
    const metrics = calculateMetrics(equity, trades, params);
    const benchmark = runBenchmark(series, params);
    return { symbol, params, series, equity, trades, metrics,
             benchmark: benchmark.equity, benchmarkMetrics: benchmark.metrics,
             openPosition: shares > 0 };
  }
  return { rollingMean, runBacktest, prepareSymbol, summarizeUniverse, validateParams };
});
```

The implementation must use sample standard deviation, compound daily risk-free conversion, integer floor sizing, and `null` for undefined Sharpe/win rate.

- [ ] **Step 4: Add the Node JSON wrapper**

```javascript
import fs from "node:fs";
import vm from "node:vm";
const source = fs.readFileSync(new URL("../../web/double_ma_core.js", import.meta.url), "utf8");
const context = { console };
vm.createContext(context);
vm.runInContext(source, context);
const payload = JSON.parse(fs.readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(context.DoubleMA.runBacktest(payload.rows, payload.symbol, payload.params)));
```

- [ ] **Step 5: Run synthetic parity and fix until GREEN**

Run: `.venv\Scripts\python.exe -m pytest tests/test_double_ma_js_parity.py -v`

Expected: all synthetic parity tests pass.

- [ ] **Step 6: Add real-data 10-stock default parity**

The test loads the fixed CSV, runs both engines for every symbol at 5/15, asserts exact signal/trade dates and counts, and compares cumulative return, annual return, volatility, Sharpe, max drawdown, win rate, and benchmark return at `abs=1e-9`.

- [ ] **Step 7: Run parity and full tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_double_ma_js_parity.py -v`

Expected: 10-stock parity passes.

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: zero failures.

- [ ] **Step 8: Commit the JavaScript core**

```powershell
git add web/double_ma_core.js tests/js/run_double_ma_core.mjs tests/test_double_ma_js_parity.py
git commit -m "feat: mirror moving average backtest in javascript"
```

### Task 3: Self-contained interactive HTML dashboard

**Files:**
- Create: `web/double_ma_app.js`
- Create: `web/double_ma_dashboard.css`
- Create: `scripts/build_double_ma_dashboard.py`
- Create: `outputs/double-moving-average-dashboard.html`
- Modify: `pyproject.toml`
- Modify: `requirements.lock.txt`
- Create: `tests/test_double_ma_artifacts.py`

**Interfaces:**
- Consumes: `window.DOUBLE_MA_DATA`, `window.DoubleMA`, and DOM elements with stable IDs.
- Produces: one offline HTML artifact and `window.DoubleMAApp.recompute()` for browser automation.

- [ ] **Step 1: Write failing dashboard artifact tests**

```python
def test_dashboard_is_self_contained_and_has_required_controls() -> None:
    html = DASHBOARD.read_text(encoding="utf-8")
    assert "https://" not in html and "http://" not in html
    for control_id in ["symbol", "start-date", "end-date", "short-window", "long-window",
                       "initial-capital", "fee-rate", "risk-free-rate", "reset"]:
        assert f'id="{control_id}"' in html
    assert "window.DOUBLE_MA_DATA" in html
    assert "plotly.js" in html.lower()


def test_dashboard_embeds_all_ten_symbols() -> None:
    html = DASHBOARD.read_text(encoding="utf-8")
    for symbol in EXPECTED_SYMBOLS:
        assert symbol in html
```

- [ ] **Step 2: Run and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_double_ma_artifacts.py -v`

Expected: FAIL because the dashboard does not exist.

- [ ] **Step 3: Add Plotly dependency and install the locked version**

Add `"plotly>=6,<7"` to `pyproject.toml`; install the resolved release in `.venv`; record its exact `plotly==X.Y.Z` version in `requirements.lock.txt`.

Run: `.venv\Scripts\python.exe -m pip install "plotly>=6,<7"`

Expected: Plotly installs successfully and `.venv\Scripts\python.exe -c "import plotly; print(plotly.__version__)"` prints the pinned version.

- [ ] **Step 4: Implement the subject-specific CSS and semantic HTML shell**

Define tokens `--ink: #10233f`, `--paper: #edf2f6`, `--panel: #f8fafc`, `--buy: #008f7a`, `--sell: #d94b4b`, and `--muted: #64748b`; use a two-column control/main layout above 960px, single column below, tabular numeric typography, visible `:focus-visible`, and `@media (prefers-reduced-motion: reduce)`.

The build script must create semantic sections for `controls`, `metrics`, `price-chart`, `equity-chart`, `drawdown-chart`, `trade-table`, `universe-table`, `methodology`, and `status`.

- [ ] **Step 5: Implement dashboard recomputation and Plotly figures**

```javascript
function readParams() {
  return {
    shortWindow: Number(document.querySelector("#short-window").value),
    longWindow: Number(document.querySelector("#long-window").value),
    initialCapital: Number(document.querySelector("#initial-capital").value),
    feeRate: Number(document.querySelector("#fee-rate").value) / 100,
    annualRiskFreeRate: Number(document.querySelector("#risk-free-rate").value) / 100,
    annualTradingDays: 252
  };
}

function recompute() {
  try {
    const result = DoubleMA.runBacktest(window.DOUBLE_MA_DATA, selectedSymbol(), readParams(), selectedDates());
    renderMetrics(result);
    renderPriceChart(result);
    renderEquityChart(result);
    renderDrawdownChart(result);
    renderTrades(result);
    renderUniverse(DoubleMA.summarizeUniverse(window.DOUBLE_MA_DATA, readParams(), selectedDates()));
    showStatus("");
  } catch (error) {
    showStatus(error.message);
  }
}
```

Use Plotly scatter traces for close/short/long and triangle-up/triangle-down markers for fills; use strategy and benchmark lines for equity; use a filled negative-area trace for drawdown. Set `displaylogo: false`, responsive sizing, Chinese labels, and accessible chart descriptions.

- [ ] **Step 6: Build the single HTML**

`build_double_ma_dashboard.py` must read the CSV, serialize only the needed columns as compact JSON, call `plotly.offline.get_plotlyjs()`, read the core/app/CSS sources, escape `</script>`, and write `outputs/double-moving-average-dashboard.html` using UTF-8.

Run: `.venv\Scripts\python.exe scripts/build_double_ma_dashboard.py`

Expected: output reports 10 symbols, 7,280 rows, and an HTML file larger than the embedded Plotly runtime.

- [ ] **Step 7: Run artifact tests and full suite**

Run: `.venv\Scripts\python.exe -m pytest tests/test_double_ma_artifacts.py -v`

Expected: dashboard tests pass.

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: zero failures.

- [ ] **Step 8: Commit the dashboard**

```powershell
git add pyproject.toml requirements.lock.txt web scripts/build_double_ma_dashboard.py outputs/double-moving-average-dashboard.html tests/test_double_ma_artifacts.py
git commit -m "feat: add self-contained moving average dashboard"
```

### Task 4: Reproducible executed Notebook

**Files:**
- Create: `scripts/build_double_ma_notebook.py`
- Create: `notebooks/double-moving-average-backtest.ipynb`
- Modify: `tests/test_double_ma_artifacts.py`

**Interfaces:**
- Consumes: the fixed CSV and Python strategy module.
- Produces: a valid executed Notebook with `tl;dr`, `Context & Methods`, `Data`, `Results`, and `Takeaways` sections.

- [ ] **Step 1: Add a failing Notebook structure/execution test**

```python
def test_double_ma_notebook_is_valid_executed_and_reader_facing() -> None:
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(notebook)
    markdown = "\n".join(cell.source for cell in notebook.cells if cell.cell_type == "markdown")
    for heading in ["## tl;dr", "## Context & Methods", "## Data", "## Results", "## Takeaways"]:
        assert heading in markdown
    code_cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
    assert code_cells and all(cell.execution_count is not None for cell in code_cells)
    assert not [o for c in code_cells for o in c.outputs if o.output_type == "error"]
```

- [ ] **Step 2: Run and verify RED**

Run: `.venv\Scripts\python.exe -m pytest tests/test_double_ma_artifacts.py::test_double_ma_notebook_is_valid_executed_and_reader_facing -v`

Expected: FAIL because the Notebook does not exist.

- [ ] **Step 3: Generate focused source cells**

Use `nbformat.v4` to create cells for: root discovery and imports; visible defaults; data contract checks; formulas and no-lookahead explanation; one selected stock backtest; three Plotly figures; 10-stock summary; executed numeric `tl;dr`; limitations and reproducibility commands.

The parameter cell must expose exactly:

```python
DATA_PATH = PROJECT_ROOT / "data/ten-stocks-3y/50812d4f557b1a3b1ecf86078036f5c4f505ba399c4917e7a62f1ea0da2aaaef/snapshots/fa0c54d02be274616d517ec7517932e1dd7ee09cf3fa610a07a2f78a78fa4d30/normalized.csv"
SELECTED_SYMBOL = "600519.SH"
PARAMS = StrategyParams(short_window=5, long_window=15, initial_capital=100_000,
                        fee_rate=0.001, annual_risk_free_rate=0.0)
```

- [ ] **Step 4: Build and execute top-to-bottom**

Run: `.venv\Scripts\python.exe scripts/build_double_ma_notebook.py`

Run: `.venv\Scripts\python.exe -m jupyter nbconvert --execute --to notebook --inplace --ExecutePreprocessor.timeout=180 notebooks/double-moving-average-backtest.ipynb`

Expected: both commands exit 0; all code cells have execution counts and no error output.

- [ ] **Step 5: Inspect outputs and finalize evidence-backed summary cells**

Read the executed 10-stock table and write concrete default-parameter findings into `tl;dr` and `Takeaways`; do not claim out-of-sample validity. Rebuild and re-execute after updating the generator so the Notebook remains reproducible.

- [ ] **Step 6: Run Notebook artifact and full tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_double_ma_artifacts.py -v`

Expected: Notebook and dashboard artifact tests pass.

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: zero failures.

- [ ] **Step 7: Commit the Notebook**

```powershell
git add scripts/build_double_ma_notebook.py notebooks/double-moving-average-backtest.ipynb tests/test_double_ma_artifacts.py
git commit -m "feat: add executed moving average strategy notebook"
```

### Task 5: Browser QA, requirements audit, and final verification

**Files:**
- Modify only when a browser or execution check reproduces a defect: `web/double_ma_app.js`, `web/double_ma_dashboard.css`, `scripts/build_double_ma_dashboard.py`, `scripts/build_double_ma_notebook.py`
- Regenerate: `outputs/double-moving-average-dashboard.html`, `notebooks/double-moving-average-backtest.ipynb`

**Interfaces:**
- Consumes: all earlier deliverables and the design spec acceptance criteria.
- Produces: verified final artifacts and a clean worktree.

- [ ] **Step 1: Run the complete automated verification set**

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: zero failures.

Run: `.venv\Scripts\python.exe -m jupyter nbconvert --execute --to notebook --inplace --ExecutePreprocessor.timeout=180 notebooks/double-moving-average-backtest.ipynb`

Expected: exit 0.

Run: `.venv\Scripts\python.exe scripts/build_double_ma_dashboard.py`

Expected: exit 0 and deterministic output size/hash when inputs are unchanged.

- [ ] **Step 2: Open the local HTML in browser automation and exercise controls**

Verify default 600519.SH at 5/15, then change symbol, start/end dates, windows to 10/30, fee to 0.25%, and initial capital. Confirm metric values, Plotly traces, trade rows, and 10-stock table update; set an invalid 30/10 window and confirm a specific error replaces stale metrics.

- [ ] **Step 3: Capture desktop and narrow-screen screenshots and critique**

At approximately 1440×1000 and 390×844, check text encoding, contrast, focus states, table overflow, chart height, marker visibility, and absence of horizontal page overflow. Correct defects, rebuild, and repeat screenshots.

- [ ] **Step 4: Audit every acceptance criterion**

Confirm: executed Notebook; default 5/15; 10 stocks; next-open fills only; all seven requested metrics plus benchmark; price/MAs/signals; equity and drawdown; interactive date/windows/fees; self-contained offline HTML; Python/JavaScript parity.

- [ ] **Step 5: Run final clean verification and inspect version control**

Run: `.venv\Scripts\python.exe -m pytest -q`

Run: `git diff --check`

Run: `git status --short`

Expected: tests pass, diff check is clean, and status contains only intentional final changes.

- [ ] **Step 6: Commit QA fixes if any**

```powershell
git add web scripts outputs notebooks tests pyproject.toml requirements.lock.txt
git commit -m "test: verify moving average artifacts end to end"
```

If there are no QA changes, do not create an empty commit.
