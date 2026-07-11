from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest

from market_data_pipeline.adapters.yahoo import YahooFinanceAdapter
from market_data_pipeline.errors import CapabilityError
from market_data_pipeline.models import MarketDataRequest


def request(adjustment: str = "qfq") -> MarketDataRequest:
    return MarketDataRequest.model_validate(
        {
            "asset_type": "stock",
            "dataset": "ohlcv",
            "symbols": ["600519.SH"],
            "frequency": "1d",
            "start_date": "2023-07-10",
            "end_date": "2026-07-10",
            "adjustment": adjustment,
            "fields": ["open", "high", "low", "close", "volume"],
        }
    )


def yahoo_payload() -> dict:
    return {
        "chart": {
            "error": None,
            "result": [
                {
                    "meta": {"symbol": "600519.SS", "exchangeTimezoneName": "Asia/Shanghai"},
                    "timestamp": [1688952600, 1689039000],
                    "indicators": {
                        "quote": [
                            {
                                "open": [9.0, 18.0],
                                "high": [11.0, 22.0],
                                "low": [8.0, 17.0],
                                "close": [10.0, 20.0],
                                "volume": [100.0, 200.0],
                            }
                        ],
                        "adjclose": [{"adjclose": [5.0, 20.0]}],
                    },
                }
            ],
        }
    }


def test_yahoo_capabilities_support_qfq_but_reject_hfq() -> None:
    capabilities = YahooFinanceAdapter(transport=lambda *_: yahoo_payload()).capabilities()
    capabilities.ensure_supported(request("qfq"))
    with pytest.raises(CapabilityError):
        capabilities.ensure_supported(request("hfq"))


def test_yahoo_fetch_maps_a_share_symbol_and_uses_end_date_exclusive() -> None:
    urls: list[str] = []

    def transport(url: str, timeout: int) -> dict:
        urls.append(url)
        return yahoo_payload()

    batch = YahooFinanceAdapter(transport=transport).fetch(request())
    parsed = urlparse(urls[0])
    query = parse_qs(parsed.query)
    assert parsed.path.endswith("/600519.SS")
    assert int(query["period2"][0]) > int(query["period1"][0])
    assert batch.source_metadata["provider"] == "yahoo_finance"
    assert len(batch.records) == 2


def test_yahoo_qfq_normalization_adjusts_ohlc_and_recomputes_returns() -> None:
    adapter = YahooFinanceAdapter(transport=lambda *_: yahoo_payload())
    frame = adapter.normalize(adapter.fetch(request()), request())
    assert frame["trade_date"].tolist() == [pd.Timestamp("2023-07-10"), pd.Timestamp("2023-07-11")]
    assert frame["open"].tolist() == pytest.approx([4.5, 18.0])
    assert frame["high"].tolist() == pytest.approx([5.5, 22.0])
    assert frame["low"].tolist() == pytest.approx([4.0, 17.0])
    assert frame["close"].tolist() == pytest.approx([5.0, 20.0])
    assert pd.isna(frame.loc[0, "pre_close"])
    assert frame.loc[1, "pre_close"] == pytest.approx(5.0)
    assert frame.loc[1, "change"] == pytest.approx(15.0)
    assert frame.loc[1, "pct_change"] == pytest.approx(300.0)
    assert frame["volume"].tolist() == [100.0, 200.0]
    assert frame["turnover"].isna().all()
    assert frame.attrs["adjustment"]["formula"] == "OHLC * (adjclose / raw_close)"
    assert frame.attrs["unit_conversions"]["turnover"] == "unavailable_from_yahoo_chart"
