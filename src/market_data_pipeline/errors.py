from __future__ import annotations


class PipelineError(RuntimeError):
    """Base error with a stable, machine-readable code."""

    code = "PIPELINE_ERROR"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.details = details or {}


class CapabilityError(PipelineError):
    code = "UNSUPPORTED_CAPABILITY"


class SourceError(PipelineError):
    code = "SOURCE_ERROR"


class SnapshotError(PipelineError):
    code = "SNAPSHOT_ERROR"


class DataQualityError(PipelineError):
    code = "DATA_QUALITY_ERROR"
