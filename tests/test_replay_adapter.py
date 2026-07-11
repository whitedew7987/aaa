from __future__ import annotations

import json

import pandas as pd
import pytest

from market_data_pipeline.adapters.replay import FileReplayAdapter
from market_data_pipeline.errors import SourceError
from market_data_pipeline.models import MarketDataRequest


def request() -> MarketDataRequest:
    return MarketDataRequest.model_validate(
        {
            "asset_type": "stock",
            "dataset": "ohlcv",
            "symbols": ["600519.SH"],
            "frequency": "1d",
            "start_date": "2025-07-04",
            "end_date": "2025-07-04",
            "adjustment": "none",
            "fields": ["open", "high", "low", "close", "volume", "turnover"],
        }
    )


def canonical_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "symbol": "600519.SH",
                "trade_date": pd.Timestamp("2025-07-04"),
                "open": 1400.0,
                "high": 1410.0,
                "low": 1390.0,
                "close": 1405.0,
                "pre_close": 1398.0,
                "change": 7.0,
                "pct_change": 0.5,
                "volume": 1000.0,
                "turnover": 1_400_000.0,
            }
        ]
    )


@pytest.mark.parametrize("suffix", [".csv", ".parquet"])
def test_file_replay_reads_canonical_snapshot(tmp_path, suffix: str) -> None:
    data_path = tmp_path / f"snapshot{suffix}"
    manifest_path = tmp_path / "manifest.json"
    frame = canonical_frame()
    if suffix == ".csv":
        frame.to_csv(data_path, index=False)
    else:
        frame.to_parquet(data_path, index=False)
    manifest_path.write_text(
        json.dumps({"snapshot_id": "snap-1", "request": request().model_dump(mode="json")}),
        encoding="utf-8",
    )

    adapter = FileReplayAdapter(data_path, manifest_path)
    batch = adapter.fetch(request())
    replayed = adapter.normalize(batch, request())
    assert replayed["symbol"].tolist() == ["600519.SH"]
    assert replayed["trade_date"].tolist() == [pd.Timestamp("2025-07-04")]
    assert replayed.attrs["source_metadata"]["snapshot_id"] == "snap-1"


def test_file_replay_requires_manifest(tmp_path) -> None:
    data_path = tmp_path / "snapshot.csv"
    canonical_frame().to_csv(data_path, index=False)
    with pytest.raises(SourceError, match="manifest"):
        FileReplayAdapter(data_path, tmp_path / "missing.json").fetch(request())
