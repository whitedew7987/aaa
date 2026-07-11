from __future__ import annotations

from pathlib import Path
import re

import nbformat


ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = ROOT / "output" / "double-moving-average-dashboard.html"
NOTEBOOK = ROOT / "notebook" / "double-moving-average-backtest.ipynb"
EXPECTED_SYMBOLS = {
    "000333.SZ",
    "002557.SZ",
    "300413.SZ",
    "300750.SZ",
    "600276.SH",
    "600519.SH",
    "600900.SH",
    "601088.SH",
    "601318.SH",
    "688981.SH",
}


def test_dashboard_is_self_contained_and_has_required_controls() -> None:
    html = DASHBOARD.read_text(encoding="utf-8")
    assert not re.search(r"<(?:script|link)[^>]+(?:src|href)=[\"']https?://", html)
    for control_id in [
        "symbol",
        "start-date",
        "end-date",
        "short-window",
        "long-window",
        "initial-capital",
        "fee-rate",
        "risk-free-rate",
        "reset",
    ]:
        assert f'id="{control_id}"' in html
    assert "window.DOUBLE_MA_DATA" in html
    assert "plotly.js" in html.lower()


def test_dashboard_embeds_all_ten_symbols_and_required_views() -> None:
    html = DASHBOARD.read_text(encoding="utf-8")
    assert EXPECTED_SYMBOLS.issubset(set(symbol for symbol in EXPECTED_SYMBOLS if symbol in html))
    for view_id in [
        "metrics",
        "price-chart",
        "equity-chart",
        "drawdown-chart",
        "trade-table",
        "universe-table",
        "methodology",
        "status",
    ]:
        assert f'id="{view_id}"' in html


def test_double_ma_notebook_is_valid_executed_and_reader_facing() -> None:
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(notebook)
    markdown = "\n".join(
        cell.source for cell in notebook.cells if cell.cell_type == "markdown"
    )
    for heading in [
        "## tl;dr",
        "## Context & Methods",
        "## Data",
        "## Results",
        "## Takeaways",
    ]:
        assert heading in markdown
    code_cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
    assert code_cells
    assert all(cell.execution_count is not None for cell in code_cells)
    assert not [
        output
        for cell in code_cells
        for output in cell.outputs
        if output.output_type == "error"
    ]
