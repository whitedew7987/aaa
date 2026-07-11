# TASK3 数据说明

TASK3 不重复保存行情数据，统一读取相邻的 `通用数据获取` 目录：

`..\通用数据获取\data\ten-stocks-3y\50812d4f557b1a3b1ecf86078036f5c4f505ba399c4917e7a62f1ea0da2aaaef\snapshots\fa0c54d02be274616d517ec7517932e1dd7ee09cf3fa610a07a2f78a78fa4d30\normalized.csv`

- 来源：Yahoo Finance
- 频率：日线
- 复权：前复权（qfq）
- 日期：2023-07-10 至 2026-07-10
- 股票：10 支
- 记录：7,280 行，每支 728 行
- 主键：`symbol + trade_date`，无重复

HTML 构建时会将所需 `symbol/trade_date/open/close` 数据嵌入最终文件，因此 `output/double-moving-average-dashboard.html` 可以脱离数据目录离线打开。
