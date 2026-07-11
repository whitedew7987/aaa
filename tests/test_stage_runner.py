from __future__ import annotations

import pytest

from market_data_pipeline.workflow import FIXED_STAGE_ORDER, WorkflowRunner


class RecordingStage:
    def __init__(self, name: str, calls: list[str]) -> None:
        self.name = name
        self.calls = calls

    def run(self, context):
        self.calls.append(self.name)
        return context


def test_workflow_runner_uses_fixed_order_even_when_mapping_is_reversed() -> None:
    calls: list[str] = []
    stages = {
        name: RecordingStage(name, calls)
        for name in reversed(FIXED_STAGE_ORDER)
    }
    result = WorkflowRunner(stages).run({"value": 1})
    assert calls == list(FIXED_STAGE_ORDER)
    assert result == {"value": 1}


def test_workflow_runner_rejects_missing_or_extra_stage() -> None:
    calls: list[str] = []
    stages = {name: RecordingStage(name, calls) for name in FIXED_STAGE_ORDER[:-1]}
    with pytest.raises(ValueError, match="stage registry"):
        WorkflowRunner(stages)
