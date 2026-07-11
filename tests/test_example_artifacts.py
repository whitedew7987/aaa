from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import nbformat
import yaml

from market_data_pipeline.models import PipelineSpec


ROOT = Path(__file__).resolve().parents[1]


def test_example_yaml_passes_pydantic_and_json_schema() -> None:
    payload = yaml.safe_load((ROOT / "configs" / "market-data.example.yaml").read_text(encoding="utf-8"))
    schema = json.loads((ROOT / "configs" / "spec.schema.json").read_text(encoding="utf-8"))
    PipelineSpec.model_validate(payload)
    jsonschema.validate(payload, schema)


def test_delivered_notebook_is_valid_and_fully_executed() -> None:
    notebook = nbformat.read(ROOT / "notebooks" / "market-data-acquisition.ipynb", as_version=4)
    nbformat.validate(notebook)
    code_cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
    assert code_cells
    assert all(cell.execution_count is not None for cell in code_cells)
    assert not [
        output
        for cell in code_cells
        for output in cell.outputs
        if output.output_type == "error"
    ]
