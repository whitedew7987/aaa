(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.DoubleMA = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  function finiteNumber(value, name) {
    const number = Number(value);
    if (!Number.isFinite(number)) throw new Error(`${name} 必须是有限数值`);
    return number;
  }

  function validateParams(params) {
    const clean = {
      shortWindow: Number(params.shortWindow),
      longWindow: Number(params.longWindow),
      initialCapital: finiteNumber(params.initialCapital, "初始资金"),
      feeRate: finiteNumber(params.feeRate, "交易费率"),
      annualRiskFreeRate: finiteNumber(params.annualRiskFreeRate ?? 0, "无风险利率"),
      annualTradingDays: Number(params.annualTradingDays ?? 252),
    };
    if (!Number.isInteger(clean.shortWindow) || clean.shortWindow < 1) {
      throw new Error("短均线周期必须是大于等于 1 的整数");
    }
    if (!Number.isInteger(clean.longWindow) || clean.longWindow <= clean.shortWindow) {
      throw new Error("长均线周期必须大于短均线周期");
    }
    if (clean.initialCapital <= 0) throw new Error("初始资金必须大于 0");
    if (clean.feeRate < 0 || clean.feeRate >= 1) throw new Error("交易费率必须在 0% 到 100% 之间");
    if (clean.annualRiskFreeRate <= -1) throw new Error("无风险利率必须大于 -100%");
    if (!Number.isInteger(clean.annualTradingDays) || clean.annualTradingDays < 1) {
      throw new Error("年化交易日数必须是正整数");
    }
    return clean;
  }

  function normalizeDate(value) {
    if (value instanceof Date) return value.toISOString().slice(0, 10);
    return String(value).slice(0, 10);
  }

  function normalizeRows(rows) {
    if (!Array.isArray(rows) || rows.length === 0) throw new Error("行情数据为空");
    const seen = new Set();
    return rows.map((row) => {
      const symbol = String(row.symbol);
      const tradeDate = normalizeDate(row.tradeDate ?? row.trade_date);
      const open = finiteNumber(row.open, "开盘价");
      const close = finiteNumber(row.close, "收盘价");
      if (!symbol || !/^\d{4}-\d{2}-\d{2}$/.test(tradeDate)) throw new Error("股票代码或交易日期无效");
      if (open <= 0 || close <= 0) throw new Error("开盘价和收盘价必须为正数");
      const key = `${symbol}|${tradeDate}`;
      if (seen.has(key)) throw new Error(`发现重复行情记录：${key}`);
      seen.add(key);
      return { ...row, symbol, tradeDate, open, close };
    });
  }

  function rollingMean(values, window) {
    const output = Array(values.length).fill(null);
    let sum = 0;
    for (let index = 0; index < values.length; index += 1) {
      sum += values[index];
      if (index >= window) sum -= values[index - window];
      if (index >= window - 1) output[index] = sum / window;
    }
    return output;
  }

  function prepareSymbol(rows, symbol, params) {
    const cleanParams = validateParams(params);
    const data = normalizeRows(rows)
      .filter((row) => row.symbol === symbol)
      .sort((left, right) => left.tradeDate.localeCompare(right.tradeDate));
    if (data.length === 0) throw new Error(`未找到股票：${symbol}`);
    const closes = data.map((row) => row.close);
    const shortMA = rollingMean(closes, cleanParams.shortWindow);
    const longMA = rollingMean(closes, cleanParams.longWindow);
    let previousBullish = false;
    return data.map((row, index) => {
      const valid = shortMA[index] !== null && longMA[index] !== null;
      const bullish = valid && shortMA[index] > longMA[index];
      let signal = 0;
      if (bullish && !previousBullish) signal = 1;
      else if (valid && !bullish && previousBullish) signal = -1;
      previousBullish = bullish;
      return { ...row, shortMA: shortMA[index], longMA: longMA[index], regime: bullish ? 1 : 0, signal };
    });
  }

  function sampleStd(values) {
    if (values.length <= 1) return 0;
    const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
    const variance = values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (values.length - 1);
    return Math.sqrt(variance);
  }

  function calculateMetrics(equityRows, params, closedPnls, fillCount) {
    const values = equityRows.map((row) => row.equity);
    const returns = values.slice(1).map((value, index) => value / values[index] - 1);
    const cumulativeReturn = values.at(-1) / params.initialCapital - 1;
    const years = Math.max(values.length - 1, 1) / params.annualTradingDays;
    const annualReturn = (values.at(-1) / params.initialCapital) ** (1 / years) - 1;
    const dailyStd = sampleStd(returns);
    const annualVolatility = dailyStd * Math.sqrt(params.annualTradingDays);
    const dailyRiskFree = (1 + params.annualRiskFreeRate) ** (1 / params.annualTradingDays) - 1;
    const meanReturn = returns.length ? returns.reduce((sum, value) => sum + value, 0) / returns.length : 0;
    const sharpe = dailyStd > 0 ? ((meanReturn - dailyRiskFree) / dailyStd) * Math.sqrt(params.annualTradingDays) : null;
    let peak = values[0];
    let maxDrawdown = 0;
    values.forEach((value) => {
      peak = Math.max(peak, value);
      maxDrawdown = Math.min(maxDrawdown, value / peak - 1);
    });
    return {
      cumulativeReturn,
      annualReturn,
      annualVolatility,
      sharpe,
      maxDrawdown,
      winRate: closedPnls.length ? closedPnls.filter((value) => value > 0).length / closedPnls.length : null,
      fillCount,
      roundTripCount: closedPnls.length,
      finalEquity: values.at(-1),
    };
  }

  function runBenchmark(series, params) {
    const firstOpen = series[0].open;
    const shares = Math.floor(params.initialCapital / (firstOpen * (1 + params.feeRate)));
    const fee = shares * firstOpen * params.feeRate;
    const cash = params.initialCapital - shares * firstOpen - fee;
    const equity = series.map((row) => ({
      tradeDate: row.tradeDate,
      cash,
      shares,
      equity: cash + shares * row.close,
    }));
    return { equity, metrics: calculateMetrics(equity, params, [], shares ? 1 : 0) };
  }

  function runBacktest(rows, symbol, rawParams, dateRange = {}) {
    const params = validateParams(rawParams);
    const prepared = prepareSymbol(rows, symbol, params);
    const startDate = dateRange.startDate || prepared[0].tradeDate;
    const endDate = dateRange.endDate || prepared.at(-1).tradeDate;
    if (startDate > endDate) throw new Error("起始日期不能晚于结束日期");
    const series = prepared
      .filter((row) => row.tradeDate >= startDate && row.tradeDate <= endDate)
      .map((row) => ({ ...row }));
    if (series.length < 2) throw new Error("所选时间范围至少需要两个交易日");
    if (series[0].regime === 1) series[0].signal = 1;

    let cash = params.initialCapital;
    let shares = 0;
    let entry = null;
    const trades = [];
    const closedPnls = [];
    const equity = [{ tradeDate: series[0].tradeDate, cash, shares, equity: cash, drawdown: 0 }];

    for (let index = 0; index < series.length - 1; index += 1) {
      const signalRow = series[index];
      const fillRow = series[index + 1];
      if (signalRow.signal === 1 && shares === 0) {
        const quantity = Math.floor(cash / (fillRow.open * (1 + params.feeRate)));
        if (quantity > 0) {
          const fee = quantity * fillRow.open * params.feeRate;
          cash -= quantity * fillRow.open + fee;
          shares = quantity;
          entry = { signalDate: signalRow.tradeDate, tradeDate: fillRow.tradeDate, price: fillRow.open, shares, fee };
          trades.push({ ...entry, side: "BUY", cashAfter: cash, netPnl: null, returnRate: null, holdingDays: null });
        }
      } else if (signalRow.signal === -1 && shares > 0 && entry !== null) {
        const quantity = shares;
        const fee = quantity * fillRow.open * params.feeRate;
        const proceeds = quantity * fillRow.open - fee;
        cash += proceeds;
        const acquisitionCost = quantity * entry.price + entry.fee;
        const netPnl = proceeds - acquisitionCost;
        const holdingDays = Math.round((Date.parse(fillRow.tradeDate) - Date.parse(entry.tradeDate)) / 86400000);
        trades.push({ signalDate: signalRow.tradeDate, tradeDate: fillRow.tradeDate, side: "SELL", price: fillRow.open,
          shares: quantity, fee, cashAfter: cash, netPnl, returnRate: netPnl / acquisitionCost, holdingDays });
        closedPnls.push(netPnl);
        shares = 0;
        entry = null;
      }
      equity.push({ tradeDate: fillRow.tradeDate, cash, shares, equity: cash + shares * fillRow.close });
    }
    let peak = equity[0].equity;
    equity.forEach((row) => {
      peak = Math.max(peak, row.equity);
      row.drawdown = row.equity / peak - 1;
    });
    const metrics = calculateMetrics(equity, params, closedPnls, trades.length);
    const benchmark = runBenchmark(series, params);
    metrics.excessReturn = metrics.cumulativeReturn - benchmark.metrics.cumulativeReturn;
    return { symbol, params, series, equity, trades, metrics, benchmark: benchmark.equity,
      benchmarkMetrics: benchmark.metrics, openPosition: shares > 0 };
  }

  function summarizeUniverse(rows, params, dateRange = {}) {
    const symbols = [...new Set(normalizeRows(rows).map((row) => row.symbol))].sort();
    return symbols.map((symbol) => {
      const result = runBacktest(rows, symbol, params, dateRange);
      return { symbol, ...result.metrics, benchmarkReturn: result.benchmarkMetrics.cumulativeReturn,
        openPosition: result.openPosition };
    }).sort((left, right) => right.cumulativeReturn - left.cumulativeReturn || left.symbol.localeCompare(right.symbol));
  }

  return { calculateMetrics, normalizeRows, prepareSymbol, rollingMean, runBacktest, summarizeUniverse, validateParams };
});
