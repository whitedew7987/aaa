from __future__ import annotations

import hashlib
import json
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AssetType(StrEnum):
    STOCK = "stock"
    INDEX = "index"
    FUND = "fund"


class Dataset(StrEnum):
    OHLCV = "ohlcv"


class Frequency(StrEnum):
    DAILY = "1d"
    WEEKLY = "1w"
    MONTHLY = "1mo"
    MINUTE_1 = "1min"
    MINUTE_5 = "5min"
    MINUTE_15 = "15min"
    MINUTE_30 = "30min"
    MINUTE_60 = "60min"


class Adjustment(StrEnum):
    NONE = "none"
    QFQ = "qfq"
    HFQ = "hfq"


class SourceConfig(StrictModel):
    provider: Literal["tushare_mcp", "file_replay", "yahoo_finance"]
    connection_ref: str | None = None
    path: Path | None = None
    manifest_path: Path | None = None

    @model_validator(mode="after")
    def validate_provider_fields(self) -> "SourceConfig":
        if self.provider == "tushare_mcp" and not self.connection_ref:
            raise ValueError("connection_ref is required for tushare_mcp")
        if self.provider == "file_replay" and not self.path:
            raise ValueError("path is required for file_replay")
        if self.provider == "file_replay" and not self.manifest_path:
            raise ValueError("manifest_path is required for file_replay")
        return self


class MarketDataRequest(StrictModel):
    asset_type: AssetType
    dataset: Dataset = Dataset.OHLCV
    symbols: list[str] = Field(min_length=1)
    frequency: Frequency = Frequency.DAILY
    start_date: date
    end_date: date
    adjustment: Adjustment = Adjustment.NONE
    fields: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_request(self) -> "MarketDataRequest":
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        if any(not symbol.strip() for symbol in self.symbols):
            raise ValueError("symbols cannot contain empty values")
        if len(set(self.symbols)) != len(self.symbols):
            raise ValueError("symbols must be unique")
        if len(set(self.fields)) != len(self.fields):
            raise ValueError("fields must be unique")
        return self


class WorkflowConfig(StrictModel):
    refresh: bool = False
    snapshot_id: str | None = None
    cache_policy: Literal["snapshot_first"] = "snapshot_first"
    output_dir: Path = Field(default="data/runs", validate_default=True)
    export_csv: bool = True

    @model_validator(mode="after")
    def validate_snapshot_mode(self) -> "WorkflowConfig":
        if self.snapshot_id and self.refresh:
            raise ValueError("snapshot_id cannot be combined with refresh=true")
        return self


class QualityConfig(StrictModel):
    require_non_empty: bool = True
    duplicate_policy: Literal["error"] = "error"
    max_core_null_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    date_bounds_policy: Literal["error"] = "error"


class RuntimeConfig(StrictModel):
    timezone: str = "Asia/Shanghai"
    request_timeout_seconds: int = Field(default=60, ge=1, le=600)
    max_attempts: int = Field(default=3, ge=1, le=10)


class PipelineSpec(StrictModel):
    spec_version: Literal["1.0"]
    source: SourceConfig
    request: MarketDataRequest
    workflow: WorkflowConfig = WorkflowConfig()
    quality: QualityConfig = QualityConfig()
    runtime: RuntimeConfig = RuntimeConfig()

    def canonical_request(self) -> dict:
        payload = self.request.model_dump(mode="json")
        payload["symbols"] = sorted(payload["symbols"])
        payload["fields"] = sorted(payload["fields"])
        payload["provider"] = self.source.provider
        return payload

    def request_hash(self) -> str:
        encoded = json.dumps(
            self.canonical_request(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()
