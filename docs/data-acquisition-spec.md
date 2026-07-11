# 可复现行情数据获取规范 v1.0

## 1. 目标与边界

本规范定义股票、指数和基金行情数据的可复现获取流程。内置 Tushare MCP、Yahoo Finance 和文件回放适配器。流程固定为能力预检、获取、标准化、质量检查和持久化；阶段实现可注册替换，但顺序不可调整，也不提供 DAG、调度或并行执行。

现有 `TASK1/TASK2` 不属于该基础设施，也不会被流程修改。

## 2. 快速开始

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m ipykernel install --prefix .venv --name market-data-pipeline --display-name "Market Data Pipeline (.venv)"
```

继续使用本机已有 Jupyter，打开 `notebooks/market-data-acquisition.ipynb` 并选择 `Market Data Pipeline (.venv)` 内核。项目不要求另外安装 JupyterLab。

Tushare MCP 地址按以下顺序读取：

1. 环境变量 `TUSHARE_MCP_URL`；
2. `~/.codex/config.toml` 中 `mcp_servers.<connection_ref>.url`。

地址、token 和其他凭证不会写入 YAML、notebook 输出、原始快照或 manifest。

## 3. YAML spec

机器执行规范见 `configs/market-data.example.yaml`，JSON Schema 见 `configs/spec.schema.json`。`spec_version` 当前仅支持 `1.0`，所有模型拒绝未知字段。

### 3.1 数据源

- `tushare_mcp`：必须提供 `connection_ref`。
- `yahoo_finance`：无需凭证，支持沪深 A 股日线的 `none/qfq`；沪市 `.SH` 自动映射为 Yahoo `.SS`。
- `file_replay`：必须提供 `path` 和 `manifest_path`，两者均相对项目根目录解析。

### 3.2 请求

- `asset_type`：`stock/index/fund`。
- `dataset`：当前仅 `ohlcv`。
- `symbols`：非空、唯一的供应商代码列表。
- `frequency`：schema 支持日、周、月及常见分钟频率；首版 Tushare 能力矩阵只开放股票、指数、基金日线。
- `start_date/end_date`：闭区间，ISO 日期。
- `adjustment`：`none/qfq/hfq`。首版仅 A 股股票允许 qfq/hfq。
- `fields`：期望字段列表；统一输出仍包含完整规范列。

### 3.3 工作流、质检与运行参数

- `refresh=false`：优先复用同一请求哈希下 `latest.json` 指向的快照。
- `refresh=true`：重新访问数据源；若原始内容变化则生成新快照，不覆盖旧版本。
- `snapshot_id`：精确锁定内容；与 `refresh=true` 互斥，缺失时立即失败。
- 空结果、重复 `(symbol, trade_date)`、超限核心缺失、越界日期和标的不匹配均默认终止。
- 只对超时、HTTP 429 与 5xx 进行指数退避重试；参数、权限、schema 与能力错误不重试。

## 4. 统一数据契约

规范化数据固定包含：

| 字段 | 类型 | 单位/语义 |
|---|---|---|
| `symbol` | string | 供应商标准代码 |
| `trade_date` | datetime | 交易日期，升序 |
| `open/high/low/close/pre_close/change` | float | 人民币价格或指数点位 |
| `pct_change` | float | 百分比数值，例如 `1.25` 表示 1.25% |
| `volume` | float | 股/份；Tushare `vol` 从手乘 100 |
| `turnover` | float | 人民币元；Tushare `amount` 从千元乘 1000；Yahoo Chart 不提供时明确为空 |

`symbol + trade_date` 是唯一键。原始供应商字段不被覆盖，完整保存在 `raw.json`；单位转换规则写入 manifest。

## 5. 复权

Tushare 股票日线通过 `daily` 和 `adj_factor` 合并：

- `none`：不变换价格；
- `qfq`：`price × adj_factor ÷ 区间最后交易日 adj_factor`；
- `hfq`：`price × adj_factor`。

价格变换应用于 OHLC、前收盘和价格变动；成交量、成交额及百分比变动不变。缺失任一交易日复权因子即失败。指数、基金等未注册复权能力的组合在联网前失败。

Yahoo 股票日线使用 Chart API 的 Adjusted Close：

- `qfq`：`OHLC × (adjclose ÷ raw_close)`；
- `pre_close/change/pct_change` 从前复权收盘价重新计算；
- `volume` 为股数，`turnover` 因源端不提供而保持空值，不做估算；
- Yahoo 不提供本流程所需的后复权锚点，因此能力矩阵拒绝 `hfq`。

## 6. 快照与 provenance

请求哈希由 provider 和规范化请求计算，不包含 `refresh`。原始内容使用规范 JSON 计算 SHA-256，并作为 `snapshot_id`。目录结构为：

```text
data/runs/<request_hash>/
├── latest.json
└── snapshots/<snapshot_id>/
    ├── raw.json
    ├── normalized.parquet
    ├── normalized.csv
    ├── manifest.json
    └── resolved-spec.yaml
```

manifest 记录请求、供应商工具与版本、复权公式、单位转换、运行环境、数据覆盖范围、质量检查及各产物 SHA-256。`resolved-spec.yaml` 自动写入 `snapshot_id`，是跨时间精确复现的执行入口。

## 7. 固定阶段与新增适配器

`WorkflowRunner` 只接受以下完整注册表并按固定顺序执行：

1. `capability_preflight`
2. `fetch`
3. `normalize`
4. `quality`
5. `persist`

新增供应商必须：

1. 实现 `ProviderAdapter.capabilities/fetch/normalize`；
2. 注册精确的资产、数据集、频率和复权能力；
3. 把供应商字段映射到统一列并记录单位换算；
4. 不在异常、repr 或 provenance 中泄露凭证；
5. 通过适配器契约、标准化、质检、快照和脱敏测试。

## 8. 文件回放

回放数据必须是本流程产生的规范化 CSV/Parquet，manifest 的 `request` 必须与当前请求完全一致。示例 source：

```yaml
source:
  provider: file_replay
  path: data/runs/<request_hash>/snapshots/<snapshot_id>/normalized.parquet
  manifest_path: data/runs/<request_hash>/snapshots/<snapshot_id>/manifest.json
```

其余 `request/quality/runtime` 参数保持不变。回放不访问网络，适合离线验证、教学交付和接口切换测试。

## 9. 验证命令

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\jupyter-nbconvert.exe --execute --to notebook --inplace notebooks\market-data-acquisition.ipynb
```

在线测试依赖本机 Tushare MCP；固定快照和文件回放可离线执行。
