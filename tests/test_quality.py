from __future__ import annotations

import pandas as pd
import pytest

from market_data_pipeline.errors import DataQualityError
from market_data_pipeline.models import MarketDataRequest, QualityConfig
from market_data_pipeline.quality import validate_market_data


def request() -> MarketDataRequest:
    return MarketDataRequest.model_validate(
        {
            "asset_type": "stock",
            "dataset": "ohlcv",
            "symbols": ["600519.SH"],
            "frequency": "1d",
            "start_date": "2025-07-04",
            "end_date": "2025-07-10",
            "adjustment": "none",
            "fields": ["open", "high", "low", "close", "volume", "turnover"],
        }
    )


def valid_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "symbol": ["600519.SH", "600519.SH"],
            "trade_date": pd.to_datetime(["2025-07-04", "2025-07-07"]),
            "open": [1.0, 2.0],
            "high": [2.0, 3.0],
            "low": [0.5, 1.5],
            "close": [1.5, 2.5],
            "pre_close": [1.0, 1.5],
            "change": [0.5, 1.0],
            "pct_change": [50.0, 66.6],
            "volume": [100.0, 200.0],
            "turnover": [1000.0, 2000.0],
        }
    )


def test_quality_report_records_bounds_and_passed_checks() -> None:
    report = validate_market_data(valid_frame(), request(), QualityConfig())
    assert report["status"] == "passed"
    assert report["row_count"] == 2
    assert report["actual_start_date"] == "2025-07-04"
    assert {check["name"] for check in report["checks"]} == {
        "non_empty",
        "unique_symbol_trade_date",
        "core_null_rate",
        "requested_date_bounds",
        "requested_symbols",
    }


@pytest.mark.parametrize("problem", ["empty", "duplicate", "null", "out_of_bounds", "unknown_symbol"])
def test_quality_failures_stop_pipeline(problem: str) -> None:
    frame = valid_frame()
    if problem == "empty":
        frame = frame.iloc[0:0]
    elif problem == "duplicate":
        frame = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
    elif problem == "null":
        frame.loc[0, "close"] = None
    elif problem == "out_of_bounds":
        frame.loc[0, "trade_date"] = pd.Timestamp("2025-07-03")
    else:
        frame.loc[0, "symbol"] = "000001.SZ"
    with pytest.raises(DataQualityError):
        validate_market_data(frame, request(), QualityConfig())
