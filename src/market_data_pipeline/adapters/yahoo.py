from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, time as datetime_time, timedelta, timezone
from typing import Callable

import pandas as pd

from market_data_pipeline.adapters.base import ProviderCapabilities, RawBatch
from market_data_pipeline.adapters.tushare import CANONICAL_COLUMNS
from market_data_pipeline.errors import SourceError
from market_data_pipeline.models import Adjustment, MarketDataRequest


def _default_transport(url: str, timeout: int) -> dict:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 market-data-pipeline/1.0"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _to_epoch(value, *, add_day: bool = False) -> int:
    if add_day:
        value = value + timedelta(days=1)
    instant = datetime.combine(value, datetime_time.min, tzinfo=timezone.utc)
    return int(instant.timestamp())


def _to_yahoo_symbol(symbol: str) -> str:
    if symbol.endswith(".SH"):
        return f"{symbol[:-3]}.SS"
    if symbol.endswith(".SZ"):
        return symbol
    raise SourceError(f"Yahoo adapter does not recognize A-share symbol: {symbol!r}")


@dataclass
class YahooFinanceAdapter:
    transport: Callable[[str, int], dict] = _default_transport
    timeout_seconds: int = 60
    max_attempts: int = 3
    sleeper: Callable[[float], None] = time.sleep

    provider_id = "yahoo_finance"
    endpoint = "https://query1.finance.yahoo.com/v8/finance/chart"

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities.yahoo_v1()

    def fetch(self, request: MarketDataRequest) -> RawBatch:
        self.capabilities().ensure_supported(request)
        all_records: list[dict] = []
        yahoo_symbols: list[str] = []
        for symbol in request.symbols:
            yahoo_symbol = _to_yahoo_symbol(symbol)
            yahoo_symbols.append(yahoo_symbol)
            query = urllib.parse.urlencode(
                {
                    "period1": _to_epoch(request.start_date),
                    "period2": _to_epoch(request.end_date, add_day=True),
                    "interval": "1d",
                    "events": "div,splits",
                    "includeAdjustedClose": "true",
                }
            )
            payload = self._request_json(f"{self.endpoint}/{yahoo_symbol}?{query}")
            all_records.extend(self._parse_chart(payload, symbol, yahoo_symbol))
        return RawBatch(
            records=all_records,
            source_metadata={
                "provider": self.provider_id,
                "endpoint": "query1.finance.yahoo.com/v8/finance/chart",
                "symbols": yahoo_symbols,
                "adjustment_source": "Yahoo Finance adjusted close",
            },
        )

    def _request_json(self, url: str) -> dict:
        for attempt in range(1, self.max_attempts + 1):
            try:
                return self.transport(url, self.timeout_seconds)
            except urllib.error.HTTPError as exc:
                if exc.code != 429 and exc.code < 500:
                    raise SourceError(f"Yahoo Finance request failed with HTTP status {exc.code}") from exc
                transient: Exception = exc
            except (TimeoutError, urllib.error.URLError, json.JSONDecodeError) as exc:
                transient = exc
            if attempt == self.max_attempts:
                raise SourceError(
                    f"Yahoo Finance request failed after {self.max_attempts} attempts: {type(transient).__name__}"
                ) from transient
            self.sleeper(float(2 ** (attempt - 1)))
        raise AssertionError("unreachable")

    @staticmethod
    def _parse_chart(payload: dict, symbol: str, yahoo_symbol: str) -> list[dict]:
        chart = payload.get("chart", {})
        if chart.get("error"):
            raise SourceError(f"Yahoo Finance returned an error for {symbol}: {chart['error']}")
        try:
            result = chart["result"][0]
            timestamps = result["timestamp"]
            quote = result["indicators"]["quote"][0]
            adjusted = result["indicators"]["adjclose"][0]["adjclose"]
        except (KeyError, IndexError, TypeError) as exc:
            raise SourceError(f"Yahoo Finance returned an unsupported chart payload for {symbol}") from exc
        records = []
        for index, timestamp in enumerate(timestamps):
            records.append(
                {
                    "symbol": symbol,
                    "yahoo_symbol": yahoo_symbol,
                    "timestamp": timestamp,
                    "open": quote["open"][index],
                    "high": quote["high"][index],
                    "low": quote["low"][index],
                    "close": quote["close"][index],
                    "volume": quote["volume"][index],
                    "adj_close": adjusted[index],
                }
            )
        return records

    def normalize(self, raw: RawBatch, request: MarketDataRequest) -> pd.DataFrame:
        frame = pd.DataFrame(raw.records)
        required = {"symbol", "timestamp", "open", "high", "low", "close", "volume", "adj_close"}
        missing = sorted(required - set(frame.columns))
        if missing:
            raise SourceError(f"Yahoo response is missing required fields: {missing}")
        frame["trade_date"] = (
            pd.to_datetime(frame["timestamp"], unit="s", utc=True)
            .dt.tz_convert("Asia/Shanghai")
            .dt.tz_localize(None)
            .dt.normalize()
        )
        for column in ["open", "high", "low", "close", "volume", "adj_close"]:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")

        if request.adjustment is Adjustment.QFQ:
            multiplier = frame["adj_close"] / frame["close"]
            for column in ["open", "high", "low", "close"]:
                frame[column] = frame[column] * multiplier
            formula = "OHLC * (adjclose / raw_close)"
        else:
            formula = "none"

        frame = frame.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
        frame["pre_close"] = frame.groupby("symbol", sort=False)["close"].shift(1)
        frame["change"] = frame["close"] - frame["pre_close"]
        frame["pct_change"] = frame["change"] / frame["pre_close"] * 100.0
        frame["turnover"] = float("nan")
        frame = frame[CANONICAL_COLUMNS]
        frame.attrs["unit_conversions"] = {
            "volume": "already_shares",
            "turnover": "unavailable_from_yahoo_chart",
        }
        frame.attrs["adjustment"] = {
            "method": request.adjustment.value,
            "formula": formula,
            "anchor_factor": None,
        }
        frame.attrs["source_metadata"] = raw.source_metadata
        return frame
