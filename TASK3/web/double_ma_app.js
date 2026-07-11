(function () {
  "use strict";
  const $ = (selector) => document.querySelector(selector);
  const controls = {};
  const plotConfig = { responsive: true, displaylogo: false, modeBarButtonsToRemove: ["lasso2d", "select2d"] };
  const colors = { ink: "#10233f", muted: "#64748b", buy: "#008f7a", sell: "#d94b4b", short: "#e08a00", long: "#315c8c", grid: "#e3e9ef" };
  const defaults = { symbol: "600519.SH", shortWindow: 5, longWindow: 15, initialCapital: 100000, feePercent: 0.10, riskFreePercent: 0 };

  function fmtMoney(value) { return Number(value).toLocaleString("zh-CN", { maximumFractionDigits: 2 }); }
  function fmtPct(value) { return value == null ? "—" : `${(Number(value) * 100).toFixed(2)}%`; }
  function fmtNumber(value) { return value == null ? "—" : Number(value).toFixed(2); }
  function layout(title, subtitle, height) {
    return { title: { text: `${title}<br><span style="font-size:11px;color:${colors.muted}">${subtitle}</span>`, x: 0, xanchor: "left" },
      height, margin: { l: 58, r: 22, t: 64, b: 48 }, paper_bgcolor: "#ffffff", plot_bgcolor: "#ffffff",
      font: { family: "Microsoft YaHei, sans-serif", color: colors.ink, size: 11 }, hovermode: "x unified",
      xaxis: { gridcolor: colors.grid, rangeslider: { visible: false } }, yaxis: { gridcolor: colors.grid, zerolinecolor: colors.grid },
      legend: { orientation: "h", y: 1.09, x: 1, xanchor: "right" } };
  }
  function selectedDates() { return { startDate: controls.startDate.value, endDate: controls.endDate.value }; }
  function readParams() {
    return { shortWindow: Number(controls.shortWindow.value), longWindow: Number(controls.longWindow.value),
      initialCapital: Number(controls.initialCapital.value), feeRate: Number(controls.feeRate.value) / 100,
      annualRiskFreeRate: Number(controls.riskFreeRate.value) / 100, annualTradingDays: 252 };
  }
  function tone(value) { return value > 0 ? "good" : value < 0 ? "bad" : ""; }
  function renderMetrics(result) {
    const items = [
      ["策略累计收益", fmtPct(result.metrics.cumulativeReturn), `期末权益 ¥${fmtMoney(result.metrics.finalEquity)}`, tone(result.metrics.cumulativeReturn)],
      ["年化收益", fmtPct(result.metrics.annualReturn), "252 个交易日年化", tone(result.metrics.annualReturn)],
      ["年化波动率", fmtPct(result.metrics.annualVolatility), "基于每日权益收益", ""],
      ["夏普比率", fmtNumber(result.metrics.sharpe), "可调无风险利率", tone(result.metrics.sharpe || 0)],
      ["最大回撤", fmtPct(result.metrics.maxDrawdown), "历史峰值至谷值", "bad"],
      ["已平仓胜率", fmtPct(result.metrics.winRate), `${result.metrics.roundTripCount} 笔往返交易`, tone((result.metrics.winRate || 0) - 0.5)],
      ["成交次数", String(result.metrics.fillCount), result.openPosition ? "期末仍有持仓" : "期末空仓", ""],
      ["超额收益", fmtPct(result.metrics.excessReturn), `买入持有 ${fmtPct(result.benchmarkMetrics.cumulativeReturn)}`, tone(result.metrics.excessReturn)],
    ];
    $("#metrics").innerHTML = items.map(([label, value, note, itemTone]) =>
      `<article class="metric" data-tone="${itemTone}"><span>${label}</span><strong>${value}</strong><em>${note}</em></article>`).join("");
  }
  function renderPriceChart(result) {
    const buys = result.trades.filter((row) => row.side === "BUY");
    const sells = result.trades.filter((row) => row.side === "SELL");
    const traces = [
      { x: result.series.map(r => r.tradeDate), y: result.series.map(r => r.close), name: "前复权收盘价", mode: "lines", line: { color: colors.ink, width: 1.7 } },
      { x: result.series.map(r => r.tradeDate), y: result.series.map(r => r.shortMA), name: `短均线 MA${result.params.shortWindow}`, mode: "lines", line: { color: colors.short, width: 1.5 } },
      { x: result.series.map(r => r.tradeDate), y: result.series.map(r => r.longMA), name: `长均线 MA${result.params.longWindow}`, mode: "lines", line: { color: colors.long, width: 1.5, dash: "dot" } },
      { x: buys.map(r => r.tradeDate), y: buys.map(r => r.price), name: "买入成交", mode: "markers", marker: { symbol: "triangle-up", color: colors.buy, size: 11, line: { color: "#fff", width: 1 } } },
      { x: sells.map(r => r.tradeDate), y: sells.map(r => r.price), name: "卖出成交", mode: "markers", marker: { symbol: "triangle-down", color: colors.sell, size: 11, line: { color: "#fff", width: 1 } } },
    ];
    Plotly.react("price-chart", traces, layout(`${result.symbol}｜价格、均线与成交信号`, "信号由收盘确认，标记显示下一交易日开盘成交价", 440), plotConfig);
  }
  function renderEquityChart(result) {
    const base = result.params.initialCapital;
    const traces = [
      { x: result.equity.map(r => r.tradeDate), y: result.equity.map(r => r.equity / base), name: "双均线策略", mode: "lines", line: { color: colors.buy, width: 2.3 } },
      { x: result.benchmark.map(r => r.tradeDate), y: result.benchmark.map(r => r.equity / base), name: "买入并持有", mode: "lines", line: { color: colors.muted, width: 1.6, dash: "dash" } },
    ];
    const chartLayout = layout("策略与买入持有净值", "初始净值 = 1；两者使用相同资金与单边费用", 330);
    chartLayout.yaxis.tickformat = ".2f";
    Plotly.react("equity-chart", traces, chartLayout, plotConfig);
  }
  function renderDrawdownChart(result) {
    const trace = { x: result.equity.map(r => r.tradeDate), y: result.equity.map(r => r.drawdown), name: "策略回撤", mode: "lines", fill: "tozeroy", line: { color: colors.sell, width: 1.5 }, fillcolor: "rgba(217,75,75,.16)" };
    const chartLayout = layout("策略回撤", "当前权益相对历史最高权益的跌幅", 300);
    chartLayout.yaxis.tickformat = ".1%";
    Plotly.react("drawdown-chart", [trace], chartLayout, plotConfig);
  }
  function renderTrades(result) {
    const target = $("#trade-table");
    if (!result.trades.length) { target.innerHTML = '<div class="empty">所选区间没有可成交信号。</div>'; return; }
    target.innerHTML = `<div class="table-wrap"><table><thead><tr><th>方向</th><th>信号日</th><th>成交日</th><th>成交价</th><th>股数</th><th>费用</th><th>净盈亏</th><th>收益率</th><th>持有天数</th></tr></thead><tbody>${result.trades.map(row =>
      `<tr><td class="${row.side.toLowerCase()}">${row.side === "BUY" ? "买入" : "卖出"}</td><td>${row.signalDate}</td><td>${row.tradeDate}</td><td>${fmtMoney(row.price)}</td><td>${row.shares}</td><td>${fmtMoney(row.fee)}</td><td>${row.netPnl == null ? "—" : fmtMoney(row.netPnl)}</td><td>${row.returnRate == null ? "—" : fmtPct(row.returnRate)}</td><td>${row.holdingDays == null ? "—" : row.holdingDays}</td></tr>`).join("")}</tbody></table></div>`;
  }
  function renderUniverse(rows) {
    $("#universe-table").innerHTML = `<div class="table-wrap"><table><thead><tr><th>排名</th><th>股票</th><th>策略收益</th><th>买入持有</th><th>超额收益</th><th>夏普</th><th>最大回撤</th><th>胜率</th><th>成交</th></tr></thead><tbody>${rows.map((row, index) =>
      `<tr><td>${index + 1}</td><td>${row.symbol}</td><td>${fmtPct(row.cumulativeReturn)}</td><td>${fmtPct(row.benchmarkReturn)}</td><td>${fmtPct(row.excessReturn)}</td><td>${fmtNumber(row.sharpe)}</td><td>${fmtPct(row.maxDrawdown)}</td><td>${fmtPct(row.winRate)}</td><td>${row.fillCount}</td></tr>`).join("")}</tbody></table></div>`;
  }
  function showStatus(message) { $("#status").textContent = message; }
  function recompute() {
    try {
      showStatus("");
      const params = readParams();
      const dates = selectedDates();
      const result = DoubleMA.runBacktest(window.DOUBLE_MA_DATA, controls.symbol.value, params, dates);
      renderMetrics(result); renderPriceChart(result); renderEquityChart(result); renderDrawdownChart(result); renderTrades(result);
      renderUniverse(DoubleMA.summarizeUniverse(window.DOUBLE_MA_DATA, params, dates));
      $("#current-context").textContent = `${result.symbol} · ${dates.startDate} 至 ${dates.endDate} · MA${params.shortWindow}/${params.longWindow}`;
    } catch (error) {
      showStatus(error.message); $("#metrics").innerHTML = "";
    }
  }
  function reset() {
    controls.symbol.value = defaults.symbol; controls.shortWindow.value = defaults.shortWindow; controls.longWindow.value = defaults.longWindow;
    controls.initialCapital.value = defaults.initialCapital; controls.feeRate.value = defaults.feePercent; controls.riskFreeRate.value = defaults.riskFreePercent;
    const dates = window.DOUBLE_MA_META; controls.startDate.value = dates.minDate; controls.endDate.value = dates.maxDate; recompute();
  }
  function init() {
    ["symbol", "start-date", "end-date", "short-window", "long-window", "initial-capital", "fee-rate", "risk-free-rate"].forEach(id => { controls[id.replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = $(`#${id}`); });
    const symbols = [...new Set(window.DOUBLE_MA_DATA.map(row => row.symbol))].sort();
    controls.symbol.innerHTML = symbols.map(symbol => `<option value="${symbol}">${symbol}</option>`).join("");
    controls.startDate.min = controls.endDate.min = window.DOUBLE_MA_META.minDate;
    controls.startDate.max = controls.endDate.max = window.DOUBLE_MA_META.maxDate;
    Object.values(controls).forEach(control => control.addEventListener("change", recompute));
    $("#reset").addEventListener("click", reset);
    reset();
  }
  window.DoubleMAApp = { init, recompute, reset };
  document.addEventListener("DOMContentLoaded", init);
})();
