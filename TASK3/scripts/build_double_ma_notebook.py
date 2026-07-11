from __future__ import annotations

from pathlib import Path

import nbformat as nbf


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "notebook" / "double-moving-average-backtest.ipynb"


def code(source: str) -> nbf.NotebookNode:
    return nbf.v4.new_code_cell(source.strip())


def markdown(source: str) -> nbf.NotebookNode:
    return nbf.v4.new_markdown_cell(source.strip())


def main() -> None:
    notebook = nbf.v4.new_notebook()
    notebook["metadata"]["kernelspec"] = {
        "display_name": "Market Data Pipeline (.venv)",
        "language": "python",
        "name": "python3",
    }
    notebook["metadata"]["language_info"] = {"name": "python", "version": "3.12"}
    notebook["cells"] = [
        markdown(
            """
# 10 支股票双均线策略：无前视模拟交易与回测

## tl;dr

本 Notebook 从固定的 Yahoo Finance 前复权快照开始，以默认 MA5/MA15、10 万元初始资金和 0.10% 单边费用，逐股执行“收盘确认信号、下一交易日开盘成交”的回测。下方摘要由本次执行结果自动生成。
"""
        ),
        code(
            """
from pathlib import Path
import sys

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from IPython.display import Markdown, display

cwd = Path.cwd().resolve()
PROJECT_ROOT = next(
    (candidate for candidate in (cwd, *cwd.parents)
     if (candidate / "pyproject.toml").is_file() and (candidate / "src").is_dir()),
    None,
)
if PROJECT_ROOT is None:
    raise RuntimeError("无法从当前目录向上找到含 pyproject.toml 与 src/ 的项目根目录")
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from double_ma_backtest.engine import (
    StrategyParams,
    run_backtest,
    summarize_universe,
    validate_market_data,
)

DATA_PATH = PROJECT_ROOT.parent / "通用数据获取" / "data/ten-stocks-3y/50812d4f557b1a3b1ecf86078036f5c4f505ba399c4917e7a62f1ea0da2aaaef/snapshots/fa0c54d02be274616d517ec7517932e1dd7ee09cf3fa610a07a2f78a78fa4d30/normalized.csv"
SELECTED_SYMBOL = "600519.SH"
PARAMS = StrategyParams(
    short_window=5,
    long_window=15,
    initial_capital=100_000,
    fee_rate=0.001,
    annual_risk_free_rate=0.0,
)

raw = pd.read_csv(DATA_PATH, parse_dates=["trade_date"])
data = validate_market_data(raw)
summary = summarize_universe(data, PARAMS)
best = summary.iloc[0]
positive_count = int((summary["cumulative_return"] > 0).sum())
outperform_count = int((summary["excess_return"] > 0).sum())
display(Markdown(
    f"**默认参数执行摘要：** 10 支股票中有 **{positive_count}** 支取得正策略收益，"
    f"有 **{outperform_count}** 支跑赢各自的买入持有基准。策略累计收益最高的是 "
    f"**{best['symbol']}（{best['cumulative_return']:.2%}）**。这些结果属于样本内回测，"
    "不能视为未来收益保证。"
))
"""
        ),
        markdown(
            """
## Context & Methods

### Key Assumptions

- 数据为 Yahoo Finance 日线前复权 OHLCV；策略只使用 `open` 与 `close`。
- 短均线上穿长均线产生买入信号，下穿产生卖出信号。
- 信号在当日收盘后确认，严格到下一交易日开盘成交，从执行层避免前视。
- 策略逐股独立、全仓进出、整数股、不融资、不卖空；买卖两侧均扣单边费用。
- 期末仍持仓时按最后收盘价盯市，不虚构卖出；胜率仅统计已平仓往返交易。
- 年化按 252 个交易日；买入持有使用相同初始资金、起始开盘价和费用口径。
"""
        ),
        code(
            """
display(pd.DataFrame({
    "参数": ["短均线", "长均线", "初始资金", "单边交易费率", "年化无风险利率", "年化交易日"],
    "值": [PARAMS.short_window, PARAMS.long_window, f"¥{PARAMS.initial_capital:,.0f}",
           f"{PARAMS.fee_rate:.2%}", f"{PARAMS.annual_risk_free_rate:.2%}", PARAMS.annual_trading_days],
}))
"""
        ),
        markdown("## Data\n\n### 1. 加载与质量检查"),
        code(
            """
quality = pd.DataFrame({
    "检查": ["数据行数", "股票数量", "最早交易日", "最晚交易日", "主键重复数", "open 缺失", "close 缺失"],
    "结果": [len(data), data["symbol"].nunique(), data["trade_date"].min().date(),
             data["trade_date"].max().date(), data.duplicated(["symbol", "trade_date"]).sum(),
             data["open"].isna().sum(), data["close"].isna().sum()],
})
print(f"数据文件：{DATA_PATH}")
display(quality)
display(data.groupby("symbol").agg(起始日=("trade_date", "min"), 结束日=("trade_date", "max"), 交易日数=("trade_date", "size")))
"""
        ),
        markdown("## Results\n\n### 2. 默认股票的信号、成交与指标"),
        code(
            """
result = run_backtest(data, SELECTED_SYMBOL, PARAMS)
metric_labels = {
    "cumulative_return": "累计收益率", "annual_return": "年化收益率",
    "annual_volatility": "年化波动率", "sharpe": "夏普比率",
    "max_drawdown": "最大回撤", "win_rate": "已平仓胜率",
    "fill_count": "成交次数", "round_trip_count": "往返交易数",
    "final_equity": "期末权益", "excess_return": "相对买入持有超额收益",
}
metric_table = pd.DataFrame([
    {"指标": metric_labels[key], "数值": value}
    for key, value in result.metrics.items() if key in metric_labels
])
display(metric_table)
display(result.trades.head(12))
"""
        ),
        markdown("### 3. 股价、均线与下一交易日成交标记"),
        code(
            """
buys = result.trades[result.trades["side"] == "BUY"]
sells = result.trades[result.trades["side"] == "SELL"]
fig_price = go.Figure()
fig_price.add_trace(go.Scatter(x=result.series["trade_date"], y=result.series["close"], name="前复权收盘价", line=dict(color="#10233f", width=1.6)))
fig_price.add_trace(go.Scatter(x=result.series["trade_date"], y=result.series["short_ma"], name=f"MA{PARAMS.short_window}", line=dict(color="#e08a00", width=1.4)))
fig_price.add_trace(go.Scatter(x=result.series["trade_date"], y=result.series["long_ma"], name=f"MA{PARAMS.long_window}", line=dict(color="#315c8c", width=1.4, dash="dot")))
fig_price.add_trace(go.Scatter(x=buys["trade_date"], y=buys["price"], name="买入成交", mode="markers", marker=dict(symbol="triangle-up", size=11, color="#008f7a")))
fig_price.add_trace(go.Scatter(x=sells["trade_date"], y=sells["price"], name="卖出成交", mode="markers", marker=dict(symbol="triangle-down", size=11, color="#d94b4b")))
fig_price.update_layout(title=f"{SELECTED_SYMBOL}｜价格、MA{PARAMS.short_window}/MA{PARAMS.long_window} 与成交信号",
                        xaxis_title="交易日", yaxis_title="前复权价格（元）", template="plotly_white", hovermode="x unified", height=520)
fig_price.show(renderer="plotly_mimetype")
"""
        ),
        markdown("### 4. 策略净值、买入持有基准与回撤"),
        code(
            """
fig_performance = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.65, 0.35], vertical_spacing=0.10)
fig_performance.add_trace(go.Scatter(x=result.equity["trade_date"], y=result.equity["equity"] / PARAMS.initial_capital,
                                     name="双均线策略", line=dict(color="#008f7a", width=2.2)), row=1, col=1)
fig_performance.add_trace(go.Scatter(x=result.benchmark["trade_date"], y=result.benchmark["equity"] / PARAMS.initial_capital,
                                     name="买入并持有", line=dict(color="#64748b", width=1.6, dash="dash")), row=1, col=1)
fig_performance.add_trace(go.Scatter(x=result.equity["trade_date"], y=result.equity["drawdown"], name="策略回撤",
                                     fill="tozeroy", line=dict(color="#d94b4b", width=1.4), fillcolor="rgba(217,75,75,.16)"), row=2, col=1)
fig_performance.update_yaxes(title_text="归一化净值", row=1, col=1)
fig_performance.update_yaxes(title_text="回撤", tickformat=".1%", row=2, col=1)
fig_performance.update_layout(title=f"{SELECTED_SYMBOL}｜策略与基准表现", template="plotly_white", hovermode="x unified", height=650)
fig_performance.show(renderer="plotly_mimetype")
"""
        ),
        markdown("### 5. 10 支股票默认参数汇总"),
        code(
            """
display_columns = ["symbol", "cumulative_return", "benchmark_return", "excess_return", "annual_return",
                   "annual_volatility", "sharpe", "max_drawdown", "win_rate", "fill_count", "round_trip_count", "open_position"]
display(summary[display_columns].style.format({
    "cumulative_return": "{:.2%}", "benchmark_return": "{:.2%}", "excess_return": "{:.2%}",
    "annual_return": "{:.2%}", "annual_volatility": "{:.2%}", "sharpe": "{:.2f}",
    "max_drawdown": "{:.2%}", "win_rate": lambda x: "—" if pd.isna(x) else f"{x:.2%}",
}, na_rep="—"))
"""
        ),
        markdown(
            """
## Takeaways

### 结果如何使用

下一个单元格基于本次执行结果生成结论。它比较 10 支股票在同一组 MA5/MA15 参数下的收益和买入持有基准，不进行参数寻优。
"""
        ),
        code(
            """
worst = summary.iloc[-1]
median_return = summary["cumulative_return"].median()
display(Markdown(
    f"- 策略累计收益中位数为 **{median_return:.2%}**；最高为 **{best['symbol']} {best['cumulative_return']:.2%}**，"
    f"最低为 **{worst['symbol']} {worst['cumulative_return']:.2%}**。\\n"
    f"- **{outperform_count}/10** 支股票跑赢各自买入持有基准，说明趋势过滤的效果具有明显标的差异。\\n"
    f"- 默认展示标的 **{SELECTED_SYMBOL}** 的策略收益为 **{result.metrics['cumulative_return']:.2%}**，"
    f"最大回撤为 **{result.metrics['max_drawdown']:.2%}**，成交 **{result.metrics['fill_count']}** 次。\\n"
    "- 本结果未模拟滑点、涨跌停、停牌、最低佣金、印花税差异和成交量约束；参数亦在同一历史样本内观察。"
    "因此它适合课程演示和规则核验，不构成实盘建议或样本外有效性证明。"
))
"""
        ),
        markdown(
            """
### 复现

在项目根目录运行：

```powershell
D:\\BA工作坊\\.worktrees\\reproducible-market-data\\.venv\\Scripts\\python.exe scripts/build_double_ma_notebook.py
D:\\BA工作坊\\.worktrees\\reproducible-market-data\\.venv\\Scripts\\python.exe -m nbconvert --execute --to notebook --inplace notebook/double-moving-average-backtest.ipynb
```

所有核心计算位于 `src/double_ma_backtest/engine.py`，并由 Python 单元测试和 JavaScript 跨语言一致性测试覆盖。
"""
        ),
    ]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    nbf.write(notebook, OUTPUT)
    print(f"Built {OUTPUT}")


if __name__ == "__main__":
    main()
