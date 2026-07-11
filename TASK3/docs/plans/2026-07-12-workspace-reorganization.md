# Workspace Reorganization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorganize `D:\BA工作坊` so its only visible business directories are `TASK1`, `TASK2`, `TASK3`, and `通用数据获取`, while keeping TASK3 and the reusable acquisition pipeline independently runnable.

**Architecture:** Promote verified files from the hidden `reproducible-market-data` worktree into two explicit sibling projects. `通用数据获取` owns reusable acquisition code and all snapshots; `TASK3` owns the moving-average engine, Notebook, offline HTML, and tests, and references the shared snapshot through a stable sibling path.

**Tech Stack:** PowerShell file operations, Python 3.12, pandas, pytest, nbformat/nbconvert, Plotly, vanilla JavaScript, Node.js 24.

## Global Constraints

- Do not delete or move `.git`, `.worktrees`, `.codex`, `.agents`, or `.local_ssh`.
- Preserve all current TASK1/TASK2 files, including the user's renamed PDF files.
- Use `D:\BA工作坊\.worktrees\reproducible-market-data` as a read-only source and fallback copy.
- Do not duplicate the 10-stock snapshot inside TASK3.
- Keep the no-lookahead rule: close-confirmed signals execute only at the next trading day's open.
- Excluding dot-prefixed system directories, the final top-level directory set must equal `TASK1`, `TASK2`, `TASK3`, and `通用数据获取`.
- Run tests before and after each path rewrite; do not remove the original root `index.html` until its TASK2 copy is verified byte-identical.

---

### Task 1: Create a failing final-layout check and inventory the source

**Files:**
- Create: `TASK3/tests/test_workspace_layout.py`

**Interfaces:**
- Consumes: `Path(__file__).resolve().parents[2]` as the BA workshop root.
- Produces: an executable acceptance test for exactly four visible business directories and the relocated TASK2 index.

- [ ] **Step 1: Write the layout test**

```python
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_root_has_exactly_four_visible_business_directories() -> None:
    visible = {path.name for path in ROOT.iterdir() if path.is_dir() and not path.name.startswith(".")}
    assert visible == {"TASK1", "TASK2", "TASK3", "通用数据获取"}


def test_business_index_is_under_task2() -> None:
    assert not (ROOT / "index.html").exists()
    assert (ROOT / "TASK2" / "index.html").is_file()
```

- [ ] **Step 2: Run the test and verify RED**

Run: `D:\BA工作坊\.worktrees\reproducible-market-data\.venv\Scripts\python.exe -m pytest TASK3/tests/test_workspace_layout.py -v`

Expected: FAIL because `通用数据获取` does not exist and root `index.html` still exists.

- [ ] **Step 3: Record source file hashes before copying**

Run PowerShell `Get-FileHash` for the normalized CSV, executed Notebook, offline HTML, Python engine, and root `index.html`; save the values in the execution log and compare them after mechanical copies.

### Task 2: Build the reusable acquisition project

**Files:**
- Create: `通用数据获取/configs/**`
- Create: `通用数据获取/data/**`
- Create: `通用数据获取/docs/data-acquisition-spec.md`
- Create: `通用数据获取/notebooks/market-data-acquisition.ipynb`
- Create: `通用数据获取/notebooks/market-data-10-stocks-3y.ipynb`
- Create: `通用数据获取/scripts/build_notebook.py`
- Create: `通用数据获取/scripts/generate_schema.py`
- Create: `通用数据获取/src/market_data_pipeline/**` excluding `strategies`
- Create: acquisition-only files under `通用数据获取/tests`
- Create: `通用数据获取/pyproject.toml`
- Create: `通用数据获取/requirements.lock.txt`
- Create: `通用数据获取/README.md`

**Interfaces:**
- Consumes: provider-neutral YAML specs and local/network adapters.
- Produces: normalized snapshots and manifests under `通用数据获取/data`.

- [ ] **Step 1: Mechanically copy acquisition-owned files**

Use `Copy-Item -LiteralPath` for individual files and `Copy-Item -Recurse` only after resolving and verifying both source and destination remain under `D:\BA工作坊`. Do not copy `.venv`, `.ipython`, `.pytest_cache`, `outputs`, `web`, TASK1, TASK2, or `market_data_pipeline/strategies`.

- [ ] **Step 2: Split project dependencies**

`通用数据获取/pyproject.toml` keeps package name `market-data-pipeline` with pandas, pydantic, PyYAML, and pyarrow. `requirements.lock.txt` keeps acquisition, Jupyter, JSON Schema, and pytest dependencies but removes Plotly and Narwhals.

- [ ] **Step 3: Add the acquisition README**

Document the purpose, directory map, fixed 10-stock spec, data provenance, and exact commands:

```powershell
cd D:\BA工作坊\通用数据获取
D:\BA工作坊\.worktrees\reproducible-market-data\.venv\Scripts\python.exe -m pytest -q
```

- [ ] **Step 4: Run acquisition tests**

Run from `通用数据获取`: `D:\BA工作坊\.worktrees\reproducible-market-data\.venv\Scripts\python.exe -m pytest -q`

Expected: all acquisition-only tests pass and no test imports `double_ma_backtest`.

### Task 3: Build the standalone TASK3 project

**Files:**
- Create: `TASK3/src/double_ma_backtest/__init__.py`
- Create: `TASK3/src/double_ma_backtest/engine.py`
- Create: `TASK3/scripts/build_double_ma_dashboard.py`
- Create: `TASK3/scripts/build_double_ma_notebook.py`
- Create: `TASK3/web/double_ma_core.js`
- Create: `TASK3/web/double_ma_app.js`
- Create: `TASK3/web/double_ma_dashboard.css`
- Create: `TASK3/tests/test_moving_average_strategy.py`
- Create: `TASK3/tests/test_double_ma_js_parity.py`
- Create: `TASK3/tests/test_double_ma_artifacts.py`
- Create: `TASK3/tests/js/run_double_ma_core.mjs`
- Create: `TASK3/pyproject.toml`
- Create: `TASK3/requirements.lock.txt`
- Create: `TASK3/README.md`
- Create: `TASK3/data说明.md`

**Interfaces:**
- Consumes: `TASK3/src/double_ma_backtest` and `通用数据获取/data/ten-stocks-3y/50812d4f557b1a3b1ecf86078036f5c4f505ba399c4917e7a62f1ea0da2aaaef/snapshots/fa0c54d02be274616d517ec7517932e1dd7ee09cf3fa610a07a2f78a78fa4d30/normalized.csv`.
- Produces: `TASK3/notebook/double-moving-average-backtest.ipynb` and `TASK3/output/double-moving-average-dashboard.html`.

- [ ] **Step 1: Copy TASK3-owned source and tests**

Copy the moving-average engine, JavaScript/CSS, build scripts, tests, and design/plan docs from the hidden worktree. Rename the Python package to `double_ma_backtest` without changing strategy formulas.

- [ ] **Step 2: Rewrite imports**

Replace:

```python
from market_data_pipeline.strategies.moving_average import StrategyParams, run_backtest
```

with:

```python
from double_ma_backtest.engine import StrategyParams, run_backtest
```

Export the same public names from `TASK3/src/double_ma_backtest/__init__.py`.

- [ ] **Step 3: Rewrite data and artifact paths**

All Python sources use:

```python
TASK3_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = TASK3_ROOT.parent / "通用数据获取" / "data" / "ten-stocks-3y" / REQUEST_HASH / "snapshots" / SNAPSHOT_ID / "normalized.csv"
```

Artifact outputs are `TASK3_ROOT / "notebook" / "double-moving-average-backtest.ipynb"` and `TASK3_ROOT / "output" / "double-moving-average-dashboard.html"`.

- [ ] **Step 4: Create TASK3 project metadata**

`TASK3/pyproject.toml` defines package `double-ma-backtest`, dependencies pandas and Plotly, package discovery under `src`, and pytest `pythonpath = ["src"]`, `testpaths = ["tests"]`.

- [ ] **Step 5: Add README and data provenance**

README contains quick-open links, parameter defaults, no-lookahead explanation, and exact build/test commands. `data说明.md` records the sibling CSV path, Yahoo Finance source, qfq adjustment, 7,280 rows, 10 symbols, and date range 2023-07-10 to 2026-07-10.

- [ ] **Step 6: Run focused tests before rebuilding artifacts**

Run from TASK3: `D:\BA工作坊\.worktrees\reproducible-market-data\.venv\Scripts\python.exe -m pytest tests/test_moving_average_strategy.py tests/test_double_ma_js_parity.py -q`

Expected: Python strategy and all 10-stock JavaScript parity tests pass.

### Task 4: Rebuild TASK3 artifacts from the new paths

**Files:**
- Generate: `TASK3/notebook/double-moving-average-backtest.ipynb`
- Generate: `TASK3/output/double-moving-average-dashboard.html`
- Modify if needed: TASK3 build scripts and artifact tests.

**Interfaces:**
- Consumes: sibling normalized CSV and TASK3 source files.
- Produces: executed Notebook and offline HTML with no dependency on the hidden worktree path.

- [ ] **Step 1: Build the HTML**

Run from TASK3: `D:\BA工作坊\.worktrees\reproducible-market-data\.venv\Scripts\python.exe scripts/build_double_ma_dashboard.py`

Expected: 7,280 rows, 10 symbols, one HTML under `output`.

- [ ] **Step 2: Build and execute the Notebook**

```powershell
D:\BA工作坊\.worktrees\reproducible-market-data\.venv\Scripts\python.exe scripts/build_double_ma_notebook.py
D:\BA工作坊\.worktrees\reproducible-market-data\.venv\Scripts\python.exe -m nbconvert --execute --to notebook --inplace --ExecutePreprocessor.timeout=180 notebook/double-moving-average-backtest.ipynb
```

Expected: all code cells execute with no error outputs.

- [ ] **Step 3: Run all TASK3 tests**

Run: `D:\BA工作坊\.worktrees\reproducible-market-data\.venv\Scripts\python.exe -m pytest -q`

Expected: all TASK3 tests pass, including offline resource and artifact execution checks.

### Task 5: Relocate the root index and audit the final structure

**Files:**
- Move: `index.html` to `TASK2/index.html`
- Verify: all files under TASK1, TASK2, TASK3, and 通用数据获取.

**Interfaces:**
- Consumes: the original root index and completed sibling projects.
- Produces: exactly four visible business directories at root.

- [ ] **Step 1: Verify the index destination is free and hash the source**

Require `TASK2/index.html` not to exist. Record SHA-256 for root `index.html`.

- [ ] **Step 2: Move the single file and verify its hash**

Use `Move-Item -LiteralPath 'D:\BA工作坊\index.html' -Destination 'D:\BA工作坊\TASK2\index.html'`; verify the destination hash equals the recorded source hash.

- [ ] **Step 3: Run the root-layout acceptance test**

Run: `D:\BA工作坊\.worktrees\reproducible-market-data\.venv\Scripts\python.exe -m pytest TASK3/tests/test_workspace_layout.py -v`

Expected: both root-layout tests pass.

- [ ] **Step 4: Run both project suites and inspect root**

Run acquisition tests from `通用数据获取`, TASK3 tests from `TASK3`, then list non-hidden root directories. Expected: both suites pass and the visible directory list is exactly the four approved names.

- [ ] **Step 5: Inspect Git status without touching existing TASK1/TASK2 changes**

Run Git with `-c safe.directory=D:/BA工作坊`; verify the user's existing renamed PDFs remain present and no hidden worktree paths were deleted.
