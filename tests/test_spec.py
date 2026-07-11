from __future__ import annotations

from datetime import date
import warnings

import pytest
from pydantic import ValidationError

from market_data_pipeline.models import PipelineSpec


def valid_spec_dict() -> dict:
    return {
        "spec_version": "1.0",
        "source": {"provider": "tushare_mcp", "connection_ref": "tushareMcp"},
        "request": {
            "asset_type": "stock",
            "dataset": "ohlcv",
            "symbols": ["600519.SH"],
            "frequency": "1d",
            "start_date": "2025-07-04",
            "end_date": "2026-07-03",
            "adjustment": "none",
            "fields": ["open", "high", "low", "close", "volume", "turnover"],
        },
        "workflow": {
            "refresh": False,
            "snapshot_id": None,
            "cache_policy": "snapshot_first",
            "output_dir": "data/runs",
            "export_csv": True,
        },
        "quality": {
            "require_non_empty": True,
            "duplicate_policy": "error",
            "max_core_null_rate": 0.0,
            "date_bounds_policy": "error",
        },
        "runtime": {
            "timezone": "Asia/Shanghai",
            "request_timeout_seconds": 60,
            "max_attempts": 3,
        },
    }


def test_pipeline_spec_parses_dates_and_has_stable_request_hash() -> None:
    raw = valid_spec_dict()
    spec = PipelineSpec.model_validate(raw)
    assert spec.request.start_date == date(2025, 7, 4)

    refreshed = PipelineSpec.model_validate(
        {**raw, "workflow": {**raw["workflow"], "refresh": True}}
    )
    assert refreshed.request_hash() == spec.request_hash()


def test_pipeline_spec_rejects_unknown_fields_and_reversed_dates() -> None:
    raw = valid_spec_dict()
    raw["unexpected"] = True
    with pytest.raises(ValidationError, match="extra_forbidden"):
        PipelineSpec.model_validate(raw)

    raw = valid_spec_dict()
    raw["request"]["start_date"] = "2026-07-04"
    with pytest.raises(ValidationError, match="start_date"):
        PipelineSpec.model_validate(raw)


def test_pinned_snapshot_cannot_be_refreshed() -> None:
    raw = valid_spec_dict()
    raw["workflow"]["snapshot_id"] = "abc123"
    raw["workflow"]["refresh"] = True
    with pytest.raises(ValidationError, match="snapshot_id"):
        PipelineSpec.model_validate(raw)


def test_file_replay_requires_data_and_manifest_paths_during_validation() -> None:
    raw = valid_spec_dict()
    raw["source"] = {"provider": "file_replay", "path": "snapshot.parquet"}
    with pytest.raises(ValidationError, match="manifest_path"):
        PipelineSpec.model_validate(raw)


def test_json_schema_generation_has_serializable_defaults() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        schema = PipelineSpec.model_json_schema()
    workflow_ref = schema["$defs"]["WorkflowConfig"]
    assert workflow_ref["properties"]["output_dir"]["default"] == "data/runs"
