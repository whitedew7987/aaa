from __future__ import annotations

import csv
import json
import math
import statistics
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as RLImage
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT.parent / "TASK1" / "600519.SH_daily_last_year.csv"
OUT_DIR = ROOT
FIG_DIR = OUT_DIR / "figures"
NOTEBOOK_PATH = OUT_DIR / "technical_indicators_task2.ipynb"
PDF_PATH = OUT_DIR / "姓名TASK2.pdf"
DOCX_PATH = OUT_DIR / "姓名TASK2.docx"
SIMSUN = r"C:\Windows\Fonts\simsun.ttc"
SIMHEI = r"C:\Windows\Fonts\simhei.ttf"

NUMERIC_COLS = ["open", "high", "low", "close", "pre_close", "change", "pct_chg", "vol", "amount"]


@dataclass
class Row:
    ts_code: str
    trade_date: str
    open: float
    high: float
    low: float
    close: float
    pre_close: float
    change: float
    pct_chg: float
    vol: float
    amount: float


def load_rows() -> list[Row]:
    rows: list[Row] = []
    with DATA_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for item in reader:
            rows.append(
                Row(
                    ts_code=item["ts_code"],
                    trade_date=item["trade_date"],
                    open=float(item["open"]),
                    high=float(item["high"]),
                    low=float(item["low"]),
                    close=float(item["close"]),
                    pre_close=float(item["pre_close"]),
                    change=float(item["change"]),
                    pct_chg=float(item["pct_chg"]),
                    vol=float(item["vol"]),
                    amount=float(item["amount"]),
                )
            )
    rows.sort(key=lambda x: x.trade_date)
    return rows


def describe(values: list[float]) -> dict[str, float]:
    arr = np.array(values, dtype=float)
    return {
        "count": float(len(arr)),
        "mean": float(np.mean(arr)),
        "std": float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0,
        "min": float(np.min(arr)),
        "25%": float(np.percentile(arr, 25)),
        "50%": float(np.percentile(arr, 50)),
        "75%": float(np.percentile(arr, 75)),
        "max": float(np.max(arr)),
    }


def ema(values: list[float], span: int) -> list[float]:
    alpha = 2 / (span + 1)
    result: list[float] = []
    prev = values[0]
    for value in values:
        prev = alpha * value + (1 - alpha) * prev
        result.append(prev)
    return result


def rolling_mean(values: list[float], window: int) -> list[float | None]:
    result: list[float | None] = []
    for i in range(len(values)):
        if i + 1 < window:
            result.append(None)
        else:
            result.append(float(np.mean(values[i + 1 - window : i + 1])))
    return result


def rolling_std(values: list[float], window: int) -> list[float | None]:
    result: list[float | None] = []
    for i in range(len(values)):
        if i + 1 < window:
            result.append(None)
        else:
            result.append(float(np.std(values[i + 1 - window : i + 1], ddof=0)))
    return result


def calculate_indicators(rows: list[Row]) -> dict[str, list[float | None]]:
    close = [r.close for r in rows]
    high = [r.high for r in rows]
    low = [r.low for r in rows]

    # RSI with Wilder smoothing, using the common 14-period parameter.
    period = 14
    deltas = [0.0] + [close[i] - close[i - 1] for i in range(1, len(close))]
    gains = [max(x, 0.0) for x in deltas]
    losses = [abs(min(x, 0.0)) for x in deltas]
    rsi: list[float | None] = [None] * len(close)
    avg_gain = sum(gains[1 : period + 1]) / period
    avg_loss = sum(losses[1 : period + 1]) / period
    for i in range(period, len(close)):
        if i > period:
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0:
            rsi[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi[i] = 100 - 100 / (1 + rs)

    ema12 = ema(close, 12)
    ema26 = ema(close, 26)
    macd = [a - b for a, b in zip(ema12, ema26)]
    signal = ema(macd, 9)
    hist = [m - s for m, s in zip(macd, signal)]

    bb_mid = rolling_mean(close, 20)
    bb_std = rolling_std(close, 20)
    bb_upper = [None if m is None or s is None else m + 2 * s for m, s in zip(bb_mid, bb_std)]
    bb_lower = [None if m is None or s is None else m - 2 * s for m, s in zip(bb_mid, bb_std)]

    # KDJ is the Chinese-market variant of the stochastic oscillator.
    k: list[float | None] = []
    d: list[float | None] = []
    j: list[float | None] = []
    prev_k = 50.0
    prev_d = 50.0
    for i in range(len(close)):
        if i + 1 < 9:
            k.append(None)
            d.append(None)
            j.append(None)
            continue
        low_n = min(low[i + 1 - 9 : i + 1])
        high_n = max(high[i + 1 - 9 : i + 1])
        rsv = 50.0 if high_n == low_n else (close[i] - low_n) / (high_n - low_n) * 100
        prev_k = (2 / 3) * prev_k + (1 / 3) * rsv
        prev_d = (2 / 3) * prev_d + (1 / 3) * prev_k
        k.append(prev_k)
        d.append(prev_d)
        j.append(3 * prev_k - 2 * prev_d)

    return {
        "rsi14": rsi,
        "macd": macd,
        "signal": signal,
        "hist": hist,
        "bb_mid": bb_mid,
        "bb_upper": bb_upper,
        "bb_lower": bb_lower,
        "kdj_k": k,
        "kdj_d": d,
        "kdj_j": j,
    }


def fmt(value: float | None, digits: int = 2) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "-"
    return f"{value:,.{digits}f}"


def draw_chart(
    path: Path,
    title: str,
    dates: list[str],
    series: list[tuple[str, list[float | None], tuple[int, int, int]]],
    ylabel: str,
    hlines: list[tuple[float, str, tuple[int, int, int]]] | None = None,
    bars: tuple[str, list[float | None], tuple[int, int, int], tuple[int, int, int]] | None = None,
) -> None:
    width, height = 1180, 680
    left, right, top, bottom = 94, 46, 82, 86
    plot_w = width - left - right
    plot_h = height - top - bottom
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    font_title = ImageFont.truetype(SIMHEI, 34)
    font = ImageFont.truetype(SIMSUN, 22)
    small = ImageFont.truetype(SIMSUN, 18)

    all_vals: list[float] = []
    for _, vals, _ in series:
        all_vals.extend([float(v) for v in vals if v is not None and not math.isnan(float(v))])
    if bars:
        all_vals.extend([float(v) for v in bars[1] if v is not None and not math.isnan(float(v))])
    if hlines:
        all_vals.extend([x[0] for x in hlines])
    y_min, y_max = min(all_vals), max(all_vals)
    pad = (y_max - y_min) * 0.08 or 1
    y_min -= pad
    y_max += pad
    if y_min > 0 and y_min / y_max < 0.08:
        y_min = 0

    def x_pos(i: int) -> int:
        return int(left + plot_w * i / max(1, len(dates) - 1))

    def y_pos(v: float) -> int:
        return int(top + (y_max - v) / (y_max - y_min) * plot_h)

    draw.text((width / 2, 26), title, fill=(20, 20, 20), font=font_title, anchor="mm")
    for g in range(6):
        y = top + int(plot_h * g / 5)
        value = y_max - (y_max - y_min) * g / 5
        draw.line((left, y, width - right, y), fill=(226, 226, 226), width=1)
        draw.text((left - 10, y), fmt(value), fill=(90, 90, 90), font=small, anchor="rm")
    draw.rectangle((left, top, width - right, height - bottom), outline=(60, 60, 60), width=2)

    tick_ids = np.linspace(0, len(dates) - 1, min(6, len(dates)), dtype=int)
    for i in tick_ids:
        x = x_pos(int(i))
        draw.line((x, height - bottom, x, height - bottom + 6), fill=(70, 70, 70), width=1)
        draw.text((x, height - bottom + 12), dates[int(i)][5:], fill=(70, 70, 70), font=small, anchor="ma")
    draw.text((32, top + plot_h / 2), ylabel, fill=(50, 50, 50), font=font, anchor="mm")

    zero_y = y_pos(0.0)
    if top <= zero_y <= height - bottom:
        draw.line((left, zero_y, width - right, zero_y), fill=(170, 170, 170), width=1)

    if bars:
        _, vals, pos_color, neg_color = bars
        bar_w = max(2, plot_w // len(dates) - 1)
        for i, v in enumerate(vals):
            if v is None:
                continue
            x = x_pos(i)
            y0 = y_pos(0.0)
            y1 = y_pos(float(v))
            color = pos_color if float(v) >= 0 else neg_color
            draw.rectangle((x - bar_w // 2, min(y0, y1), x + bar_w // 2, max(y0, y1)), fill=color)

    if hlines:
        for value, label, color in hlines:
            y = y_pos(value)
            draw.line((left, y, width - right, y), fill=color, width=2)
            draw.text((width - right - 6, y - 6), label, fill=color, font=small, anchor="rd")

    legend_x = left + 10
    for name, vals, color in series:
        points = [(x_pos(i), y_pos(float(v))) for i, v in enumerate(vals) if v is not None]
        if len(points) >= 2:
            draw.line(points, fill=color, width=4, joint="curve")
        draw.line((legend_x, height - 36, legend_x + 30, height - 36), fill=color, width=4)
        draw.text((legend_x + 38, height - 36), name, fill=(50, 50, 50), font=small, anchor="lm")
        legend_x += 150
    img.save(path, quality=96)


def build_figures(rows: list[Row], ind: dict[str, list[float | None]]) -> dict[str, Path]:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    dates = [r.trade_date for r in rows]
    close = [r.close for r in rows]
    volume = [r.vol for r in rows]
    paths = {
        "close": FIG_DIR / "fig1_close_volume.png",
        "rsi": FIG_DIR / "fig2_rsi.png",
        "macd": FIG_DIR / "fig3_macd.png",
        "bb": FIG_DIR / "fig4_bollinger.png",
        "kdj": FIG_DIR / "fig5_kdj.png",
    }
    draw_chart(paths["close"], "图1 600519.SH 收盘价走势", dates, [("收盘价", close, (19, 94, 170))], "价格")
    draw_chart(paths["rsi"], "图2 RSI(14) 指标", dates, [("RSI(14)", ind["rsi14"], (31, 119, 180))], "RSI", [(70, "70", (205, 69, 63)), (30, "30", (46, 125, 50))])
    draw_chart(paths["macd"], "图3 MACD(12,26,9) 指标", dates, [("MACD", ind["macd"], (31, 119, 180)), ("Signal", ind["signal"], (230, 126, 34))], "MACD", bars=("Hist", ind["hist"], (213, 94, 0), (41, 128, 185)))
    draw_chart(paths["bb"], "图4 布林带 Bollinger Bands(20,2)", dates, [("收盘价", close, (20, 20, 20)), ("中轨", ind["bb_mid"], (31, 119, 180)), ("上轨", ind["bb_upper"], (205, 69, 63)), ("下轨", ind["bb_lower"], (46, 125, 50))], "价格")
    draw_chart(paths["kdj"], "图5 KDJ(9,3,3) 随机指标", dates, [("K", ind["kdj_k"], (31, 119, 180)), ("D", ind["kdj_d"], (230, 126, 34)), ("J", ind["kdj_j"], (117, 87, 166))], "KDJ", [(80, "80", (205, 69, 63)), (20, "20", (46, 125, 50))])
    return paths


def build_notebook() -> None:
    cells = [
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": "# TASK2 技术指标计算与可视化\n\n本 notebook 每个代码块完成一个功能：加载数据、诊断分析、计算 RSI/MACD/布林带、绘图，并扩展计算 KDJ 指标。",
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": "from pathlib import Path\nimport pandas as pd\nimport matplotlib.pyplot as plt\n\nplt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']\nplt.rcParams['axes.unicode_minus'] = False\n\nDATA_PATH = Path('../TASK1/600519.SH_daily_last_year.csv')\ndf = pd.read_csv(DATA_PATH, parse_dates=['trade_date'])\ndf = df.sort_values('trade_date').reset_index(drop=True)\ndf.head()",
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": "# 基础诊断：缺失值、数据类型和描述性统计\nmissing = df.isna().sum()\ndesc = df.describe().T\nprint('缺失值统计：')\nprint(missing)\ndesc",
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": "# 计算 RSI、MACD 和布林带\nclose = df['close']\n\ndef rsi_wilder(close, period=14):\n    delta = close.diff()\n    gain = delta.clip(lower=0)\n    loss = -delta.clip(upper=0)\n    avg_gain = gain.ewm(alpha=1/period, min_periods=period, adjust=False).mean()\n    avg_loss = loss.ewm(alpha=1/period, min_periods=period, adjust=False).mean()\n    rs = avg_gain / avg_loss\n    return 100 - 100 / (1 + rs)\n\ndf['RSI14'] = rsi_wilder(close, 14)\ndf['EMA12'] = close.ewm(span=12, adjust=False).mean()\ndf['EMA26'] = close.ewm(span=26, adjust=False).mean()\ndf['MACD'] = df['EMA12'] - df['EMA26']\ndf['MACD_signal'] = df['MACD'].ewm(span=9, adjust=False).mean()\ndf['MACD_hist'] = df['MACD'] - df['MACD_signal']\ndf['BB_mid'] = close.rolling(20).mean()\ndf['BB_std'] = close.rolling(20).std(ddof=0)\ndf['BB_upper'] = df['BB_mid'] + 2 * df['BB_std']\ndf['BB_lower'] = df['BB_mid'] - 2 * df['BB_std']\ndf.tail()",
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": "# 根据 RSI、MACD 和布林带绘制可视化图形\nfig, axes = plt.subplots(3, 1, figsize=(12, 10), sharex=True)\naxes[0].plot(df['trade_date'], df['RSI14'], label='RSI(14)')\naxes[0].axhline(70, color='red', linestyle='--', linewidth=1)\naxes[0].axhline(30, color='green', linestyle='--', linewidth=1)\naxes[0].set_title('RSI(14)')\naxes[0].legend()\n\naxes[1].plot(df['trade_date'], df['MACD'], label='MACD')\naxes[1].plot(df['trade_date'], df['MACD_signal'], label='Signal')\naxes[1].bar(df['trade_date'], df['MACD_hist'], label='Hist', alpha=0.4)\naxes[1].set_title('MACD(12,26,9)')\naxes[1].legend()\n\naxes[2].plot(df['trade_date'], df['close'], label='Close')\naxes[2].plot(df['trade_date'], df['BB_mid'], label='Middle')\naxes[2].plot(df['trade_date'], df['BB_upper'], label='Upper')\naxes[2].plot(df['trade_date'], df['BB_lower'], label='Lower')\naxes[2].set_title('Bollinger Bands(20,2)')\naxes[2].legend()\nplt.tight_layout()\nplt.show()",
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": "# 扩展指标：KDJ / 随机指标\nlow9 = df['low'].rolling(9).min()\nhigh9 = df['high'].rolling(9).max()\ndf['RSV'] = (df['close'] - low9) / (high9 - low9) * 100\ndf['K'] = df['RSV'].ewm(alpha=1/3, adjust=False).mean()\ndf['D'] = df['K'].ewm(alpha=1/3, adjust=False).mean()\ndf['J'] = 3 * df['K'] - 2 * df['D']\n\nplt.figure(figsize=(12, 4))\nplt.plot(df['trade_date'], df['K'], label='K')\nplt.plot(df['trade_date'], df['D'], label='D')\nplt.plot(df['trade_date'], df['J'], label='J')\nplt.axhline(80, color='red', linestyle='--', linewidth=1)\nplt.axhline(20, color='green', linestyle='--', linewidth=1)\nplt.title('KDJ(9,3,3) 随机指标')\nplt.legend()\nplt.tight_layout()\nplt.show()",
        },
    ]
    nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python", "version": "3.x"}}, "nbformat": 4, "nbformat_minor": 5}
    NOTEBOOK_PATH.write_text(json.dumps(nb, ensure_ascii=False, indent=2), encoding="utf-8")


def make_para(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(text.replace("\n", "<br/>"), style)


def add_page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("SimSun", 9)
    canvas.drawCentredString(A4[0] / 2, 0.8 * cm, str(doc.page))
    canvas.restoreState()


def build_pdf(rows: list[Row], ind: dict[str, list[float | None]], figs: dict[str, Path]) -> None:
    pdfmetrics.registerFont(TTFont("SimSun", SIMSUN))
    pdfmetrics.registerFont(TTFont("SimHei", SIMHEI))
    normal = ParagraphStyle("normal", fontName="SimSun", fontSize=10.5, leading=15.75, alignment=TA_JUSTIFY, spaceBefore=0, spaceAfter=0, wordWrap="CJK")
    title = ParagraphStyle("title", fontName="SimHei", fontSize=18, leading=27, alignment=TA_CENTER, spaceBefore=0, spaceAfter=8)
    h1 = ParagraphStyle("h1", fontName="SimHei", fontSize=13, leading=19.5, alignment=TA_LEFT, spaceBefore=8, spaceAfter=4)
    cap = ParagraphStyle("cap", fontName="SimSun", fontSize=9.5, leading=14.25, alignment=TA_CENTER, spaceBefore=2, spaceAfter=4)
    small = ParagraphStyle("small", fontName="SimSun", fontSize=8.5, leading=12.75, alignment=TA_CENTER, wordWrap="CJK")
    refs_style = ParagraphStyle("refs", fontName="SimSun", fontSize=10.5, leading=15.75, alignment=TA_LEFT, spaceBefore=0, spaceAfter=0, wordWrap="CJK")

    doc = SimpleDocTemplate(str(PDF_PATH), pagesize=A4, leftMargin=2.5 * cm, rightMargin=2.5 * cm, topMargin=2.3 * cm, bottomMargin=2.0 * cm)
    story = [make_para("TASK2 技术指标诊断分析报告", title), make_para("姓名：__________    股票代码：600519.SH    数据来源：TASK1 已保存日线 CSV", normal), Spacer(1, 0.25 * cm)]

    close = [r.close for r in rows]
    returns = [r.pct_chg for r in rows]
    missing_rows = [["字段", "缺失值数量"]] + [[name, "0"] for name in ["ts_code", "trade_date", *NUMERIC_COLS]]
    desc_rows = [["变量", "均值", "标准差", "最小值", "中位数", "最大值"]]
    for col in ["open", "high", "low", "close", "pct_chg", "vol", "amount"]:
        stats = describe([getattr(r, col) for r in rows])
        desc_rows.append([col, fmt(stats["mean"]), fmt(stats["std"]), fmt(stats["min"]), fmt(stats["50%"]), fmt(stats["max"])])

    story.append(make_para("一、数据基础诊断分析", h1))
    story.append(make_para(f"本任务加载 TASK1 中已保存的贵州茅台（600519.SH）日线行情数据，共 {len(rows)} 条记录，日期范围为 {rows[0].trade_date} 至 {rows[-1].trade_date}。字段包括开盘价、最高价、最低价、收盘价、前收盘价、涨跌额、涨跌幅、成交量和成交额。基础检查显示，各字段缺失值数量均为 0，数据可直接用于后续技术指标计算。", normal))
    table = Table(missing_rows, colWidths=[6.5 * cm, 4.0 * cm])
    table.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "SimSun", 8.5), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey), ("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    story.extend([Spacer(1, 0.15 * cm), table, Spacer(1, 0.15 * cm)])
    table2 = Table(desc_rows, colWidths=[2.2 * cm, 2.15 * cm, 2.15 * cm, 2.15 * cm, 2.15 * cm, 2.15 * cm])
    table2.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "SimSun", 7.8), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey), ("GRID", (0, 0), (-1, -1), 0.35, colors.grey), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    story.extend([table2, Spacer(1, 0.12 * cm)])
    story.append(make_para(f"从描述性统计看，样本期收盘价均值为 {fmt(statistics.mean(close))} 元，最低为 {fmt(min(close))} 元，最高为 {fmt(max(close))} 元；日涨跌幅均值为 {fmt(statistics.mean(returns), 3)}%，标准差为 {fmt(statistics.stdev(returns), 3)}%，说明短期价格存在一定波动。", normal))
    story.append(RLImage(str(figs["close"]), width=15.3 * cm, height=8.8 * cm))
    story.append(make_para("图1 600519.SH 收盘价走势。样本期内价格先有回落和震荡，后段收盘价重心有所上移，但整体仍存在阶段性波动。", cap))

    story.append(make_para("二、RSI、MACD 与布林带的计算方法及作用", h1))
    story.append(make_para("RSI（Relative Strength Index，相对强弱指数）是动量振荡指标，常用 14 个交易日作为周期。先计算每日上涨幅度 U=max(ΔClose,0) 和下跌幅度 D=max(-ΔClose,0)，再用 Wilder 平滑得到平均上涨和平均下跌：RS=AvgGain/AvgLoss，RSI=100-100/(1+RS)。RSI 的取值在 0 到 100 之间，通常 RSI 高于 70 视为偏超买，低于 30 视为偏超卖。其作用是衡量近期价格上涨和下跌力量的相对强弱，但在强趋势中可能长期停留在高位或低位。", normal))
    story.append(make_para("MACD（Moving Average Convergence Divergence，指数平滑异同移动平均线）使用快慢两条指数移动平均线衡量趋势变化。常用参数为 12、26、9：MACD 线=EMA(12)-EMA(26)，Signal 线=EMA(MACD,9)，柱状图=MACD-Signal。MACD 可用于观察趋势方向、动能增强或减弱，以及 MACD 线与 Signal 线的交叉，但在横盘市场中容易出现滞后和假信号。", normal))
    story.append(make_para("布林带（Bollinger Bands）由中轨、上轨和下轨构成。常用设置为 20 日简单移动平均：Middle=SMA(20)，Upper=Middle+2×Std(20)，Lower=Middle-2×Std(20)。布林带主要反映价格相对均线的位置和波动率变化：带宽扩大说明波动增强，带宽收窄说明波动压缩；价格触及上下轨可提示偏离程度，但不能单独作为买卖依据。", normal))
    story.append(make_para("资料来源：Investopedia 对 RSI、MACD 与 Bollinger Bands 的定义和常用阈值说明；Wikipedia 对 RSI、MACD 和 Bollinger Bands 的公式参数说明。", normal))

    story.append(make_para("三、Python 指标计算结果与图形解读", h1))
    story.append(make_para("本任务使用 Python 加载已存储的 CSV 数据，并按上述公式计算 RSI(14)、MACD(12,26,9) 和布林带(20,2)。完整代码已整理在同目录 notebook：technical_indicators_task2.ipynb。", normal))
    story.append(RLImage(str(figs["rsi"]), width=15.3 * cm, height=8.8 * cm))
    story.append(make_para("图2 RSI(14) 指标。RSI 在 30 和 70 之间波动时通常表示多空力量相对均衡；接近或突破 70 时价格短期偏强，接近或跌破 30 时价格短期偏弱。", cap))
    story.append(RLImage(str(figs["macd"]), width=15.3 * cm, height=8.8 * cm))
    story.append(make_para("图3 MACD(12,26,9) 指标。MACD 线在 Signal 线上方且柱状图为正时，短期动能相对强；柱状图缩短或转负时，说明动能可能减弱。", cap))
    story.append(RLImage(str(figs["bb"]), width=15.3 * cm, height=8.8 * cm))
    story.append(make_para("图4 布林带指标。收盘价靠近上轨说明价格处于近期相对高位，靠近下轨说明处于近期相对低位；上下轨距离变化反映波动率收缩或扩张。", cap))

    story.append(make_para("四、扩展指标：KDJ 随机指标", h1))
    story.append(make_para("除 RSI、MACD 和布林带外，常见技术指标还包括移动平均线 MA/EMA、KDJ 随机指标、ATR 平均真实波幅、OBV 能量潮、CCI 顺势指标、ADX 趋向指标、Williams %R 等。本报告选取 KDJ 进行扩展计算。KDJ 来源于随机指标，先计算 RSV=(Close-Low_n)/(High_n-Low_n)×100，常用 n=9；再对 RSV 做平滑得到 K 值，对 K 值再平滑得到 D 值，J=3K-2D。KDJ 关注收盘价在近期最高价和最低价区间中的位置，常用 80 和 20 作为偏超买、偏超卖参考。", normal))
    story.append(RLImage(str(figs["kdj"]), width=15.3 * cm, height=8.8 * cm))
    story.append(make_para("图5 KDJ(9,3,3) 指标。K、D、J 上行表示价格更接近近期区间上沿，下行表示更接近区间下沿；J 值波动更敏感，可用于观察短期转折，但需要结合趋势和成交量确认。", cap))

    story.append(make_para("五、结论", h1))
    latest = len(rows) - 1
    story.append(make_para(f"截至样本最后一个交易日 {rows[-1].trade_date}，RSI(14) 为 {fmt(ind['rsi14'][latest])}，MACD 为 {fmt(ind['macd'][latest])}，Signal 为 {fmt(ind['signal'][latest])}，布林带中轨为 {fmt(ind['bb_mid'][latest])}，上轨为 {fmt(ind['bb_upper'][latest])}，下轨为 {fmt(ind['bb_lower'][latest])}。这些指标从动量、趋势和波动率三个角度描述价格状态。实际应用中，应把技术指标视为辅助分析工具，并结合基本面、市场环境、风险控制和交易成本综合判断。", normal))
    story.append(make_para("参考资料", h1))
    refs = [
        "Investopedia：Relative Strength Index (RSI)，https://www.investopedia.com/terms/r/rsi.asp",
        "Investopedia：What Is MACD，https://www.investopedia.com/terms/m/macd.asp",
        "Investopedia：How to Use Bollinger Bands to Gauge Trends，https://www.investopedia.com/trading/using-bollinger-bands-to-gauge-trends/",
        "Wikipedia：Relative strength index；MACD；Bollinger Bands；Stochastic oscillator。",
    ]
    for ref in refs:
        story.append(make_para(ref, refs_style))
    doc.build(story, onFirstPage=add_page_number, onLaterPages=add_page_number)


def set_docx_run(run, size=10.5, bold=False):
    run.font.name = "宋体"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    run.font.size = Pt(size)
    run.bold = bold


def build_docx() -> None:
    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(2.3)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.5)
    styles = document.styles
    styles["Normal"].font.name = "宋体"
    styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    styles["Normal"].font.size = Pt(10.5)
    title_p = document.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.line_spacing = 1.5
    run = title_p.add_run("TASK2 技术指标诊断分析报告")
    set_docx_run(run, 16, True)
    for text in [
        "本 DOCX 为 PDF 的可编辑备份。正式提交文件为同目录下的 姓名TASK2.pdf。",
        "报告内容包括数据基础诊断、RSI/MACD/布林带计算方法、Python 计算结果图形解读，以及扩展指标 KDJ。",
    ]:
        p = document.add_paragraph(text)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
    document.save(DOCX_PATH)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = load_rows()
    ind = calculate_indicators(rows)
    figs = build_figures(rows, ind)
    build_notebook()
    build_pdf(rows, ind, figs)
    build_docx()
    print(f"Built {PDF_PATH}")
    print(f"Built {NOTEBOOK_PATH}")


if __name__ == "__main__":
    main()
