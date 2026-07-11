from __future__ import annotations

from dataclasses import dataclass
import json
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Protocol

import pandas as pd

from market_data_pipeline.adapters.base import ProviderCapabilities, RawBatch
from market_data_pipeline.errors import SourceError
from market_data_pipeline.models import Adjustment, AssetType, MarketDataRequest


CANONICAL_COLUMNS = [
    "symbol",
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "pre_close",
    "change",
    "pct_change",
    "volume",
    "turnover",
]
PRICE_COLUMNS = ["open", "high", "low", "close", "pre_close", "change"]


def parse_sse_json_response(raw: str) -> dict:
    data_lines = [
        line.strip()[len("data:") :].strip()
        for line in raw.splitlines()
        if line.strip().startswith("data:")
    ]
    if not data_lines:
        raise SourceError("MCP response did not contain a data event")
    try:
        response = json.loads("\n".join(data_lines))
    except json.JSONDecodeError as exc:
        raise SourceError("MCP data event was not valid JSON") from exc
    if "error" in response:
        raise SourceError(f"MCP returned JSON-RPC error: {response['error']}")
    return response


def _urllib_transport(url: str, payload: bytes, timeout: int) -> str:
    request = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")


class McpJsonRpcClient:
    def __init__(
        self,
        url: str,
        *,
        timeout_seconds: int = 60,
        max_attempts: int = 3,
        transport: Callable[[str, bytes, int], str] = _urllib_transport,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self._url = url
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self._transport = transport
        self._sleeper = sleeper
        self._next_id = 1

    def __repr__(self) -> str:
        return (
            f"McpJsonRpcClient(url='<redacted>', timeout_seconds={self.timeout_seconds}, "
            f"max_attempts={self.max_attempts})"
        )

    def request(self, method: str, params: dict) -> dict:
        request_id = self._next_id
        self._next_id += 1
        payload = json.dumps(
            {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params},
            ensure_ascii=False,
        ).encode("utf-8")
        for attempt in range(1, self.max_attempts + 1):
            try:
                raw = self._transport(self._url, payload, self.timeout_seconds)
                return parse_sse_json_response(raw)
            except urllib.error.HTTPError as exc:
                if exc.code != 429 and exc.code < 500:
                    raise SourceError(f"MCP request failed with HTTP status {exc.code}") from exc
                transient: Exception = exc
            except (TimeoutError, urllib.error.URLError) as exc:
                transient = exc
            if attempt == self.max_attempts:
                raise SourceError(
                    f"MCP request failed after {self.max_attempts} attempts: {type(transient).__name__}"
                ) from transient
            self._sleeper(float(2 ** (attempt - 1)))
        raise AssertionError("unreachable")

    def initialize(self) -> dict:
        response = self.request(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "market-data-pipeline", "version": "1.0"},
            },
        )
        return response["result"]["serverInfo"]

    def call_tool(self, name: str, arguments: dict) -> list[dict]:
        response = self.request("tools/call", {"name": name, "arguments": arguments})
        result = response["result"]
        if result.get("isError"):
            raise SourceError(f"MCP tool {name!r} returned an error")
        try:
            return json.loads(result["content"][0]["text"])
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise SourceError(f"MCP tool {name!r} returned an unsupported payload") from exc


class McpClient(Protocol):
    def initialize(self) -> dict: ...

    def call_tool(self, name: str, arguments: dict) -> list[dict]: ...


@dataclass
class TushareMcpAdapter:
    client: McpClient | None = None

    provider_id = "tushare_mcp"

    @classmethod
    def for_normalization_only(cls) -> "TushareMcpAdapter":
        return cls(client=None)

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities.tushare_v1()

    def fetch(self, request: MarketDataRequest) -> RawBatch:
        self.capabilities().ensure_supported(request)
        if self.client is None:
            raise SourceError("Tushare MCP client is not configured")
        server = self.client.initialize()
        tool_by_asset = {
            AssetType.STOCK: "daily",
            AssetType.INDEX: "index_daily",
            AssetType.FUND: "fund_daily",
        }
        tool = tool_by_asset[request.asset_type]
        common_arguments = {
            "start_date": request.start_date.strftime("%Y%m%d"),
            "end_date": request.end_date.strftime("%Y%m%d"),
        }
        records: list[dict] = []
        adjustment_records: list[dict] | None = (
            [] if request.adjustment is not Adjustment.NONE else None
        )
        tools = [tool]
        if adjustment_records is not None:
            tools.append("adj_factor")
        for symbol in request.symbols:
            arguments = {"ts_code": symbol, **common_arguments}
            records.extend(self.client.call_tool(tool, arguments))
            if adjustment_records is not None:
                adjustment_records.extend(self.client.call_tool("adj_factor", arguments))
        return RawBatch(
            records=records,
            adjustment_records=adjustment_records,
            source_metadata={
                "provider": self.provider_id,
                "server_name": server.get("name", "unknown"),
                "server_version": server.get("version", "unknown"),
                "tools": tools,
            },
        )

    def normalize(self, raw: RawBatch, request: MarketDataRequest) -> pd.DataFrame:
        frame = pd.DataFrame(raw.records)
        required = {"ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"}
        missing = sorted(required - set(frame.columns))
        if missing:
            raise SourceError(f"Tushare response is missing required fields: {missing}")

        frame = frame.rename(
            columns={
                "ts_code": "symbol",
                "pct_chg": "pct_change",
                "vol": "volume",
                "amount": "turnover",
            }
        )
        for optional in ["pre_close", "change", "pct_change"]:
            if optional not in frame:
                frame[optional] = pd.NA

        frame["trade_date"] = pd.to_datetime(frame["trade_date"], format="%Y%m%d", errors="raise")
        for column in ["open", "high", "low", "close", "pre_close", "change", "pct_change", "volume", "turnover"]:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")

        frame["volume"] = frame["volume"] * 100.0
        frame["turnover"] = frame["turnover"] * 1000.0

        adjustment_metadata: dict[str, Any] = {
            "method": request.adjustment.value,
            "formula": "none",
            "anchor_factor": None,
        }
        if request.adjustment is not Adjustment.NONE:
            frame, adjustment_metadata = self._apply_adjustment(frame, raw, request.adjustment)

        frame = frame[CANONICAL_COLUMNS].sort_values(["symbol", "trade_date"]).reset_index(drop=True)
        frame.attrs["unit_conversions"] = {
            "vol": "hands_to_shares_x100",
            "amount": "thousand_cny_to_cny_x1000",
        }
        frame.attrs["adjustment"] = adjustment_metadata
        frame.attrs["source_metadata"] = raw.source_metadata
        return frame

    @staticmethod
    def _apply_adjustment(
        frame: pd.DataFrame, raw: RawBatch, adjustment: Adjustment
    ) -> tuple[pd.DataFrame, dict[str, Any]]:
        if not raw.adjustment_records:
            raise SourceError(f"Adjustment factors are required for adjustment={adjustment.value}")
        factors = pd.DataFrame(raw.adjustment_records).rename(columns={"ts_code": "symbol"})
        factors["trade_date"] = pd.to_datetime(factors["trade_date"], format="%Y%m%d", errors="raise")
        factors["adj_factor"] = pd.to_numeric(factors["adj_factor"], errors="raise")
        merged = frame.merge(
            factors[["symbol", "trade_date", "adj_factor"]],
            on=["symbol", "trade_date"],
            how="left",
            validate="one_to_one",
        )
        if merged["adj_factor"].isna().any():
            missing_dates = merged.loc[merged["adj_factor"].isna(), "trade_date"].dt.strftime("%Y-%m-%d").tolist()
            raise SourceError(f"Missing adjustment factors for dates: {missing_dates}")

        anchor: float | dict[str, float] | None = None
        if adjustment is Adjustment.QFQ:
            anchors = (
                merged.sort_values("trade_date")
                .groupby("symbol", sort=True)["adj_factor"]
                .last()
                .astype(float)
            )
            multiplier = merged["adj_factor"] / merged["symbol"].map(anchors)
            anchor = (
                float(anchors.iloc[0])
                if len(anchors) == 1
                else {symbol: float(value) for symbol, value in anchors.items()}
            )
            formula = "price * adj_factor / end_date_adj_factor"
        else:
            multiplier = merged["adj_factor"]
            formula = "price * adj_factor"

        for column in PRICE_COLUMNS:
            merged[column] = merged[column] * multiplier
        return merged.drop(columns=["adj_factor"]), {
            "method": adjustment.value,
            "formula": formula,
            "anchor_factor": anchor,
        }
