from __future__ import annotations

import csv
from pathlib import Path

from PIL import Image as PILImage, ImageDraw, ImageFont
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm as rl_cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer


ROOT = Path(__file__).resolve().parent
PDF_PATH = ROOT / "姓名TASK1.pdf"
DOCX_PATH = ROOT / "姓名TASK1.docx"
SIMSUN = r"C:\Windows\Fonts\simsun.ttc"
SIMHEI = r"C:\Windows\Fonts\simhei.ttf"
DATA_PATH = ROOT / "600519.SH_daily_last_year.csv"
CLOSE_CHART_PNG = ROOT / "600519.SH_close_price_curve.png"


TITLE = "TASK1 量化交易基础与 Tushare 股票数据获取"
META = []

SECTIONS = [
    (
        "一、量化交易相较于传统手工交易的优势",
        [
            "量化交易是指利用数学模型、统计方法和计算机程序，对市场数据进行分析并生成交易信号，再按照既定规则执行交易的方法。与依靠人工观察、主观判断和手动下单的传统交易方式相比，量化交易的主要优势体现在以下几个方面。",
            "第一，量化交易具有更强的纪律性。交易规则在程序中被明确写出，买入、卖出、止损、止盈和仓位控制都有固定条件，可以减少情绪波动、临场犹豫、追涨杀跌等人为因素的影响。",
            "第二，量化交易可以处理更大规模的数据。人工交易通常只能同时关注少数股票和指标，而程序可以在较短时间内处理大量股票的价格、成交量、财务指标和技术指标，从而提高信息处理效率。",
            "第三，量化交易便于回测和评估。策略在真实投入之前，可以使用历史数据检验收益率、波动率、最大回撤、胜率等指标，帮助投资者判断策略是否具有可行性和稳定性。",
            "第四，量化交易执行速度更快。程序可以按照预设条件自动生成信号并执行交易，尤其适合需要快速响应价格变化或同时监控多个标的的场景。",
            "第五，量化交易便于风险控制。通过程序化规则，可以设置单只股票持仓比例、行业集中度、最大亏损限制和再平衡机制，使风险管理更加系统化。",
            "当然，量化交易并不等于稳定盈利。模型可能存在过拟合、数据质量问题、交易成本估计不足和市场环境变化等风险，因此仍需要持续验证、监控和优化。",
        ],
    ),
    (
        "二、基本概念解释",
        [
            "1. K线：K线又称蜡烛图，是用来表示某一交易周期内价格变化的图形。以日K线为例，一根K线通常包含开盘价、最高价、最低价和收盘价四个信息。实体部分反映开盘价与收盘价之间的关系，上下影线反映最高价和最低价。K线可以帮助投资者直观观察价格波动、趋势方向和多空力量变化。",
            "2. 基本面：基本面是指影响证券内在价值的经济、行业和公司经营因素。对于股票而言，常见基本面指标包括营业收入、净利润、资产负债率、现金流、行业景气度、公司竞争优势和宏观经济环境等。基本面分析关注“这家公司值不值得投资”，更偏向中长期价值判断。",
            "3. 技术面：技术面是指通过价格、成交量、均线、涨跌幅、K线形态以及各种技术指标来研究市场走势的方法。技术面分析通常认为市场行为会反映在价格和成交量中，重点关注“什么时候买入或卖出”。常见技术指标包括移动平均线、MACD、RSI、布林带等。",
            "基本面和技术面并不是互相排斥的。实际投资中，基本面可用于筛选具有价值或成长性的标的，技术面可用于辅助判断交易时机。",
        ],
    ),
    (
        "三、Tushare 数据获取与 Python 实现",
        [
            "本任务选择贵州茅台（股票代码：600519.SH）作为示例标的。正式运行时，需要先在 Tushare Pro 平台注册账号并获得 token，然后使用 Python 调用 pro.daily 接口获取过去一年每个交易日的日线行情数据。",
            "程序的核心流程包括：设置 token；确定过去一年日期范围；调用 Tushare 的 daily 接口；按交易日期升序排列；保存为 CSV 文件；使用每日收盘价绘制折线图。",
            "输出文件包括数据文件和图像文件，具体文件名由脚本根据股票代码自动生成。数据文件可作为后续量化分析任务的数据基础，图像文件为每日收盘价走势曲线。",
            "图1 每日收盘价曲线的解读：如果曲线整体向上，说明样本期内收盘价重心上移；如果曲线整体向下，说明价格重心回落；如果曲线在区间内反复震荡，说明市场对该股票的估值或预期存在分歧。正式分析时应结合成交量、基本面和市场环境共同判断，不能仅凭收盘价曲线作出投资决策。",
            "说明：由于 Tushare token 属于个人账户凭证，本文档不直接写入 token。提交前可在 fetch_stock_tushare.py 中填入自己的 token 并运行，生成真实 CSV 与图1。",
        ],
    ),
]

CODE = r'''import os
from datetime import date, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import tushare as ts

TOKEN = os.getenv("TUSHARE_TOKEN", "YOUR_TUSHARE_TOKEN_HERE")
TS_CODE = "600519.SH"
OUTPUT_DIR = Path(__file__).resolve().parent

end = date.today()
start = end - timedelta(days=365)

ts.set_token(TOKEN)
pro = ts.pro_api()
df = pro.daily(
    ts_code=TS_CODE,
    start_date=start.strftime("%Y%m%d"),
    end_date=end.strftime("%Y%m%d"),
)

df["trade_date"] = pd.to_datetime(df["trade_date"], format="%Y%m%d")
df = df.sort_values("trade_date").reset_index(drop=True)

csv_path = OUTPUT_DIR / f"{TS_CODE}_daily_last_year.csv"
fig_path = OUTPUT_DIR / f"{TS_CODE}_close_price_curve.png"
df.to_csv(csv_path, index=False, encoding="utf-8-sig")

plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False
plt.figure(figsize=(10, 5), dpi=150)
plt.plot(df["trade_date"], df["close"], linewidth=1.6)
plt.title(f"图1 {TS_CODE}过去一年每日收盘价曲线")
plt.xlabel("交易日期")
plt.ylabel("收盘价")
plt.grid(True, linestyle="--", alpha=0.35)
plt.tight_layout()
plt.savefig(fig_path)
plt.show()
'''


def set_docx_font(run, size=10.5, bold=False):
    run.font.name = "宋体"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    run.font.size = Pt(size)
    run.bold = bold


def set_paragraph_format(paragraph, align=WD_ALIGN_PARAGRAPH.JUSTIFY, line=1.5, before=0, after=0):
    paragraph.alignment = align
    paragraph.paragraph_format.line_spacing = line
    paragraph.paragraph_format.space_before = Pt(before)
    paragraph.paragraph_format.space_after = Pt(after)


def load_close_prices():
    rows = []
    if not DATA_PATH.exists():
        return rows
    with DATA_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for item in reader:
            rows.append((item["trade_date"], float(item["close"])))
    rows.sort(key=lambda x: x[0])
    return rows


def build_close_chart_png():
    rows = load_close_prices()
    if not rows:
        return
    dates = [x[0] for x in rows]
    prices = [x[1] for x in rows]
    width, height = 1180, 650
    left, right, top, bottom = 92, 42, 78, 82
    plot_w = width - left - right
    plot_h = height - top - bottom
    img = PILImage.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    title_font = ImageFont.truetype(SIMHEI, 34)
    font = ImageFont.truetype(SIMSUN, 21)
    small = ImageFont.truetype(SIMSUN, 18)
    y_min = min(prices)
    y_max = max(prices)
    pad = (y_max - y_min) * 0.08 or 1
    y_min -= pad
    y_max += pad

    def x_pos(i: int) -> int:
        return int(left + plot_w * i / max(1, len(prices) - 1))

    def y_pos(v: float) -> int:
        return int(top + (y_max - v) / (y_max - y_min) * plot_h)

    draw.text((width / 2, 28), "图1 600519.SH 每日收盘价走势", fill=(20, 20, 20), font=title_font, anchor="mm")
    for g in range(6):
        y = top + int(plot_h * g / 5)
        value = y_max - (y_max - y_min) * g / 5
        draw.line((left, y, width - right, y), fill=(226, 226, 226), width=1)
        draw.text((left - 10, y), f"{value:,.2f}", fill=(90, 90, 90), font=small, anchor="rm")
    draw.rectangle((left, top, width - right, height - bottom), outline=(60, 60, 60), width=2)
    tick_ids = [round(i * (len(dates) - 1) / 5) for i in range(6)]
    for i in tick_ids:
        x = x_pos(i)
        draw.line((x, height - bottom, x, height - bottom + 6), fill=(70, 70, 70), width=1)
        draw.text((x, height - bottom + 12), dates[i][5:], fill=(70, 70, 70), font=small, anchor="ma")
    draw.text((34, top + plot_h / 2), "收盘价", fill=(50, 50, 50), font=font, anchor="mm")
    points = [(x_pos(i), y_pos(v)) for i, v in enumerate(prices)]
    draw.line(points, fill=(19, 94, 170), width=4, joint="curve")
    draw.line((left + 8, height - 34, left + 42, height - 34), fill=(19, 94, 170), width=4)
    draw.text((left + 50, height - 34), "收盘价", fill=(50, 50, 50), font=small, anchor="lm")
    img.save(CLOSE_CHART_PNG, quality=96)


def close_chart_analysis() -> str:
    rows = load_close_prices()
    if not rows:
        return "图1 展示每日收盘价走势。由于当前目录未找到 CSV 数据文件，图形需在生成数据后重新运行脚本。"
    first_date, first_price = rows[0]
    last_date, last_price = rows[-1]
    min_date, min_price = min(rows, key=lambda x: x[1])
    max_date, max_price = max(rows, key=lambda x: x[1])
    change = (last_price / first_price - 1) * 100
    return (
        f"图1 展示 600519.SH 在 {first_date} 至 {last_date} 期间的每日收盘价走势。"
        f"样本期初收盘价为 {first_price:.2f} 元，期末为 {last_price:.2f} 元，区间涨跌幅约为 {change:.2f}%。"
        f"最高收盘价出现在 {max_date}，为 {max_price:.2f} 元；最低收盘价出现在 {min_date}，为 {min_price:.2f} 元。"
        "从走势看，价格中前段以震荡为主，后段出现较明显回落，说明仅观察收盘价曲线时应同时结合成交量、基本面和市场环境进行判断。"
    )


def build_docx():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(2.8)
    section.right_margin = Cm(2.8)

    normal = doc.styles["Normal"]
    normal.font.name = "宋体"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(10.5)

    title = doc.add_paragraph()
    set_paragraph_format(title, WD_ALIGN_PARAGRAPH.CENTER, 1.5, 0, 0)
    set_docx_font(title.add_run(TITLE), 16, True)

    for item in META:
        p = doc.add_paragraph()
        set_paragraph_format(p, WD_ALIGN_PARAGRAPH.CENTER)
        set_docx_font(p.add_run(item), 10.5)

    for heading, paragraphs in SECTIONS:
        p = doc.add_paragraph()
        set_paragraph_format(p, WD_ALIGN_PARAGRAPH.LEFT, 1.5, 6, 0)
        set_docx_font(p.add_run(heading), 12, True)
        for text in paragraphs:
            p = doc.add_paragraph()
            set_paragraph_format(p)
            set_docx_font(p.add_run(text), 10.5)

    if CLOSE_CHART_PNG.exists():
        doc.add_picture(str(CLOSE_CHART_PNG), width=Cm(15.5))
        p = doc.add_paragraph()
        set_paragraph_format(p, WD_ALIGN_PARAGRAPH.CENTER)
        set_docx_font(p.add_run("图1 600519.SH 每日收盘价走势"), 10.5)
        p = doc.add_paragraph()
        set_paragraph_format(p)
        set_docx_font(p.add_run(close_chart_analysis()), 10.5)

    p = doc.add_paragraph()
    set_paragraph_format(p, WD_ALIGN_PARAGRAPH.LEFT, 1.5, 6, 0)
    set_docx_font(p.add_run("附录：Python 程序核心代码"), 12, True)
    for line in CODE.splitlines():
        p = doc.add_paragraph()
        set_paragraph_format(p, WD_ALIGN_PARAGRAPH.LEFT, 1.0, 0, 0)
        set_docx_font(p.add_run(line), 8.5)

    doc.core_properties.author = ""
    doc.save(DOCX_PATH)


def build_pdf():
    pdfmetrics.registerFont(TTFont("SimSun", SIMSUN))
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "BodyCN",
        parent=styles["Normal"],
        fontName="SimSun",
        fontSize=10.5,
        leading=15.75,
        alignment=TA_JUSTIFY,
        firstLineIndent=21,
        spaceBefore=0,
        spaceAfter=0,
    )
    heading = ParagraphStyle(
        "HeadingCN",
        parent=body,
        fontSize=12,
        leading=18,
        alignment=TA_LEFT,
        firstLineIndent=0,
        spaceBefore=6,
        spaceAfter=0,
    )
    title = ParagraphStyle(
        "TitleCN",
        parent=body,
        fontSize=16,
        leading=24,
        alignment=TA_CENTER,
        firstLineIndent=0,
        spaceBefore=0,
        spaceAfter=8,
    )
    center = ParagraphStyle(
        "CenterCN",
        parent=body,
        alignment=TA_CENTER,
        firstLineIndent=0,
    )
    code_style = ParagraphStyle(
        "Code",
        parent=styles["Code"],
        fontName="SimSun",
        fontSize=7.5,
        leading=9,
        alignment=TA_LEFT,
        leftIndent=0,
    )

    story = [Paragraph(TITLE, title)]
    for item in META:
        story.append(Paragraph(item, center))
    story.append(Spacer(1, 8))

    for section_heading, paragraphs in SECTIONS:
        story.append(Paragraph(section_heading, heading))
        for text in paragraphs:
            story.append(Paragraph(text, body))

    if CLOSE_CHART_PNG.exists():
        story.append(Spacer(1, 8))
        story.append(Image(str(CLOSE_CHART_PNG), width=15.2 * rl_cm, height=8.4 * rl_cm))
        story.append(Paragraph("图1 600519.SH 每日收盘价走势", center))
        story.append(Paragraph(close_chart_analysis(), body))

    story.append(PageBreak())
    story.append(Paragraph("附录：Python 程序核心代码", heading))
    story.append(Preformatted(CODE, code_style))

    doc = SimpleDocTemplate(
        str(PDF_PATH),
        pagesize=A4,
        rightMargin=2.8 * rl_cm,
        leftMargin=2.8 * rl_cm,
        topMargin=2.54 * rl_cm,
        bottomMargin=2.54 * rl_cm,
        title=TITLE,
        author="",
    )
    doc.build(story)


def main():
    build_close_chart_png()
    build_docx()
    build_pdf()
    print(f"created: {DOCX_PATH}")
    print(f"created: {PDF_PATH}")


if __name__ == "__main__":
    main()
