from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from market_data_pipeline.adapters.base import ProviderCapabilities, RawBatch
from market_data_pipeline.errors import SnapshotError
from market_data_pipeline.models import PipelineSpec
from market_data_pipeline.workflow import run_pipeline


def spec_dict(output_dir: Path, *, refresh: bool = False, snapshot_id: str | None = None) -> dict:
    return {
        "spec_version": "1.0",
        "source": {"provider": "tushare_mcp", "connection_ref": "tushareMcp"},
        "request": {
            "asset_type": "stock",
            "dataset": "ohlcv",
            "symbols": ["600519.SH"],
            "frequency": "1d",
            "start_date": "2025-07-04",
            "end_date": "2025-07-10",
            "adjustment": "none",
            "fields": ["open", "high", "low", "close", "volume", "turnover"],
        },
        "workflow": {
            "refresh": refresh,
            "snapshot_id": snapshot_id,
            "cache_policy": "snapshot_first",
            "output_dir": str(output_dir),
            "export_csv": True,
        },
        "quality": {
            "require_non_empty": True,
            "duplicate_policy": "error",
            "max_core_null_rate": 0.0,
            "date_bounds_policy": "error",
        },
        "runtime": {"timezone": "Asia/Shanghai", "request_timeout_seconds": 60, "max_attempts": 3},
    }


class CountingAdapter:
    provider_id = "tushare_mcp"

    def __init__(self) -> None:
        self.fetch_count = 0

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities.tushare_v1()

    def fetch(self, request) -> RawBatch:
        self.fetch_count += 1
        return RawBatch(
            records=[{"version": self.fetch_count}],
            source_metadata={
                "provider": self.provider_id,
                "server_name": "fake",
                "server_version": "1",
                "url": "https://example.invalid?token=TOP_SECRET",
                "token": "TOP_SECRET",
            },
        )

    def normalize(self, raw: RawBatch, request) -> pd.DataFrame:
        version = raw.records[0]["version"]
        frame = pd.DataFrame(
            {
                "symbol": ["600519.SH"],
                "trade_date": pd.to_datetime(["2025-07-04"]),
                "open": [1.0],
                "high": [2.0],
                "low": [0.5],
                "close": [1.5 + version],
                "pre_close": [1.0],
                "change": [0.5 + version],
                "pct_change": [50.0],
                "volume": [100.0],
                "turnover": [1000.0],
            }
        )
        frame.attrs["unit_conversions"] = {"vol": "test"}
        frame.attrs["adjustment"] = {"method": "none", "formula": "none", "anchor_factor": None}
        return frame


def test_snapshot_first_reuses_cache_and_resolved_spec_pins_content(tmp_path) -> None:
    adapter = CountingAdapter()
    spec = PipelineSpec.model_validate(spec_dict(tmp_path / "runs"))

    first = run_pipeline(spec, project_root=tmp_path, adapters={"tushare_mcp": adapter})
    second = run_pipeline(spec, project_root=tmp_path, adapters={"tushare_mcp": adapter})

    assert adapter.fetch_count == 1
    assert first.cache_hit is False
    assert second.cache_hit is True
    assert first.snapshot_id == second.snapshot_id
    resolved = yaml.safe_load(first.resolved_spec_path.read_text(encoding="utf-8"))
    assert resolved["workflow"]["snapshot_id"] == first.snapshot_id
    assert resolved["workflow"]["refresh"] is False


def test_refresh_creates_new_immutable_snapshot(tmp_path) -> None:
    adapter = CountingAdapter()
    base = PipelineSpec.model_validate(spec_dict(tmp_path / "runs"))
    refreshed = PipelineSpec.model_validate(spec_dict(tmp_path / "runs", refresh=True))
    first = run_pipeline(base, project_root=tmp_path, adapters={"tushare_mcp": adapter})
    second = run_pipeline(refreshed, project_root=tmp_path, adapters={"tushare_mcp": adapter})
    assert adapter.fetch_count == 2
    assert first.snapshot_id != second.snapshot_id
    assert first.snapshot_dir.is_dir() and second.snapshot_dir.is_dir()


def test_manifest_and_raw_snapshot_redact_secrets(tmp_path) -> None:
    adapter = CountingAdapter()
    spec = PipelineSpec.model_validate(spec_dict(tmp_path / "runs"))
    result = run_pipeline(spec, project_root=tmp_path, adapters={"tushare_mcp": adapter})
    manifest_text = result.manifest_path.read_text(encoding="utf-8")
    raw_text = (result.snapshot_dir / "raw.json").read_text(encoding="utf-8")
    assert "TOP_SECRET" not in manifest_text
    assert "TOP_SECRET" not in raw_text
    manifest = json.loads(manifest_text)
    assert manifest["artifacts"]["normalized_parquet"]["sha256"]
    assert manifest["quality"]["status"] == "passed"


def test_missing_pinned_snapshot_fails_before_fetch(tmp_path) -> None:
    adapter = CountingAdapter()
    spec = PipelineSpec.model_validate(spec_dict(tmp_path / "runs", snapshot_id="missing"))
    with pytest.raises(SnapshotError, match="missing"):
        run_pipeline(spec, project_root=tmp_path, adapters={"tushare_mcp": adapter})
    assert adapter.fetch_count == 0
