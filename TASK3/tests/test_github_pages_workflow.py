from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "task3-pages.yml"


def test_pages_workflow_publishes_task3_html_as_site_index() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    workflow = yaml.safe_load(text)
    assert workflow["permissions"]["pages"] == "write"
    assert workflow["permissions"]["id-token"] == "write"
    assert "deploy" in workflow["jobs"]
    assert "TASK3/output/double-moving-average-dashboard.html" in text
    assert "_site/index.html" in text
    assert "actions/deploy-pages@v4" in text
