from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from market_data_pipeline.adapters.base import ProviderCapabilities, RawBatch
from market_data_pipeline.adapters.tushare import CANONICAL_COLUMNS
from market_data_pipeline.errors import SourceError
from market_data_pipeline.models import MarketDataRequest


class FileReplayAdapter:
    provider_id = "file_replay"

    def __init__(self, data_path: Path, manifest_path: Path) -> None:
        self.data_path = Path(data_path)
        self.manifest_path = Path(manifest_path)

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities.replay_v1()

    def fetch(self, request: MarketDataRequest) -> RawBatch:
        self.capabilities().ensure_supported(request)
        if not self.manifest_path.is_file():
            raise SourceError(f"Replay manifest does not exist: {self.manifest_path}")
        if not self.data_path.is_file():
            raise SourceError(f"Replay data does not exist: {self.data_path}")
        try:
            manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            recorded_request = MarketDataRequest.model_validate(manifest["request"])
        except (json.JSONDecodeError, KeyError, ValueError) as exc:
            raise SourceError("Replay manifest is invalid") from exc
        if recorded_request != request:
            raise SourceError("Replay manifest request does not match the current request")

        suffix = self.data_path.suffix.lower()
        if suffix == ".csv":
            frame = pd.read_csv(self.data_path)
        elif suffix in {".parquet", ".pq"}:
            frame = pd.read_parquet(self.data_path)
        else:
            raise SourceError(f"Unsupported replay file extension: {suffix}")
        return RawBatch(
            records=frame.to_dict(orient="records"),
            source_metadata={
                "provider": self.provider_id,
                "snapshot_id": manifest.get("snapshot_id"),
                "source_path": str(self.data_path),
            },
        )

    def normalize(self, raw: RawBatch, request: MarketDataRequest) -> pd.DataFrame:
        frame = pd.DataFrame(raw.records)
        missing = sorted(set(CANONICAL_COLUMNS) - set(frame.columns))
        if missing:
            raise SourceError(f"Replay data is missing canonical fields: {missing}")
        frame["trade_date"] = pd.to_datetime(frame["trade_date"], errors="raise")
        numeric = [column for column in CANONICAL_COLUMNS if column not in {"symbol", "trade_date"}]
        for column in numeric:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        frame = frame[CANONICAL_COLUMNS].sort_values(["symbol", "trade_date"]).reset_index(drop=True)
        frame.attrs["source_metadata"] = raw.source_metadata
        frame.attrs["unit_conversions"] = {"volume": "already_shares", "turnover": "already_cny"}
        frame.attrs["adjustment"] = {
            "method": request.adjustment.value,
            "formula": "replayed_from_manifest",
            "anchor_factor": None,
        }
        return frame
