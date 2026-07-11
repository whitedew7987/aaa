"""No-lookahead double-moving-average strategy and backtest engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd


REQUIRED_COLUMNS = ("symbol", "trade_date", "open", "close")
TRADE_COLUMNS = (
    "signal_date",
    "trade_date",
    "side",
    "price",
    "shares",
    "fee",
    "cash_after",
    "net_pnl",
    "return_rate",
    "holding_days",
)


@dataclass(frozen=True)
class StrategyParams:
    short_window: int = 5
    long_window: int = 15
    initial_capital: float = 100_000.0
    fee_rate: float = 0.001
    annual_risk_free_rate: float = 0.0
    annual_trading_days: int = 252

    def __post_init__(self) -> None:
        if not isinstance(self.short_window, int) or self.short_window < 1:
            raise ValueError("short_window must be an integer >= 1")
        if not isinstance(self.long_window, int) or self.long_window <= self.short_window:
            raise ValueError("long_window must be greater than short_window")
        if not np.isfinite(self.initial_capital) or self.initial_capital <= 0:
            raise ValueError("initial_capital must be a positive finite number")
        if not np.isfinite(self.fee_rate) or not 0 <= self.fee_rate < 1:
            raise ValueError("fee_rate must be finite and in [0, 1)")
        if not np.isfinite(self.annual_risk_free_rate) or self.annual_risk_free_rate <= -1:
            raise ValueError("annual_risk_free_rate must be finite and greater than -1")
        if not isinstance(self.annual_trading_days, int) or self.annual_trading_days < 1:
            raise ValueError("annual_trading_days must be a positive integer")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BacktestResult:
    symbol: str
    params: StrategyParams
    series: pd.DataFrame
    equity: pd.DataFrame
    trades: pd.DataFrame
    metrics: dict[str, float | int | None]
    benchmark: pd.DataFrame
    benchmark_metrics: dict[str, float | int | None]
    open_position: bool


def validate_market_data(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a normalized copy or fail fast with an actionable message."""
    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError(f"missing required columns: {missing}")
    data = frame.copy()
    data["symbol"] = data["symbol"].astype(str)
    data["trade_date"] = pd.to_datetime(data["trade_date"], errors="coerce")
    for column in ("open", "close"):
        data[column] = pd.to_numeric(data[column], errors="coerce")
    if data[list(REQUIRED_COLUMNS)].isna().any().any():
        raise ValueError("required market data contains null or invalid values")
    if data.duplicated(["symbol", "trade_date"]).any():
        raise ValueError("duplicate symbol/trade_date rows found")
    prices = data[["open", "close"]].to_numpy(dtype=float)
    if not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError("open and close prices must be positive finite numbers")
    return data.sort_values(["symbol", "trade_date"]).reset_index(drop=True)


def prepare_symbol(
    frame: pd.DataFrame,
    symbol: str,
    params: StrategyParams,
) -> pd.DataFrame:
    """Calculate moving averages, regimes, and close-confirmed signals."""
    data = validate_market_data(frame)
    data = data.loc[data["symbol"] == symbol].sort_values("trade_date").reset_index(drop=True)
    if data.empty:
        raise ValueError(f"unknown symbol: {symbol}")
    data["short_ma"] = data["close"].rolling(params.short_window).mean()
    data["long_ma"] = data["close"].rolling(params.long_window).mean()
    valid = data["short_ma"].notna() & data["long_ma"].notna()
    bullish = valid & (data["short_ma"] > data["long_ma"])
    previous_bullish = bullish.shift(1, fill_value=False)
    data["regime"] = bullish.astype(int)
    data["signal"] = 0
    data.loc[bullish & ~previous_bullish, "signal"] = 1
    data.loc[valid & ~bullish & previous_bullish, "signal"] = -1
    return data


def _metrics(
    equity: pd.Series,
    params: StrategyParams,
    closed_pnls: list[float],
    fills: int,
) -> dict[str, float | int | None]:
    equity = equity.astype(float)
    daily_returns = equity.pct_change().dropna()
    cumulative_return = float(equity.iloc[-1] / params.initial_capital - 1)
    elapsed_periods = max(len(equity) - 1, 1)
    years = elapsed_periods / params.annual_trading_days
    annual_return = float((equity.iloc[-1] / params.initial_capital) ** (1 / years) - 1)
    if len(daily_returns) > 1:
        daily_std = float(daily_returns.std(ddof=1))
    else:
        daily_std = 0.0
    annual_volatility = daily_std * params.annual_trading_days**0.5
    daily_risk_free = (1 + params.annual_risk_free_rate) ** (
        1 / params.annual_trading_days
    ) - 1
    sharpe = None
    if daily_std > 0:
        sharpe = float(
            (daily_returns.mean() - daily_risk_free)
            / daily_std
            * params.annual_trading_days**0.5
        )
    drawdown = equity / equity.cummax() - 1
    return {
        "cumulative_return": cumulative_return,
        "annual_return": annual_return,
        "annual_volatility": float(annual_volatility),
        "sharpe": sharpe,
        "max_drawdown": float(drawdown.min()),
        "win_rate": (
            float(sum(pnl > 0 for pnl in closed_pnls) / len(closed_pnls))
            if closed_pnls
            else None
        ),
        "fill_count": int(fills),
        "round_trip_count": int(len(closed_pnls)),
        "final_equity": float(equity.iloc[-1]),
    }


def _benchmark(series: pd.DataFrame, params: StrategyParams) -> tuple[pd.DataFrame, dict]:
    first_open = float(series.iloc[0]["open"])
    shares = int(np.floor(params.initial_capital / (first_open * (1 + params.fee_rate))))
    fee = shares * first_open * params.fee_rate
    cash = params.initial_capital - shares * first_open - fee
    benchmark = pd.DataFrame(
        {
            "trade_date": series["trade_date"].to_numpy(),
            "cash": cash,
            "shares": shares,
            "equity": cash + shares * series["close"].to_numpy(dtype=float),
        }
    )
    metrics = _metrics(benchmark["equity"], params, [], 1 if shares else 0)
    return benchmark, metrics


def run_backtest(
    frame: pd.DataFrame,
    symbol: str,
    params: StrategyParams | None = None,
    *,
    start_date: str | pd.Timestamp | None = None,
    end_date: str | pd.Timestamp | None = None,
) -> BacktestResult:
    """Run a long-only strategy where a close signal fills at the next open."""
    params = params or StrategyParams()
    prepared = prepare_symbol(frame, symbol, params)
    start = pd.Timestamp(start_date) if start_date is not None else prepared["trade_date"].min()
    end = pd.Timestamp(end_date) if end_date is not None else prepared["trade_date"].max()
    if start > end:
        raise ValueError("start_date must not be after end_date")
    series = prepared.loc[prepared["trade_date"].between(start, end)].copy().reset_index(drop=True)
    if len(series) < 2:
        raise ValueError("date range must contain at least two trading days")
    if series.iloc[0]["regime"] == 1:
        series.loc[0, "signal"] = 1

    cash = float(params.initial_capital)
    shares = 0
    entry: dict[str, Any] | None = None
    trades: list[dict[str, Any]] = []
    closed_pnls: list[float] = []
    equity_rows = [
        {
            "trade_date": series.iloc[0]["trade_date"],
            "cash": cash,
            "shares": shares,
            "equity": cash,
            "drawdown": 0.0,
        }
    ]

    for index in range(len(series) - 1):
        signal_row = series.iloc[index]
        fill_row = series.iloc[index + 1]
        signal = int(signal_row["signal"])
        fill_price = float(fill_row["open"])
        if signal == 1 and shares == 0:
            quantity = int(np.floor(cash / (fill_price * (1 + params.fee_rate))))
            if quantity > 0:
                fee = quantity * fill_price * params.fee_rate
                cash -= quantity * fill_price + fee
                shares = quantity
                entry = {
                    "signal_date": signal_row["trade_date"],
                    "trade_date": fill_row["trade_date"],
                    "price": fill_price,
                    "shares": shares,
                    "fee": fee,
                }
                trades.append(
                    {
                        **entry,
                        "side": "BUY",
                        "cash_after": cash,
                        "net_pnl": np.nan,
                        "return_rate": np.nan,
                        "holding_days": np.nan,
                    }
                )
        elif signal == -1 and shares > 0 and entry is not None:
            quantity = shares
            fee = quantity * fill_price * params.fee_rate
            proceeds = quantity * fill_price - fee
            cash += proceeds
            acquisition_cost = quantity * float(entry["price"]) + float(entry["fee"])
            net_pnl = proceeds - acquisition_cost
            return_rate = net_pnl / acquisition_cost
            holding_days = int(
                (pd.Timestamp(fill_row["trade_date"]) - pd.Timestamp(entry["trade_date"])).days
            )
            trades.append(
                {
                    "signal_date": signal_row["trade_date"],
                    "trade_date": fill_row["trade_date"],
                    "side": "SELL",
                    "price": fill_price,
                    "shares": quantity,
                    "fee": fee,
                    "cash_after": cash,
                    "net_pnl": net_pnl,
                    "return_rate": return_rate,
                    "holding_days": holding_days,
                }
            )
            closed_pnls.append(float(net_pnl))
            shares = 0
            entry = None
        marked_equity = cash + shares * float(fill_row["close"])
        equity_rows.append(
            {
                "trade_date": fill_row["trade_date"],
                "cash": cash,
                "shares": shares,
                "equity": marked_equity,
            }
        )

    equity = pd.DataFrame(equity_rows)
    equity["drawdown"] = equity["equity"] / equity["equity"].cummax() - 1
    trade_frame = pd.DataFrame(trades, columns=TRADE_COLUMNS)
    metrics = _metrics(equity["equity"], params, closed_pnls, len(trade_frame))
    benchmark, benchmark_metrics = _benchmark(series, params)
    metrics["excess_return"] = (
        float(metrics["cumulative_return"]) - float(benchmark_metrics["cumulative_return"])
    )
    return BacktestResult(
        symbol=symbol,
        params=params,
        series=series,
        equity=equity,
        trades=trade_frame,
        metrics=metrics,
        benchmark=benchmark,
        benchmark_metrics=benchmark_metrics,
        open_position=shares > 0,
    )


def summarize_universe(
    frame: pd.DataFrame,
    params: StrategyParams | None = None,
    *,
    start_date: str | pd.Timestamp | None = None,
    end_date: str | pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Run the same strategy independently for each symbol and rank results."""
    params = params or StrategyParams()
    data = validate_market_data(frame)
    rows: list[dict[str, Any]] = []
    for symbol in sorted(data["symbol"].unique()):
        result = run_backtest(
            data,
            symbol,
            params,
            start_date=start_date,
            end_date=end_date,
        )
        rows.append(
            {
                "symbol": symbol,
                **result.metrics,
                "benchmark_return": result.benchmark_metrics["cumulative_return"],
                "open_position": result.open_position,
            }
        )
    return pd.DataFrame(rows).sort_values(
        ["cumulative_return", "symbol"], ascending=[False, True]
    ).reset_index(drop=True)
