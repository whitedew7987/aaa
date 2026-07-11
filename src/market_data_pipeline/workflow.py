from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol

import pandas as pd
import yaml

from market_data_pipeline.adapters.base import ProviderAdapter, ProviderCapabilities, RawBatch
from market_data_pipeline.adapters.replay import FileReplayAdapter
from market_data_pipeline.adapters.tushare import McpJsonRpcClient, TushareMcpAdapter
from market_data_pipeline.adapters.yahoo import YahooFinanceAdapter
from market_data_pipeline.errors import SourceError
from market_data_pipeline.models import PipelineSpec
from market_data_pipeline.quality import validate_market_data
from market_data_pipeline.storage import SnapshotPaths, SnapshotStore


FIXED_STAGE_ORDER = ("capability_preflight", "fetch", "normalize", "quality", "persist")


class WorkflowStage(Protocol):
    def run(self, context: Any) -> Any: ...


class WorkflowRunner:
    def __init__(self, stages: Mapping[str, WorkflowStage]) -> None:
        if set(stages) != set(FIXED_STAGE_ORDER):
            raise ValueError(
                f"stage registry must contain exactly {list(FIXED_STAGE_ORDER)}"
            )
        self.stages = dict(stages)

    def run(self, context: Any) -> Any:
        for name in FIXED_STAGE_ORDER:
            context = self.stages[name].run(context)
        return context


@dataclass
class WorkflowContext:
    spec: PipelineSpec
    adapter: ProviderAdapter
    store: SnapshotStore
    raw: RawBatch | None = None
    frame: pd.DataFrame | None = None
    quality: dict | None = None
    paths: SnapshotPaths | None = None


class CapabilityPreflightStage:
    def run(self, context: WorkflowContext) -> WorkflowContext:
        context.adapter.capabilities().ensure_supported(context.spec.request)
        return context


class FetchStage:
    def run(self, context: WorkflowContext) -> WorkflowContext:
        context.raw = context.adapter.fetch(context.spec.request)
        return context


class NormalizeStage:
    def run(self, context: WorkflowContext) -> WorkflowContext:
        assert context.raw is not None
        context.frame = context.adapter.normalize(context.raw, context.spec.request)
        return context


class QualityStage:
    def run(self, context: WorkflowContext) -> WorkflowContext:
        assert context.frame is not None
        context.quality = validate_market_data(
            context.frame, context.spec.request, context.spec.quality
        )
        return context


class PersistStage:
    def run(self, context: WorkflowContext) -> WorkflowContext:
        assert context.raw is not None and context.frame is not None and context.quality is not None
        context.paths = context.store.persist(
            spec=context.spec,
            raw=context.raw,
            frame=context.frame,
            quality=context.quality,
        )
        return context


def default_stages() -> dict[str, WorkflowStage]:
    return {
        "capability_preflight": CapabilityPreflightStage(),
        "fetch": FetchStage(),
        "normalize": NormalizeStage(),
        "quality": QualityStage(),
        "persist": PersistStage(),
    }


@dataclass(frozen=True)
class RunResult:
    request_hash: str
    snapshot_id: str
    cache_hit: bool
    frame: pd.DataFrame
    snapshot_dir: Path
    manifest_path: Path
    resolved_spec_path: Path
    parquet_path: Path
    csv_path: Path | None


def load_spec(path: Path) -> PipelineSpec:
    payload = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return PipelineSpec.model_validate(payload)


def provider_capabilities(provider: str) -> ProviderCapabilities:
    if provider == "tushare_mcp":
        return ProviderCapabilities.tushare_v1()
    if provider == "file_replay":
        return ProviderCapabilities.replay_v1()
    if provider == "yahoo_finance":
        return ProviderCapabilities.yahoo_v1()
    raise SourceError(f"Unknown provider: {provider!r}")


def _result(spec: PipelineSpec, paths: SnapshotPaths, frame: pd.DataFrame, cache_hit: bool) -> RunResult:
    return RunResult(
        request_hash=spec.request_hash(),
        snapshot_id=paths.snapshot_dir.name,
        cache_hit=cache_hit,
        frame=frame,
        snapshot_dir=paths.snapshot_dir,
        manifest_path=paths.manifest_path,
        resolved_spec_path=paths.resolved_spec_path,
        parquet_path=paths.parquet_path,
        csv_path=paths.csv_path if paths.csv_path.is_file() else None,
    )


def _load_tushare_url(connection_ref: str) -> str:
    env_url = os.environ.get("TUSHARE_MCP_URL")
    if env_url:
        return env_url
    config_path = Path.home() / ".codex" / "config.toml"
    if not config_path.is_file():
        raise SourceError(
            "Tushare MCP URL is unavailable; set TUSHARE_MCP_URL or configure ~/.codex/config.toml"
        )
    with config_path.open("rb") as stream:
        config = tomllib.load(stream)
    try:
        return config["mcp_servers"][connection_ref]["url"]
    except KeyError as exc:
        raise SourceError(f"MCP connection {connection_ref!r} is not configured") from exc


def create_adapter(spec: PipelineSpec, project_root: Path) -> ProviderAdapter:
    if spec.source.provider == "tushare_mcp":
        assert spec.source.connection_ref is not None
        client = McpJsonRpcClient(
            _load_tushare_url(spec.source.connection_ref),
            timeout_seconds=spec.runtime.request_timeout_seconds,
            max_attempts=spec.runtime.max_attempts,
        )
        return TushareMcpAdapter(client=client)
    if spec.source.provider == "yahoo_finance":
        return YahooFinanceAdapter(
            timeout_seconds=spec.runtime.request_timeout_seconds,
            max_attempts=spec.runtime.max_attempts,
        )
    assert spec.source.path is not None
    if spec.source.manifest_path is None:
        raise SourceError("manifest_path is required for file_replay")
    data_path = spec.source.path if spec.source.path.is_absolute() else project_root / spec.source.path
    manifest_path = (
        spec.source.manifest_path
        if spec.source.manifest_path.is_absolute()
        else project_root / spec.source.manifest_path
    )
    return FileReplayAdapter(data_path, manifest_path)


def run_pipeline(
    spec: PipelineSpec,
    *,
    project_root: Path,
    adapters: Mapping[str, ProviderAdapter] | None = None,
    stages: Mapping[str, WorkflowStage] | None = None,
) -> RunResult:
    project_root = Path(project_root).resolve()
    output_root = spec.workflow.output_dir
    if not output_root.is_absolute():
        output_root = project_root / output_root
    store = SnapshotStore(output_root, spec.request_hash())

    if not spec.workflow.refresh:
        cached = store.find(spec.workflow.snapshot_id)
        if cached is not None:
            return _result(spec, cached, store.load_frame(cached), cache_hit=True)

    adapter = (adapters or {}).get(spec.source.provider)
    if adapter is None:
        adapter = create_adapter(spec, project_root)
    context = WorkflowContext(spec=spec, adapter=adapter, store=store)
    context = WorkflowRunner(stages or default_stages()).run(context)
    assert context.paths is not None and context.frame is not None
    return _result(spec, context.paths, context.frame, cache_hit=False)
