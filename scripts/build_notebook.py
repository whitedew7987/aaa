from __future__ import annotations

from pathlib import Path

import nbformat as nbf


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "notebooks" / "market-data-acquisition.ipynb"


PARAMETER_GUIDE = """# 可复现行情数据获取 Notebook

## Goal

本 notebook 只负责读取 YAML、展示参数、运行固定工作流和汇报产物。MCP 协议、字段映射、复权、质检与快照逻辑均位于 `src/market_data_pipeline/`。唯一需要在 notebook 中修改的变量是下一节的 `SPEC_PATH`。

## 参数说明

| YAML 参数 | 类型 / 允许值 | 默认或示例 | 说明 |
|---|---|---|---|
| `spec_version` | 字符串，当前仅 `1.0` | `1.0` | Spec 版本；未知字段会被拒绝。 |
| `source.provider` | `tushare_mcp` / `yahoo_finance` / `file_replay` | `tushare_mcp` | 数据源适配器。 |
| `source.connection_ref` | 字符串 | `tushareMcp` | 仅 Tushare 使用；Codex `config.toml` 中的 MCP 名称，不会写入 manifest。 |
| `source.path` | 文件路径 | 回放时必填 | CSV/Parquet 规范化快照路径。 |
| `source.manifest_path` | 文件路径 | 回放时必填 | 与回放数据对应的 manifest。 |
| `request.asset_type` | `stock` / `index` / `fund` | `stock` | 资产类型。 |
| `request.dataset` | 当前仅 `ohlcv` | `ohlcv` | 数据类型。 |
| `request.symbols` | 非空唯一代码列表 | `600519.SH` | 可请求一个或多个标的。 |
| `request.frequency` | `1d/1w/1mo/1min/5min/15min/30min/60min` | `1d` | Tushare 实现股票、指数、基金日线；Yahoo 实现 A 股股票日线。其他组合会能力预检失败。 |
| `request.start_date` | `YYYY-MM-DD` | `2025-07-04` | 请求起始日，含当日。 |
| `request.end_date` | `YYYY-MM-DD` | `2026-07-03` | 请求结束日，含当日，不能早于起始日。 |
| `request.adjustment` | `none` / `qfq` / `hfq` | `none` | 不复权、前复权、后复权；首版仅 A 股股票支持 qfq/hfq。 |
| `request.fields` | 唯一字段列表 | OHLCV + turnover | 期望字段；统一输出仍保留完整规范列。 |
| `workflow.refresh` | 布尔值 | `false` | `true` 强制重新拉取并生成内容寻址快照。 |
| `workflow.snapshot_id` | SHA-256 或 `null` | `null` | 固定后只允许读取该快照，不能同时 refresh。 |
| `workflow.cache_policy` | 当前仅 `snapshot_first` | `snapshot_first` | 默认优先复用最近快照。 |
| `workflow.output_dir` | 路径 | `data/runs` | 相对项目根目录的产物目录。 |
| `workflow.export_csv` | 布尔值 | `true` | Parquet 始终保存；是否额外导出 CSV。 |
| `quality.require_non_empty` | 布尔值 | `true` | 空结果是否终止。 |
| `quality.duplicate_policy` | 当前仅 `error` | `error` | 标的和交易日重复时终止，不自动删重。 |
| `quality.max_core_null_rate` | 0–1 | `0.0` | 核心 OHLCV 允许的最大缺失比例。 |
| `quality.date_bounds_policy` | 当前仅 `error` | `error` | 数据超出请求日期时终止。 |
| `runtime.timezone` | IANA 时区 | `Asia/Shanghai` | 运行元数据时区。 |
| `runtime.request_timeout_seconds` | 1–600 | `60` | 单次 MCP 请求超时。 |
| `runtime.max_attempts` | 1–10 | `3` | 仅对超时、HTTP 429 和 5xx 重试，退避 1/2/4 秒。 |

### 复权口径

- `none`：原始价格。
- Tushare `qfq`：`price × adj_factor ÷ 区间最后交易日 adj_factor`。
- Yahoo `qfq`：`OHLC × (Adjusted Close ÷ raw close)`。
- `hfq`：`price × adj_factor`。
- 复权只作用于价格与价格变动字段；成交量和成交额不随复权变化。公式、锚点和单位转换均写入 manifest。
"""


def main() -> None:
    notebook = nbf.v4.new_notebook()
    notebook["metadata"]["kernelspec"] = {
        "display_name": "Market Data Pipeline (.venv)",
        "language": "python",
        "name": "market-data-pipeline",
    }
    notebook["metadata"]["language_info"] = {"name": "python", "version": "3.11+"}
    notebook["cells"] = [
        nbf.v4.new_markdown_cell(PARAMETER_GUIDE),
        nbf.v4.new_markdown_cell("## Setup\n\n### 1. 选择 YAML spec（唯一可编辑入口）"),
        nbf.v4.new_code_cell(
            """from pathlib import Path
import json
import sys

import yaml
from IPython.display import Markdown, display

cwd = Path.cwd().resolve()
PROJECT_ROOT = next(
    (candidate for candidate in (cwd, *cwd.parents)
     if (candidate / "pyproject.toml").is_file() and (candidate / "src").is_dir()),
    None,
)
if PROJECT_ROOT is None:
    raise RuntimeError("无法从当前目录向上找到项目根目录（需要 pyproject.toml 和 src/）")
sys.path.insert(0, str(PROJECT_ROOT / "src"))

SPEC_PATH = PROJECT_ROOT / "configs" / "market-data.example.yaml"
print(f"项目根目录: {PROJECT_ROOT}")
print(f"执行 Spec: {SPEC_PATH}")"""
        ),
        nbf.v4.new_markdown_cell("## Steps\n\n### 2. 读取并严格校验参数"),
        nbf.v4.new_code_cell(
            """from market_data_pipeline.workflow import load_spec

spec = load_spec(SPEC_PATH)
spec_payload = yaml.safe_load(SPEC_PATH.read_text(encoding="utf-8"))
display(Markdown("```yaml\\n" + yaml.safe_dump(spec_payload, allow_unicode=True, sort_keys=False) + "```"))
print(f"请求哈希: {spec.request_hash()}")"""
        ),
        nbf.v4.new_markdown_cell("### 3. 能力预检（不发起数据请求）"),
        nbf.v4.new_code_cell(
            """from market_data_pipeline.workflow import provider_capabilities

capabilities = provider_capabilities(spec.source.provider)
capabilities.ensure_supported(spec.request)
print(f"能力预检通过: provider={capabilities.provider_id}, asset={spec.request.asset_type.value}, "
      f"frequency={spec.request.frequency.value}, adjustment={spec.request.adjustment.value}")"""
        ),
        nbf.v4.new_markdown_cell("### 4. 执行固定工作流"),
        nbf.v4.new_code_cell(
            """from market_data_pipeline.workflow import run_pipeline

result = run_pipeline(spec, project_root=PROJECT_ROOT)
print(f"snapshot_id: {result.snapshot_id}")
print(f"cache_hit: {result.cache_hit}")
print(f"rows: {len(result.frame)}")"""
        ),
        nbf.v4.new_markdown_cell("## Checks\n\n### 5. 有限数据预览"),
        nbf.v4.new_code_cell("result.frame.head(10)"),
        nbf.v4.new_markdown_cell("### 6. 质量报告与 provenance"),
        nbf.v4.new_code_cell(
            """manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
display(Markdown("#### 质量检查"))
display(manifest["quality"])
display(Markdown("#### 来源与复权"))
display({
    "provider": manifest["provider"],
    "source_metadata": manifest["source_metadata"],
    "adjustment": manifest["adjustment"],
    "unit_conversions": manifest["unit_conversions"],
})"""
        ),
        nbf.v4.new_markdown_cell("### 7. 产物清单"),
        nbf.v4.new_code_cell(
            """artifact_paths = {
    "Parquet": str(result.parquet_path),
    "CSV": str(result.csv_path) if result.csv_path else None,
    "Manifest": str(result.manifest_path),
    "Resolved spec": str(result.resolved_spec_path),
    "Raw snapshot": str(result.snapshot_dir / "raw.json"),
}
display(artifact_paths)"""
        ),
        nbf.v4.new_markdown_cell(
            "## Next Steps\n\n"
            "- 精确复现：把 `SPEC_PATH` 改为本次生成的 `resolved-spec.yaml`。\n"
            "- 获取供应商修订后的新版本：在作者 spec 中设置 `workflow.refresh: true`。\n"
            "- 切换接口：选择 `tushare_mcp`、`yahoo_finance` 或 `file_replay`；其余分析参数不变。"
        ),
    ]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    nbf.write(notebook, OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
