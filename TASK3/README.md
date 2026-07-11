# TASK3：双均线策略与无前视回测

本目录是独立的 TASK3 项目。它读取相邻 `通用数据获取` 中的 Yahoo Finance 10 股快照，实现 MA5/MA15 双均线策略、下一交易日开盘成交、模拟交易、绩效指标、可视化 Notebook 和单文件交互式 HTML。

## 直接查看

- Notebook：`notebook/double-moving-average-backtest.ipynb`
- 离线页面：`output/double-moving-average-dashboard.html`

HTML 支持选择股票、起止日期、短/长均线周期、初始资金、单边交易费率和无风险利率，并同步更新价格与信号、净值、回撤、交易明细和 10 股总览。

## 回测口径

- 金叉/死叉使用当日收盘价确认。
- 信号严格在下一交易日开盘成交，避免前视。
- 全仓进出、整数股、不融资、不卖空。
- 买卖两侧均扣可调单边费用。
- 期末未平仓按最后收盘价盯市，不虚构卖出。

## 验证

项目当前复用已安装的工作树 Python 环境：

```powershell
cd D:\BA工作坊\TASK3
D:\BA工作坊\.worktrees\reproducible-market-data\.venv\Scripts\python.exe -m pytest -q
```

## 重新生成

```powershell
cd D:\BA工作坊\TASK3
$python = 'D:\BA工作坊\.worktrees\reproducible-market-data\.venv\Scripts\python.exe'
& $python scripts\build_double_ma_dashboard.py
& $python scripts\build_double_ma_notebook.py
& $python -m nbconvert --execute --to notebook --inplace --ExecutePreprocessor.timeout=180 notebook\double-moving-average-backtest.ipynb
```

如需独立环境，可在本目录创建 `.venv` 并安装 `requirements.lock.txt`。
