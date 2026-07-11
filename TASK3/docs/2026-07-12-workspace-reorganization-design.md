# BA 工作坊目录整理设计

## 目标

将 `D:\BA工作坊` 的可见业务目录整理为且仅为以下四个文件夹：

1. `TASK1`
2. `TASK2`
3. `TASK3`
4. `通用数据获取`

`.git`、`.worktrees`、`.codex`、`.agents`、`.local_ssh` 等隐藏系统目录保留，不计入四个业务目录，也不移动或删除。根目录只保留必要的隐藏管理文件；现有业务文件归入四个业务目录。

## 安全策略

以隐藏工作树 `D:\BA工作坊\.worktrees\reproducible-market-data` 作为已验证成果来源，复制最新文件到主目录的新结构。整理过程中不删除隐藏工作树、不移动 `.git`、不改写 Git 工作树登记。完成全部验证后，隐藏工作树仍作为回退副本保留。

## 最终目录

```text
D:\BA工作坊
├─ TASK1
├─ TASK2
│  └─ index.html
├─ TASK3
│  ├─ README.md
│  ├─ pyproject.toml
│  ├─ requirements.lock.txt
│  ├─ data说明.md
│  ├─ docs
│  ├─ src
│  ├─ scripts
│  ├─ web
│  ├─ tests
│  ├─ notebook
│  └─ output
└─ 通用数据获取
   ├─ README.md
   ├─ pyproject.toml
   ├─ requirements.lock.txt
   ├─ configs
   ├─ data
   ├─ docs
   ├─ notebooks
   ├─ scripts
   ├─ src
   └─ tests
```

## 迁移映射

### TASK1 与 TASK2

- 保留主目录现有 `TASK1`、`TASK2` 内容。
- 将主目录的 `index.html` 移至 `TASK2\index.html`，因为该页面是 TASK1/TASK2 图表展示入口。
- 不覆盖 TASK1/TASK2 中用户已有的同名报告或图形。

### 通用数据获取

从隐藏工作树复制以下内容：

- `configs`：行情获取 YAML 与 JSON Schema。
- `data`：Yahoo Finance/Tushare 快照、规范化 CSV、Parquet、manifest 和回放数据。
- `docs\data-acquisition-spec.md`：通用数据获取规范。
- `notebooks\market-data-acquisition.ipynb` 与 `notebooks\market-data-10-stocks-3y.ipynb`。
- `scripts\build_notebook.py` 与 `scripts\generate_schema.py`。
- `src\market_data_pipeline`，但不包含双均线专属 `strategies` 子包。
- 通用数据管线相关测试，不包含双均线、HTML 和 Notebook 产物测试。
- 数据管线所需的 `pyproject.toml` 与依赖锁文件；移除仅供 TASK3 使用的 Plotly 依赖。

所有通用数据获取文档和 Notebook 路径改为以 `通用数据获取` 为项目根目录。

### TASK3

从隐藏工作树复制并整理：

- Python 双均线引擎改为 `TASK3\src\double_ma_backtest\engine.py`。
- JavaScript 回测核心、页面交互脚本与样式放入 `TASK3\web`。
- Notebook/HTML 构建脚本放入 `TASK3\scripts`。
- 已执行 Notebook 放入 `TASK3\notebook\double-moving-average-backtest.ipynb`。
- 自包含 HTML 放入 `TASK3\output\double-moving-average-dashboard.html`。
- 双均线、Python/JavaScript 一致性和产物测试放入 `TASK3\tests`。
- 双均线设计与实施文档放入 `TASK3\docs`。

TASK3 不复制 10 支股票数据。统一使用：

`..\通用数据获取\data\ten-stocks-3y\50812d4f557b1a3b1ecf86078036f5c4f505ba399c4917e7a62f1ea0da2aaaef\snapshots\fa0c54d02be274616d517ec7517932e1dd7ee09cf3fa610a07a2f78a78fa4d30\normalized.csv`

Python 包导入统一改为 `double_ma_backtest`，不再把策略放在 `market_data_pipeline.strategies` 下。TASK3 建立独立 `pyproject.toml`，测试 `pythonpath` 指向 `src`。

## 路径与构建规则

- TASK3 脚本通过脚本所在目录定位 `TASK3` 根目录，通过父目录定位 `通用数据获取`，不依赖当前工作目录。
- Notebook 同时支持从 `TASK3` 根目录或 `TASK3\notebook` 启动。
- HTML 构建脚本读取通用数据目录，但最终 HTML 继续嵌入数据与 Plotly，双击即可离线使用。
- JavaScript Node 测试的相对路径改为 TASK3 内部路径。
- README 给出 PowerShell 可直接复制的运行与验证命令。

## 验证

### 通用数据获取

- 配置文件通过 Pydantic 和 JSON Schema 校验。
- 原数据获取管线测试全部通过。
- 10 支股票规范化快照仍为 7,280 行、10 个代码、无主键重复。

### TASK3

- Python 策略测试、JavaScript 一致性测试和产物测试全部通过。
- 默认 MA5/MA15 对 10 支股票的 Python 与 JavaScript 指标保持一致。
- Notebook 从新路径完整执行，所有代码单元格有执行计数且无错误。
- HTML 从新路径重建后仍为单文件、无 CDN、包含 10 支股票和全部交互控件。
- 所有成交继续严格发生在信号日后的下一交易日开盘。

### 根目录

- 排除隐藏系统目录后，顶层文件夹集合必须严格等于 `TASK1`、`TASK2`、`TASK3`、`通用数据获取`。
- 根目录不再存在业务文件 `index.html`，该文件位于 `TASK2`。
- 不删除或改动隐藏工作树中的回退副本。

## 非目标

- 不合并、删除或清理隐藏 Git 工作树。
- 不重写 TASK1/TASK2 报告内容。
- 不重新下载行情数据。
- 不改变双均线策略公式、交易费用和无前视成交口径。
