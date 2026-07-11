from __future__ import annotations

import pandas as pd

from market_data_pipeline.errors import DataQualityError
from market_data_pipeline.models import MarketDataRequest, QualityConfig


CORE_COLUMNS = ["symbol", "trade_date", "open", "high", "low", "close", "volume"]


def validate_market_data(
    frame: pd.DataFrame, request: MarketDataRequest, config: QualityConfig
) -> dict:
    checks: list[dict] = []

    def add_check(name: str, passed: bool, detail: str) -> None:
        checks.append({"name": name, "status": "passed" if passed else "failed", "detail": detail})

    non_empty = not frame.empty
    add_check("non_empty", non_empty or not config.require_non_empty, f"row_count={len(frame)}")

    missing_columns = sorted(set(CORE_COLUMNS) - set(frame.columns))
    if missing_columns:
        raise DataQualityError(
            f"Canonical data is missing core columns: {missing_columns}",
            details={"checks": checks},
        )

    duplicate_count = int(frame.duplicated(["symbol", "trade_date"]).sum())
    add_check("unique_symbol_trade_date", duplicate_count == 0, f"duplicate_count={duplicate_count}")

    core_null_rate = float(frame[CORE_COLUMNS].isna().sum().sum() / max(frame[CORE_COLUMNS].size, 1))
    add_check(
        "core_null_rate",
        core_null_rate <= config.max_core_null_rate,
        f"rate={core_null_rate:.6f}, max={config.max_core_null_rate:.6f}",
    )

    if frame.empty:
        within_bounds = True
        actual_start = actual_end = None
    else:
        dates = pd.to_datetime(frame["trade_date"])
        actual_start_ts = dates.min()
        actual_end_ts = dates.max()
        actual_start = actual_start_ts.date().isoformat()
        actual_end = actual_end_ts.date().isoformat()
        within_bounds = request.start_date <= actual_start_ts.date() and actual_end_ts.date() <= request.end_date
    add_check(
        "requested_date_bounds",
        within_bounds,
        f"actual={actual_start}..{actual_end}, requested={request.start_date}..{request.end_date}",
    )

    actual_symbols = set(frame["symbol"].dropna().astype(str))
    requested_symbols = set(request.symbols)
    symbols_match = actual_symbols == requested_symbols
    add_check(
        "requested_symbols",
        symbols_match,
        f"actual={sorted(actual_symbols)}, requested={sorted(requested_symbols)}",
    )

    report = {
        "status": "passed" if all(check["status"] == "passed" for check in checks) else "failed",
        "row_count": int(len(frame)),
        "actual_start_date": actual_start,
        "actual_end_date": actual_end,
        "checks": checks,
    }
    if report["status"] == "failed":
        failed = [check["name"] for check in checks if check["status"] == "failed"]
        raise DataQualityError(
            f"Market data quality checks failed: {', '.join(failed)}",
            details=report,
        )
    return report
