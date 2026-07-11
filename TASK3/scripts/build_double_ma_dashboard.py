from __future__ import annotations

from pathlib import Path

import pandas as pd
from plotly.offline import get_plotlyjs


ROOT = Path(__file__).resolve().parents[1]
DATA = (
    ROOT.parent
    / "通用数据获取"
    / "data"
    / "ten-stocks-3y"
    / "50812d4f557b1a3b1ecf86078036f5c4f505ba399c4917e7a62f1ea0da2aaaef"
    / "snapshots"
    / "fa0c54d02be274616d517ec7517932e1dd7ee09cf3fa610a07a2f78a78fa4d30"
    / "normalized.csv"
)
OUTPUT = ROOT / "output" / "double-moving-average-dashboard.html"


def safe_script(source: str) -> str:
    return source.replace("</script", "<\\/script")


def main() -> None:
    frame = pd.read_csv(DATA, usecols=["symbol", "trade_date", "open", "close"])
    frame = frame.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
    payload = safe_script(
        frame.to_json(orient="records", date_format="iso", double_precision=15)
    )
    min_date = frame["trade_date"].min()
    max_date = frame["trade_date"].max()
    css = (ROOT / "web" / "double_ma_dashboard.css").read_text(encoding="utf-8")
    core = safe_script((ROOT / "web" / "double_ma_core.js").read_text(encoding="utf-8"))
    app = safe_script((ROOT / "web" / "double_ma_app.js").read_text(encoding="utf-8"))
    plotly = safe_script(get_plotlyjs())
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="10 支股票双均线策略的无前视交互式回测页面">
  <title>双均线策略研究终端</title>
  <style>{css}</style>
</head>
<body>
  <main class="shell">
    <header class="masthead">
      <div>
        <p class="eyebrow">STRATEGY LENS · 10 STOCKS / 3 YEARS</p>
        <h1>双均线策略研究终端</h1>
        <p class="lede">用同一组透明规则查看十支股票：收盘确认金叉或死叉，下一交易日开盘成交。调整参数后，图形、交易记录和绩效指标会在本地重新计算。</p>
      </div>
      <aside class="execution-badge"><strong>无前视执行</strong><br>信号日 ≠ 成交日<br><span id="current-context">准备数据…</span></aside>
    </header>

    <div class="workspace">
      <aside class="controls" aria-label="回测参数">
        <p class="section-label">Backtest controls</p>
        <div class="control"><label for="symbol">股票</label><select id="symbol"></select></div>
        <div class="period-grid">
          <div class="control"><label for="start-date">起始日期</label><input id="start-date" type="date"></div>
          <div class="control"><label for="end-date">结束日期</label><input id="end-date" type="date"></div>
        </div>
        <div class="period-grid">
          <div class="control"><label for="short-window">短均线 <small>交易日</small></label><input id="short-window" type="number" min="1" step="1" value="5"></div>
          <div class="control"><label for="long-window">长均线 <small>交易日</small></label><input id="long-window" type="number" min="2" step="1" value="15"></div>
        </div>
        <div class="control"><label for="initial-capital">初始资金 <small>CNY</small></label><input id="initial-capital" type="number" min="1" step="1000" value="100000"></div>
        <div class="control"><label for="fee-rate">单边交易费率 <small>%</small></label><input id="fee-rate" type="number" min="0" max="99.99" step="0.01" value="0.10"></div>
        <div class="control"><label for="risk-free-rate">年化无风险利率 <small>%</small></label><input id="risk-free-rate" type="number" min="-99" step="0.1" value="0"></div>
        <button class="reset" id="reset" type="button">恢复默认参数</button>
        <p id="status" class="status" role="alert" aria-live="polite"></p>
      </aside>

      <section class="content">
        <section id="metrics" class="metrics" aria-label="核心绩效指标"></section>
        <section class="panel"><div class="panel-head"><h2>价格与交易信号</h2><p>主图可缩放并悬停查看</p></div><div id="price-chart" class="chart" aria-label="股价、长短均线以及买卖成交信号图"></div></section>
        <section class="panel"><div class="panel-head"><h2>资金曲线</h2><p>策略与买入持有使用同一初始资金</p></div><div id="equity-chart" class="chart compact" aria-label="策略与买入持有净值曲线"></div></section>
        <section class="panel"><div class="panel-head"><h2>回撤</h2><p>相对历史权益峰值</p></div><div id="drawdown-chart" class="chart compact" aria-label="策略回撤曲线"></div></section>
        <section class="panel"><div class="panel-head"><h2>交易明细</h2><p>信号日和成交日分列展示</p></div><div id="trade-table"></div></section>
        <section class="panel"><div class="panel-head"><h2>10 支股票总览</h2><p>按当前公共参数的策略累计收益排序</p></div><div id="universe-table"></div></section>
        <section class="panel" id="methodology">
          <div class="panel-head"><h2>方法与边界</h2><p>课程级日线回测，不等同于实盘成交</p></div>
          <div class="methodology">
            <article><h3>信号与成交</h3><p>短均线上穿长均线买入，下穿卖出。信号使用当日收盘价确认，严格在下一交易日开盘成交。</p></article>
            <article><h3>资金与费用</h3><p>全仓进出、整数股、不融资不卖空，买卖两侧均按单边费率收费；期末持仓按最后收盘价盯市。</p></article>
            <article><h3>数据与局限</h3><p>Yahoo Finance 前复权日线，覆盖 {min_date} 至 {max_date}。未模拟滑点、涨跌停、停牌、最低佣金和成交量约束。</p></article>
          </div>
        </section>
      </section>
    </div>
    <footer class="footer">数据来源：本地 Yahoo Finance 规范化快照 · 年化交易日 252 · 页面不发起网络请求</footer>
  </main>
  <script>window.DOUBLE_MA_DATA={payload};window.DOUBLE_MA_META={{minDate:"{min_date}",maxDate:"{max_date}",rows:{len(frame)},symbols:{frame['symbol'].nunique()}}};</script>
  <script>/* plotly.js offline runtime */\n{plotly}</script>
  <script>{core}</script>
  <script>{app}</script>
</body>
</html>
"""
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(html, encoding="utf-8", newline="\n")
    print(f"Built {OUTPUT}")
    print(f"Rows: {len(frame):,}; symbols: {frame['symbol'].nunique()}; bytes: {OUTPUT.stat().st_size:,}")


if __name__ == "__main__":
    main()
