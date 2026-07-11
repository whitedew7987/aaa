"""Public API for the TASK3 double-moving-average backtest."""

from .engine import (
    BacktestResult,
    StrategyParams,
    prepare_symbol,
    run_backtest,
    summarize_universe,
    validate_market_data,
)

__all__ = [
    "BacktestResult",
    "StrategyParams",
    "prepare_symbol",
    "run_backtest",
    "summarize_universe",
    "validate_market_data",
]
