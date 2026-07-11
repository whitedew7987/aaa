from __future__ import annotations

import hashlib
import json
import platform
from dataclasses import dataclass
from datetime import date, datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from market_data_pipeline.adapters.base import RawBatch
from market_data_pipeline.errors import SnapshotError
from market_data_pipeline.models import PipelineSpec


SENSITIVE_KEY_PARTS = ("token", "secret", "password", "credential", "url")


def sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: sanitize(item)
            for key, item in value.items()
            if not any(part in str(key).lower() for part in SENSITIVE_KEY_PARTS)
        }
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    return value


def _json_default(value: Any) -> str:
    if isinstance(value, (date, datetime, pd.Timestamp)):
        return value.isoformat()
    return str(value)


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=_json_default,
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class SnapshotPaths:
    request_dir: Path
    snapshot_dir: Path
    raw_path: Path
    parquet_path: Path
    csv_path: Path
    manifest_path: Path
    resolved_spec_path: Path


class SnapshotStore:
    def __init__(self, root: Path, request_hash: str) -> None:
        self.root = Path(root)
        self.request_hash = request_hash
        self.request_dir = self.root / request_hash
        self.latest_path = self.request_dir / "latest.json"

    def paths(self, snapshot_id: str) -> SnapshotPaths:
        snapshot_dir = self.request_dir / "snapshots" / snapshot_id
        return SnapshotPaths(
            request_dir=self.request_dir,
            snapshot_dir=snapshot_dir,
            raw_path=snapshot_dir / "raw.json",
            parquet_path=snapshot_dir / "normalized.parquet",
            csv_path=snapshot_dir / "normalized.csv",
            manifest_path=snapshot_dir / "manifest.json",
            resolved_spec_path=snapshot_dir / "resolved-spec.yaml",
        )

    def find(self, snapshot_id: str | None) -> SnapshotPaths | None:
        if snapshot_id:
            paths = self.paths(snapshot_id)
            if not paths.manifest_path.is_file():
                raise SnapshotError(f"Pinned snapshot {snapshot_id!r} does not exist")
            return paths
        if not self.latest_path.is_file():
            return None
        try:
            latest = json.loads(self.latest_path.read_text(encoding="utf-8"))["snapshot_id"]
        except (json.JSONDecodeError, KeyError) as exc:
            raise SnapshotError(f"Snapshot index is invalid: {self.latest_path}") from exc
        paths = self.paths(latest)
        if not paths.manifest_path.is_file():
            raise SnapshotError(f"Latest snapshot {latest!r} is incomplete")
        return paths

    def load_frame(self, paths: SnapshotPaths) -> pd.DataFrame:
        if not paths.parquet_path.is_file():
            raise SnapshotError(f"Snapshot data is missing: {paths.parquet_path}")
        return pd.read_parquet(paths.parquet_path)

    def persist(
        self,
        *,
        spec: PipelineSpec,
        raw: RawBatch,
        frame: pd.DataFrame,
        quality: dict,
    ) -> SnapshotPaths:
        raw_payload = sanitize(
            {
                "records": raw.records,
                "adjustment_records": raw.adjustment_records,
                "source_metadata": raw.source_metadata,
            }
        )
        raw_bytes = canonical_json_bytes(raw_payload)
        snapshot_id = sha256_bytes(raw_bytes)
        paths = self.paths(snapshot_id)
        if paths.manifest_path.is_file():
            self._write_latest(snapshot_id)
            return paths

        paths.snapshot_dir.mkdir(parents=True, exist_ok=False)
        paths.raw_path.write_bytes(raw_bytes)
        frame.to_parquet(paths.parquet_path, index=False)
        if spec.workflow.export_csv:
            frame.to_csv(paths.csv_path, index=False, encoding="utf-8-sig")

        resolved_payload = spec.model_dump(mode="json")
        resolved_payload["workflow"]["snapshot_id"] = snapshot_id
        resolved_payload["workflow"]["refresh"] = False
        paths.resolved_spec_path.write_text(
            yaml.safe_dump(resolved_payload, allow_unicode=True, sort_keys=False), encoding="utf-8"
        )

        artifacts = {
            "raw_json": self._artifact(paths.raw_path),
            "normalized_parquet": self._artifact(paths.parquet_path),
            "resolved_spec": self._artifact(paths.resolved_spec_path),
        }
        if spec.workflow.export_csv:
            artifacts["normalized_csv"] = self._artifact(paths.csv_path)

        manifest = {
            "manifest_version": "1.0",
            "spec_version": spec.spec_version,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "request_hash": spec.request_hash(),
            "snapshot_id": snapshot_id,
            "provider": spec.source.provider,
            "request": spec.request.model_dump(mode="json"),
            "source_metadata": sanitize(raw.source_metadata),
            "unit_conversions": frame.attrs.get("unit_conversions", {}),
            "adjustment": frame.attrs.get("adjustment", {}),
            "quality": quality,
            "artifacts": artifacts,
            "runtime": {
                "python": platform.python_version(),
                "pandas": metadata.version("pandas"),
                "pydantic": metadata.version("pydantic"),
                "pyarrow": metadata.version("pyarrow"),
            },
        }
        paths.manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        self._write_latest(snapshot_id)
        return paths

    @staticmethod
    def _artifact(path: Path) -> dict:
        return {"file": path.name, "sha256": sha256_file(path), "bytes": path.stat().st_size}

    def _write_latest(self, snapshot_id: str) -> None:
        self.request_dir.mkdir(parents=True, exist_ok=True)
        self.latest_path.write_text(
            json.dumps({"snapshot_id": snapshot_id}, ensure_ascii=False, indent=2), encoding="utf-8"
        )
