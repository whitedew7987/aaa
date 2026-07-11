from __future__ import annotations

import math

import pandas as pd
import pytest

from double_ma_backtest.engine import (
    StrategyParams,
    prepare_symbol,
    run_backtest,
    summarize_universe,
    validate_market_data,
)


def sample_frame(
    closes: list[float],
    opens: list[float] | None = None,
    *,
    symbol: str = "TEST",
) -> pd.DataFrame:
    opens = opens or closes
    return pd.DataFrame(
        {
            "symbol": symbol,
            "trade_date": pd.date_range("2026-01-01", periods=len(closes), freq="D"),
            "open": opens,
            "close": closes,
        }
    )


def test_strategy_params_reject_invalid_values() -> None:
    with pytest.raises(ValueError, match="long_window"):
        StrategyParams(short_window=5, long_window=5)
    with pytest.raises(ValueError, match="initial_capital"):
        StrategyParams(initial_capital=0)
    with pytest.raises(ValueError, match="fee_rate"):
        StrategyParams(fee_rate=-0.01)


def test_validate_market_data_rejects_duplicate_symbol_date() -> None:
    frame = pd.concat([sample_frame([10]), sample_frame([10])], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate"):
        validate_market_data(frame)


def test_validate_market_data_rejects_non_positive_prices() -> None:
    frame = sample_frame([10, 0])
    with pytest.raises(ValueError, match="positive"):
        validate_market_data(frame)


def test_prepare_symbol_marks_cross_and_waits_for_long_window() -> None:
    prepared = prepare_symbol(
        sample_frame([5, 4, 3, 4, 6, 7, 5, 3]),
        "TEST",
        StrategyParams(short_window=2, long_window=3),
    )
    assert prepared.loc[:1, "signal"].eq(0).all()
    assert prepared.loc[4, "signal"] == 1
    assert prepared.loc[6, "signal"] == -1


def test_signal_executes_at_next_open_with_integer_shares_and_fee() -> None:
    result = run_backtest(
        sample_frame([5, 4, 3, 4, 6, 7], [5, 4, 3, 4, 10, 12]),
        "TEST",
        StrategyParams(
            short_window=2,
            long_window=3,
            initial_capital=100,
            fee_rate=0.01,
        ),
    )
    buy = result.trades.iloc[0]
    assert buy["signal_date"] == pd.Timestamp("2026-01-05")
    assert buy["trade_date"] == pd.Timestamp("2026-01-06")
    assert buy["price"] == 12
    assert buy["shares"] == 8
    assert buy["fee"] == pytest.approx(0.96)
    assert result.equity.iloc[-1]["cash"] == pytest.approx(3.04)
    assert result.equity.iloc[-1]["equity"] == pytest.approx(59.04)


def test_open_position_is_marked_not_force_sold() -> None:
    result = run_backtest(
        sample_frame([5, 4, 3, 4, 6, 7]),
        "TEST",
        StrategyParams(short_window=2, long_window=3),
    )
    assert list(result.trades["side"]) == ["BUY"]
    assert result.metrics["win_rate"] is None
    assert result.metrics["round_trip_count"] == 0
    assert result.open_position is True


def test_sell_uses_next_open_and_deducts_both_fees() -> None:
    result = run_backtest(
        sample_frame(
            [5, 4, 3, 4, 6, 7, 5, 3, 2],
            [5, 4, 3, 4, 10, 12, 5, 8, 9],
        ),
        "TEST",
        StrategyParams(short_window=2, long_window=3, initial_capital=100, fee_rate=0.01),
    )
    sell = result.trades.iloc[1]
    assert sell["signal_date"] == pd.Timestamp("2026-01-07")
    assert sell["trade_date"] == pd.Timestamp("2026-01-08")
    assert sell["fee"] == pytest.approx(0.64)
    assert sell["net_pnl"] == pytest.approx(-33.60)
    assert result.metrics["win_rate"] == 0.0
    assert result.metrics["fill_count"] == 2


def test_date_window_uses_warmup_and_restarts_capital() -> None:
    result = run_backtest(
        sample_frame([5, 4, 3, 4, 6, 7, 8]),
        "TEST",
        StrategyParams(short_window=2, long_window=3, initial_capital=100),
        start_date="2026-01-05",
        end_date="2026-01-07",
    )
    assert result.series.iloc[0]["trade_date"] == pd.Timestamp("2026-01-05")
    assert result.series.iloc[0]["signal"] == 1
    assert result.equity.iloc[0]["equity"] == 100


def test_flat_equity_has_zero_volatility_and_undefined_sharpe() -> None:
    result = run_backtest(
        sample_frame([10, 10, 10, 10, 10]),
        "TEST",
        StrategyParams(short_window=2, long_window=3),
    )
    assert result.metrics["cumulative_return"] == 0
    assert result.metrics["annual_volatility"] == 0
    assert result.metrics["sharpe"] is None
    assert result.metrics["max_drawdown"] == 0


def test_benchmark_buys_first_open_and_marks_final_close() -> None:
    result = run_backtest(
        sample_frame([10, 11, 12, 13], [10, 11, 12, 13]),
        "TEST",
        StrategyParams(short_window=2, long_window=3, initial_capital=100, fee_rate=0.01),
    )
    assert result.benchmark.iloc[0]["shares"] == 9
    assert result.benchmark.iloc[0]["cash"] == pytest.approx(9.1)
    assert result.benchmark.iloc[-1]["equity"] == pytest.approx(126.1)


def test_summarize_universe_returns_one_ranked_row_per_symbol() -> None:
    frame = pd.concat(
        [
            sample_frame([5, 4, 3, 4, 6, 7], symbol="AAA"),
            sample_frame([7, 6, 5, 6, 8, 10], symbol="BBB"),
        ],
        ignore_index=True,
    )
    summary = summarize_universe(frame, StrategyParams(short_window=2, long_window=3))
    assert set(summary["symbol"]) == {"AAA", "BBB"}
    assert summary["cumulative_return"].is_monotonic_decreasing
    assert summary["excess_return"].map(math.isfinite).all()
