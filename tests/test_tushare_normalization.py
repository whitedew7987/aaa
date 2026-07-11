from __future__ import annotations

import pandas as pd
import pytest

from market_data_pipeline.adapters.base import RawBatch
from market_data_pipeline.adapters.tushare import TushareMcpAdapter
from market_data_pipeline.models import MarketDataRequest


def request(adjustment: str) -> MarketDataRequest:
    return MarketDataRequest.model_validate(
        {
            "asset_type": "stock",
            "dataset": "ohlcv",
            "symbols": ["000001.SZ"],
            "frequency": "1d",
            "start_date": "2025-01-02",
            "end_date": "2025-01-03",
            "adjustment": adjustment,
            "fields": ["open", "high", "low", "close", "volume", "turnover"],
        }
    )


def raw_batch() -> RawBatch:
    return RawBatch(
        records=[
            {
                "ts_code": "000001.SZ",
                "trade_date": "20250103",
                "open": 20.0,
                "high": 22.0,
                "low": 19.0,
                "close": 21.0,
                "pre_close": 20.0,
                "change": 1.0,
                "pct_chg": 5.0,
                "vol": 10.0,
                "amount": 2.5,
            },
            {
                "ts_code": "000001.SZ",
                "trade_date": "20250102",
                "open": 10.0,
                "high": 11.0,
                "low": 9.0,
                "close": 10.0,
                "pre_close": 9.5,
                "change": 0.5,
                "pct_chg": 5.2632,
                "vol": 5.0,
                "amount": 1.0,
            },
        ],
        adjustment_records=[
            {"ts_code": "000001.SZ", "trade_date": "20250102", "adj_factor": 1.0},
            {"ts_code": "000001.SZ", "trade_date": "20250103", "adj_factor": 2.0},
        ],
    )


def test_none_normalization_sorts_and_converts_tushare_units() -> None:
    frame = TushareMcpAdapter.for_normalization_only().normalize(raw_batch(), request("none"))
    assert frame["trade_date"].tolist() == [pd.Timestamp("2025-01-02"), pd.Timestamp("2025-01-03")]
    assert frame["volume"].tolist() == [500.0, 1000.0]
    assert frame["turnover"].tolist() == [1000.0, 2500.0]
    assert frame.attrs["unit_conversions"] == {"vol": "hands_to_shares_x100", "amount": "thousand_cny_to_cny_x1000"}


@pytest.mark.parametrize(
    ("adjustment", "expected_first_close", "expected_last_close", "formula"),
    [
        ("qfq", 5.0, 21.0, "price * adj_factor / end_date_adj_factor"),
        ("hfq", 10.0, 42.0, "price * adj_factor"),
    ],
)
def test_stock_adjustments_use_documented_anchor(
    adjustment: str, expected_first_close: float, expected_last_close: float, formula: str
) -> None:
    frame = TushareMcpAdapter.for_normalization_only().normalize(raw_batch(), request(adjustment))
    assert frame["close"].tolist() == pytest.approx([expected_first_close, expected_last_close])
    assert frame.attrs["adjustment"]["formula"] == formula
    assert frame.attrs["adjustment"]["anchor_factor"] == (2.0 if adjustment == "qfq" else None)


def test_qfq_uses_an_independent_end_factor_for_each_symbol() -> None:
    batch = raw_batch()
    second_symbol_records = [dict(row, ts_code="000002.SZ") for row in batch.records]
    second_symbol_factors = [
        {"ts_code": "000002.SZ", "trade_date": "20250102", "adj_factor": 5.0},
        {"ts_code": "000002.SZ", "trade_date": "20250103", "adj_factor": 10.0},
    ]
    batch.records.extend(second_symbol_records)
    assert batch.adjustment_records is not None
    batch.adjustment_records.extend(second_symbol_factors)
    multi_request = request("qfq").model_copy(
        update={"symbols": ["000001.SZ", "000002.SZ"]}
    )

    frame = TushareMcpAdapter.for_normalization_only().normalize(batch, multi_request)
    first_closes = frame.groupby("symbol", sort=True).first()["close"].to_dict()
    assert first_closes == pytest.approx({"000001.SZ": 5.0, "000002.SZ": 5.0})
    assert frame.attrs["adjustment"]["anchor_factor"] == {
        "000001.SZ": 2.0,
        "000002.SZ": 10.0,
    }
