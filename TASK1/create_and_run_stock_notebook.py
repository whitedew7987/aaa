from __future__ import annotations

import contextlib
import io
import json
import traceback
from pathlib import Path


ROOT = Path(__file__).resolve().parent
NOTEBOOK_PATH = ROOT / "fetch_600519_tushare_mcp.ipynb"


def code_cell(source: str) -> dict:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": source.strip("\n").splitlines(keepends=True),
    }


def markdown_cell(source: str) -> dict:
    return {
        "cell_type": "markdown",
        "metadata": {},
        "source": source.strip("\n").splitlines(keepends=True),
    }


cells = [
    markdown_cell(
        """
# TASK1 - 通过本机 Tushare MCP 获取 600519.SH 日线数据

本 Notebook 按功能拆分代码块：配置参数、调用 MCP、获取数据、整理数据、保存 CSV、绘制收盘价曲线、输出摘要。
"""
    ),
    code_cell(
        r'''
from __future__ import annotations

import html
import json
import math
import tomllib
import urllib.request
from pathlib import Path

import pandas as pd

TS_CODE = "600519.SH"
START_DATE = "20250704"
END_DATE = "20260704"

WORKDIR = Path.cwd()
OUTPUT_DIR = WORKDIR if WORKDIR.name == "TASK1" else WORKDIR / "TASK1"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

CSV_PATH = OUTPUT_DIR / f"{TS_CODE}_daily_last_year.csv"
SVG_PATH = OUTPUT_DIR / f"{TS_CODE}_close_price_curve.svg"
KLINE_SVG_PATH = OUTPUT_DIR / f"{TS_CODE}_kline_chart.svg"
MONTHLY_VOLUME_CSV_PATH = OUTPUT_DIR / f"{TS_CODE}_monthly_volume_analysis.csv"
MONTHLY_VOLUME_SVG_PATH = OUTPUT_DIR / f"{TS_CODE}_monthly_volume_chart.svg"

print(f"股票代码: {TS_CODE}")
print(f"查询区间: {START_DATE} - {END_DATE}")
print(f"输出目录: {OUTPUT_DIR}")
'''
    ),
    code_cell(
        r'''
def load_tushare_mcp_url() -> str:
    """读取本机 Codex 配置中的 Tushare MCP URL。"""
    config_path = Path.home() / ".codex" / "config.toml"
    with config_path.open("rb") as f:
        config = tomllib.load(f)
    return config["mcp_servers"]["tushareMcp"]["url"]


def parse_sse_json_response(raw: str) -> dict:
    """MCP HTTP 返回 text/event-stream，这里提取 data 行里的 JSON-RPC 响应。"""
    data_lines = []
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            data_lines.append(line[len("data:"):].strip())
    if not data_lines:
        raise RuntimeError(f"未找到 MCP data 响应: {raw[:300]}")
    return json.loads("\n".join(data_lines))


def mcp_post(url: str, payload: dict, timeout: int = 60) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
        method="POST",
    )
    raw = urllib.request.urlopen(request, timeout=timeout).read().decode("utf-8")
    response = parse_sse_json_response(raw)
    if "error" in response:
        raise RuntimeError(response["error"])
    return response


MCP_URL = load_tushare_mcp_url()
print("已从本机 Codex 配置读取 Tushare MCP URL（token 已隐藏，不在输出中展示）。")
'''
    ),
    code_cell(
        r'''
def initialize_mcp(url: str) -> None:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "task1-stock-notebook", "version": "1.0"},
        },
    }
    response = mcp_post(url, payload)
    server = response["result"]["serverInfo"]
    print(f"MCP 初始化成功: {server['name']} {server['version']}")


initialize_mcp(MCP_URL)
'''
    ),
    code_cell(
        r'''
def fetch_daily_from_mcp(url: str, ts_code: str, start_date: str, end_date: str) -> list[dict]:
    payload = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {
            "name": "daily",
            "arguments": {
                "ts_code": ts_code,
                "start_date": start_date,
                "end_date": end_date,
            },
        },
    }
    response = mcp_post(url, payload)
    result = response["result"]
    if result.get("isError"):
        raise RuntimeError(result)
    text = result["content"][0]["text"]
    return json.loads(text)


raw_records = fetch_daily_from_mcp(MCP_URL, TS_CODE, START_DATE, END_DATE)
print(f"通过 Tushare MCP 获取原始记录数: {len(raw_records)}")
print(raw_records[0])
'''
    ),
    code_cell(
        r'''
df = pd.DataFrame(raw_records)
df["trade_date"] = pd.to_datetime(df["trade_date"], format="%Y%m%d")
df = df.sort_values("trade_date").reset_index(drop=True)

numeric_cols = ["open", "high", "low", "close", "pre_close", "change", "pct_chg", "vol", "amount"]
for col in numeric_cols:
    df[col] = pd.to_numeric(df[col], errors="coerce")

print(f"整理后记录数: {len(df)}")
print(f"最早交易日: {df['trade_date'].min().date()}")
print(f"最晚交易日: {df['trade_date'].max().date()}")
df.head()
'''
    ),
    code_cell(
        r'''
df.to_csv(CSV_PATH, index=False, encoding="utf-8-sig")
print(f"CSV 已保存: {CSV_PATH}")
print(f"CSV 行数: {len(df)}")
'''
    ),
    code_cell(
        r'''
def make_close_price_svg(data: pd.DataFrame, path: Path) -> None:
    width, height = 1100, 560
    left, right, top, bottom = 85, 35, 55, 75
    plot_w = width - left - right
    plot_h = height - top - bottom

    closes = data["close"].astype(float).tolist()
    dates = data["trade_date"].dt.strftime("%Y-%m-%d").tolist()
    y_min, y_max = min(closes), max(closes)
    y_pad = (y_max - y_min) * 0.08 if y_max > y_min else 1
    y_min -= y_pad
    y_max += y_pad

    def x_pos(i: int) -> float:
        return left + (i / (len(closes) - 1)) * plot_w if len(closes) > 1 else left

    def y_pos(v: float) -> float:
        return top + (y_max - v) / (y_max - y_min) * plot_h

    points = " ".join(f"{x_pos(i):.2f},{y_pos(v):.2f}" for i, v in enumerate(closes))

    y_ticks = []
    for j in range(6):
        value = y_min + (y_max - y_min) * j / 5
        y = y_pos(value)
        y_ticks.append((value, y))

    x_tick_indexes = sorted(set(round(i * (len(data) - 1) / 5) for i in range(6)))

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:"Microsoft YaHei","SimSun",Arial,sans-serif;font-size:14px;fill:#222}.title{font-size:22px;font-weight:700}.axis{stroke:#333;stroke-width:1.2}.grid{stroke:#d9d9d9;stroke-dasharray:4 4}.line{fill:none;stroke:#1f77b4;stroke-width:2.4}</style>',
        f'<text class="title" x="{width/2}" y="30" text-anchor="middle">图1 {html.escape(TS_CODE)} 过去一年每日收盘价曲线</text>',
    ]

    for value, y in y_ticks:
        parts.append(f'<line class="grid" x1="{left}" y1="{y:.2f}" x2="{width-right}" y2="{y:.2f}"/>')
        parts.append(f'<text x="{left-10}" y="{y+5:.2f}" text-anchor="end">{value:.2f}</text>')

    parts.extend([
        f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}"/>',
        f'<line class="axis" x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}"/>',
        f'<polyline class="line" points="{points}"/>',
        f'<text x="{left + plot_w/2}" y="{height-20}" text-anchor="middle">交易日期</text>',
        f'<text x="22" y="{top + plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top + plot_h/2})">收盘价</text>',
    ])

    for idx in x_tick_indexes:
        x = x_pos(idx)
        parts.append(f'<line class="axis" x1="{x:.2f}" y1="{height-bottom}" x2="{x:.2f}" y2="{height-bottom+5}"/>')
        parts.append(f'<text x="{x:.2f}" y="{height-bottom+25}" text-anchor="middle">{dates[idx]}</text>')

    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


make_close_price_svg(df, SVG_PATH)
print(f"收盘价曲线图已保存: {SVG_PATH}")
'''
    ),
    code_cell(
        r'''
def make_kline_svg(data: pd.DataFrame, path: Path) -> None:
    width, height = 1280, 620
    left, right, top, bottom = 85, 35, 58, 82
    plot_w = width - left - right
    plot_h = height - top - bottom

    values = pd.concat([data["open"], data["high"], data["low"], data["close"]]).astype(float)
    y_min, y_max = float(values.min()), float(values.max())
    y_pad = (y_max - y_min) * 0.08 if y_max > y_min else 1
    y_min -= y_pad
    y_max += y_pad

    n = len(data)
    step = plot_w / max(n, 1)
    candle_w = max(2.0, min(8.0, step * 0.62))

    def x_pos(i: int) -> float:
        return left + step * i + step / 2

    def y_pos(v: float) -> float:
        return top + (y_max - v) / (y_max - y_min) * plot_h

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:"Microsoft YaHei","SimSun",Arial,sans-serif;font-size:14px;fill:#222}.title{font-size:22px;font-weight:700}.axis{stroke:#333;stroke-width:1.2}.grid{stroke:#dedede;stroke-dasharray:4 4}.up{stroke:#d62728;fill:#d62728}.down{stroke:#2ca02c;fill:#2ca02c}</style>',
        f'<text class="title" x="{width/2}" y="31" text-anchor="middle">图2 {html.escape(TS_CODE)} 过去一年日K线图</text>',
    ]

    for j in range(6):
        value = y_min + (y_max - y_min) * j / 5
        y = y_pos(value)
        parts.append(f'<line class="grid" x1="{left}" y1="{y:.2f}" x2="{width-right}" y2="{y:.2f}"/>')
        parts.append(f'<text x="{left-10}" y="{y+5:.2f}" text-anchor="end">{value:.2f}</text>')

    parts.extend([
        f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}"/>',
        f'<line class="axis" x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}"/>',
    ])

    for i, row in data.iterrows():
        open_price = float(row["open"])
        close_price = float(row["close"])
        high_price = float(row["high"])
        low_price = float(row["low"])
        x = x_pos(i)
        y_high = y_pos(high_price)
        y_low = y_pos(low_price)
        y_open = y_pos(open_price)
        y_close = y_pos(close_price)
        cls = "up" if close_price >= open_price else "down"
        body_top = min(y_open, y_close)
        body_h = max(abs(y_close - y_open), 1.0)
        parts.append(f'<line class="{cls}" x1="{x:.2f}" y1="{y_high:.2f}" x2="{x:.2f}" y2="{y_low:.2f}" stroke-width="1"/>')
        parts.append(f'<rect class="{cls}" x="{x-candle_w/2:.2f}" y="{body_top:.2f}" width="{candle_w:.2f}" height="{body_h:.2f}"/>')

    x_tick_indexes = sorted(set(round(i * (n - 1) / 5) for i in range(6)))
    dates = data["trade_date"].dt.strftime("%Y-%m-%d").tolist()
    for idx in x_tick_indexes:
        x = x_pos(idx)
        parts.append(f'<line class="axis" x1="{x:.2f}" y1="{height-bottom}" x2="{x:.2f}" y2="{height-bottom+5}"/>')
        parts.append(f'<text x="{x:.2f}" y="{height-bottom+26}" text-anchor="middle">{dates[idx]}</text>')

    parts.extend([
        f'<text x="{left + plot_w/2}" y="{height-22}" text-anchor="middle">交易日期</text>',
        f'<text x="22" y="{top + plot_h/2}" text-anchor="middle" transform="rotate(-90 22 {top + plot_h/2})">价格</text>',
        f'<text x="{width-250}" y="34" fill="#d62728">红色：收盘价高于或等于开盘价</text>',
        f'<text x="{width-250}" y="56" fill="#2ca02c">绿色：收盘价低于开盘价</text>',
        "</svg>",
    ])
    path.write_text("\n".join(parts), encoding="utf-8")


make_kline_svg(df, KLINE_SVG_PATH)
print(f"K线图已保存: {KLINE_SVG_PATH}")
'''
    ),
    code_cell(
        r'''
monthly_volume = (
    df.assign(month=df["trade_date"].dt.to_period("M").astype(str))
    .groupby("month", as_index=False)
    .agg(
        trading_days=("trade_date", "count"),
        total_volume=("vol", "sum"),
        avg_daily_volume=("vol", "mean"),
    )
)
monthly_volume["volume_change"] = monthly_volume["total_volume"].diff()
monthly_volume["volume_change_pct"] = monthly_volume["total_volume"].pct_change() * 100
monthly_volume.to_csv(MONTHLY_VOLUME_CSV_PATH, index=False, encoding="utf-8-sig")

print("每月成交量变化分析：")
for _, row in monthly_volume.iterrows():
    month = row["month"]
    total = row["total_volume"]
    avg = row["avg_daily_volume"]
    days = int(row["trading_days"])
    if pd.isna(row["volume_change"]):
        trend = "首月，无环比数据"
    else:
        direction = "增加" if row["volume_change"] > 0 else "减少" if row["volume_change"] < 0 else "基本持平"
        trend = f"较上月{direction} {abs(row['volume_change']):.2f}，环比 {row['volume_change_pct']:.2f}%"
    print(f"{month}: 交易日 {days} 天，总成交量 {total:.2f}，日均成交量 {avg:.2f}，{trend}")

print(f"月成交量分析表已保存: {MONTHLY_VOLUME_CSV_PATH}")
monthly_volume
'''
    ),
    code_cell(
        r'''
def make_monthly_volume_svg(data: pd.DataFrame, path: Path) -> None:
    width, height = 1100, 560
    left, right, top, bottom = 95, 35, 58, 90
    plot_w = width - left - right
    plot_h = height - top - bottom

    months = data["month"].tolist()
    volumes = data["total_volume"].astype(float).tolist()
    y_max = max(volumes) * 1.12 if volumes else 1
    step = plot_w / max(len(months), 1)
    bar_w = min(48, step * 0.58)

    def y_pos(v: float) -> float:
        return top + (y_max - v) / y_max * plot_h

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:"Microsoft YaHei","SimSun",Arial,sans-serif;font-size:14px;fill:#222}.title{font-size:22px;font-weight:700}.axis{stroke:#333;stroke-width:1.2}.grid{stroke:#dedede;stroke-dasharray:4 4}.bar{fill:#4c78a8}.label{font-size:12px}</style>',
        f'<text class="title" x="{width/2}" y="31" text-anchor="middle">图3 {html.escape(TS_CODE)} 每月成交量变化</text>',
    ]

    for j in range(6):
        value = y_max * j / 5
        y = y_pos(value)
        parts.append(f'<line class="grid" x1="{left}" y1="{y:.2f}" x2="{width-right}" y2="{y:.2f}"/>')
        parts.append(f'<text x="{left-10}" y="{y+5:.2f}" text-anchor="end">{value:.0f}</text>')

    parts.extend([
        f'<line class="axis" x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}"/>',
        f'<line class="axis" x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}"/>',
    ])

    for i, (month, volume) in enumerate(zip(months, volumes)):
        x = left + step * i + step / 2
        y = y_pos(volume)
        bar_h = height - bottom - y
        parts.append(f'<rect class="bar" x="{x-bar_w/2:.2f}" y="{y:.2f}" width="{bar_w:.2f}" height="{bar_h:.2f}"/>')
        parts.append(f'<text class="label" x="{x:.2f}" y="{height-bottom+24}" text-anchor="middle" transform="rotate(35 {x:.2f} {height-bottom+24})">{month}</text>')

    parts.extend([
        f'<text x="{left + plot_w/2}" y="{height-18}" text-anchor="middle">月份</text>',
        f'<text x="25" y="{top + plot_h/2}" text-anchor="middle" transform="rotate(-90 25 {top + plot_h/2})">月成交量</text>',
        "</svg>",
    ])
    path.write_text("\n".join(parts), encoding="utf-8")


make_monthly_volume_svg(monthly_volume, MONTHLY_VOLUME_SVG_PATH)
print(f"月成交量变化图已保存: {MONTHLY_VOLUME_SVG_PATH}")
'''
    ),
    code_cell(
        r'''
summary = {
    "股票代码": TS_CODE,
    "记录数": len(df),
    "开始交易日": str(df["trade_date"].min().date()),
    "结束交易日": str(df["trade_date"].max().date()),
    "期初收盘价": float(df.iloc[0]["close"]),
    "期末收盘价": float(df.iloc[-1]["close"]),
    "区间最高收盘价": float(df["close"].max()),
    "区间最低收盘价": float(df["close"].min()),
    "CSV文件": str(CSV_PATH),
    "曲线图文件": str(SVG_PATH),
    "K线图文件": str(KLINE_SVG_PATH),
    "月成交量分析表": str(MONTHLY_VOLUME_CSV_PATH),
    "月成交量变化图": str(MONTHLY_VOLUME_SVG_PATH),
}

for key, value in summary.items():
    print(f"{key}: {value}")
'''
    ),
]


notebook = {
    "cells": cells,
    "metadata": {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3",
        },
        "language_info": {
            "name": "python",
            "pygments_lexer": "ipython3",
        },
    },
    "nbformat": 4,
    "nbformat_minor": 5,
}


def write_notebook(path: Path, nb: dict) -> None:
    path.write_text(json.dumps(nb, ensure_ascii=False, indent=2), encoding="utf-8")


def execute_notebook(nb: dict) -> dict:
    namespace: dict = {}
    execution_count = 1
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue

        source = "".join(cell["source"])
        cell["execution_count"] = execution_count
        execution_count += 1

        stdout = io.StringIO()
        try:
            with contextlib.redirect_stdout(stdout):
                exec(compile(source, f"<cell {cell['execution_count']}>", "exec"), namespace)
        except Exception as exc:
            cell["outputs"] = []
            if stdout.getvalue():
                cell["outputs"].append(
                    {"output_type": "stream", "name": "stdout", "text": stdout.getvalue().splitlines(keepends=True)}
                )
            cell["outputs"].append(
                {
                    "output_type": "error",
                    "ename": exc.__class__.__name__,
                    "evalue": str(exc),
                    "traceback": traceback.format_exc().splitlines(),
                }
            )
            raise
        else:
            cell["outputs"] = []
            if stdout.getvalue():
                cell["outputs"].append(
                    {"output_type": "stream", "name": "stdout", "text": stdout.getvalue().splitlines(keepends=True)}
                )
    return nb


def main() -> None:
    write_notebook(NOTEBOOK_PATH, notebook)
    executed = execute_notebook(notebook)
    write_notebook(NOTEBOOK_PATH, executed)
    print(f"Notebook generated and executed: {NOTEBOOK_PATH}")


if __name__ == "__main__":
    main()
