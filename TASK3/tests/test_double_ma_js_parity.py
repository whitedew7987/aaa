from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pandas as pd
import pytest

from double_ma_backtest.engine import StrategyParams, run_backtest


ROOT = Path(__file__).resolve().parents[1]
NODE = Path(
    r"C:\Users\white dew\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe"
)
RUNNER = ROOT / "tests" / "js" / "run_double_ma_core.mjs"
DATA = (
    ROOT.parent
    / "通用数据获取"
    / "data"
    / "ten-stocks-3y"
    / "50812d4f557b1a3b1ecf86078036f5c4f505ba399c4917e7a62f1ea0da2aaaef"
    / "snapshots"
    / "fa0c54d02be274616d517ec7517932e1dd7ee09cf3fa610a07a2f78a78fa4d30"
    / "normalized.csv"
)


def sample_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "symbol": "TEST",
            "trade_date": pd.date_range("2026-01-01", periods=9, freq="D"),
            "open": [5, 4, 3, 4, 10, 12, 5, 8, 9],
            "close": [5, 4, 3, 4, 6, 7, 5, 3, 2],
        }
    )


def params_to_js(params: StrategyParams) -> dict:
    return {
        "shortWindow": params.short_window,
        "longWindow": params.long_window,
        "initialCapital": params.initial_capital,
        "feeRate": params.fee_rate,
        "annualRiskFreeRate": params.annual_risk_free_rate,
        "annualTradingDays": params.annual_trading_days,
    }


def rows_to_js(frame: pd.DataFrame) -> list[dict]:
    return json.loads(
        frame.to_json(orient="records", date_format="iso", double_precision=15)
    )


def run_js(frame: pd.DataFrame, symbol: str, params: StrategyParams, **date_range: str) -> dict:
    completed = subprocess.run(
        [str(NODE), str(RUNNER)],
        input=json.dumps(
            {
                "rows": rows_to_js(frame),
                "symbol": symbol,
                "params": params_to_js(params),
                "dateRange": date_range,
            }
        ),
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(completed.stdout)


def test_javascript_executes_signal_on_same_next_open_as_python() -> None:
    frame = sample_frame()
    params = StrategyParams(short_window=2, long_window=3, initial_capital=100, fee_rate=0.01)
    python_result = run_backtest(frame, "TEST", params)
    javascript_result = run_js(frame, "TEST", params)
    assert javascript_result["trades"][0]["signalDate"] == "2026-01-05"
    assert javascript_result["trades"][0]["tradeDate"] == "2026-01-06"
    assert javascript_result["trades"][0]["shares"] == int(
        python_result.trades.iloc[0]["shares"]
    )
    assert javascript_result["metrics"]["cumulativeReturn"] == pytest.approx(
        python_result.metrics["cumulative_return"], abs=1e-9
    )


def test_javascript_window_warmup_matches_python() -> None:
    frame = sample_frame()
    params = StrategyParams(short_window=2, long_window=3, initial_capital=100)
    python_result = run_backtest(
        frame, "TEST", params, start_date="2026-01-05", end_date="2026-01-09"
    )
    javascript_result = run_js(
        frame, "TEST", params, startDate="2026-01-05", endDate="2026-01-09"
    )
    assert javascript_result["series"][0]["signal"] == 1
    assert javascript_result["metrics"]["finalEquity"] == pytest.approx(
        python_result.metrics["final_equity"], abs=1e-9
    )


def test_default_parameters_match_for_all_ten_stocks() -> None:
    frame = pd.read_csv(DATA, parse_dates=["trade_date"])
    params = StrategyParams()
    metric_pairs = {
        "cumulativeReturn": "cumulative_return",
        "annualReturn": "annual_return",
        "annualVolatility": "annual_volatility",
        "sharpe": "sharpe",
        "maxDrawdown": "max_drawdown",
        "winRate": "win_rate",
        "finalEquity": "final_equity",
        "excessReturn": "excess_return",
    }
    for symbol in sorted(frame["symbol"].unique()):
        python_result = run_backtest(frame, symbol, params)
        javascript_result = run_js(frame, symbol, params)
        assert [row["signalDate"] for row in javascript_result["trades"]] == [
            value.date().isoformat() for value in python_result.trades["signal_date"]
        ]
        assert [row["tradeDate"] for row in javascript_result["trades"]] == [
            value.date().isoformat() for value in python_result.trades["trade_date"]
        ]
        assert javascript_result["metrics"]["fillCount"] == python_result.metrics["fill_count"]
        for js_name, py_name in metric_pairs.items():
            js_value = javascript_result["metrics"][js_name]
            py_value = python_result.metrics[py_name]
            if py_value is None:
                assert js_value is None
            else:
                assert js_value == pytest.approx(py_value, abs=1e-9), (
                    symbol,
                    js_name,
                    js_value,
                    py_value,
                )
        assert javascript_result["benchmarkMetrics"]["cumulativeReturn"] == pytest.approx(
            python_result.benchmark_metrics["cumulative_return"], abs=1e-9
        )
