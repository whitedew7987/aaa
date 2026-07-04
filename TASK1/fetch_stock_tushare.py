"""
TASK1: Use Tushare to fetch one A-share stock's daily data for the past year,
save it as CSV, and draw the daily close-price curve.

Before running:
1. Register at https://www.tushare.pro/
2. Copy your token from the personal center.
3. Install dependencies if needed:
   pip install tushare pandas matplotlib
4. Replace YOUR_TUSHARE_TOKEN_HERE with your own token, or set environment
   variable TUSHARE_TOKEN.
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import tushare as ts


TOKEN = os.getenv("TUSHARE_TOKEN", "YOUR_TUSHARE_TOKEN_HERE")
TS_CODE = "600519.SH"  # Example: Kweichow Moutai. Change to another stock if needed.
OUTPUT_DIR = Path(__file__).resolve().parent


def get_past_year_daily_data(ts_code: str = TS_CODE) -> pd.DataFrame:
    if not TOKEN or TOKEN == "YOUR_TUSHARE_TOKEN_HERE":
        raise ValueError("Please fill in your Tushare token or set TUSHARE_TOKEN.")

    end = date.today()
    start = end - timedelta(days=365)

    ts.set_token(TOKEN)
    pro = ts.pro_api()
    df = pro.daily(
        ts_code=ts_code,
        start_date=start.strftime("%Y%m%d"),
        end_date=end.strftime("%Y%m%d"),
    )

    if df.empty:
        raise RuntimeError(f"No data returned for {ts_code}. Check stock code and token permission.")

    df["trade_date"] = pd.to_datetime(df["trade_date"], format="%Y%m%d")
    df = df.sort_values("trade_date").reset_index(drop=True)
    return df


def save_csv_and_plot(df: pd.DataFrame, ts_code: str = TS_CODE) -> tuple[Path, Path]:
    csv_path = OUTPUT_DIR / f"{ts_code}_daily_last_year.csv"
    fig_path = OUTPUT_DIR / f"{ts_code}_close_price_curve.png"

    df.to_csv(csv_path, index=False, encoding="utf-8-sig")

    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "Arial Unicode MS"]
    plt.rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(figsize=(10, 5), dpi=150)
    ax.plot(df["trade_date"], df["close"], color="#1f77b4", linewidth=1.6)
    ax.set_title(f"图1 {ts_code}过去一年每日收盘价曲线")
    ax.set_xlabel("交易日期")
    ax.set_ylabel("收盘价")
    ax.grid(True, linestyle="--", alpha=0.35)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(fig_path)
    plt.close(fig)

    return csv_path, fig_path


def main() -> None:
    df = get_past_year_daily_data(TS_CODE)
    csv_path, fig_path = save_csv_and_plot(df, TS_CODE)

    print(f"Fetched {len(df)} trading-day records for {TS_CODE}.")
    print(f"CSV saved to: {csv_path}")
    print(f"Figure saved to: {fig_path}")
    print(df.head())


if __name__ == "__main__":
    main()
