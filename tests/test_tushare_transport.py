from __future__ import annotations

import json

import pytest

from market_data_pipeline.adapters.tushare import McpJsonRpcClient, TushareMcpAdapter, parse_sse_json_response
from market_data_pipeline.errors import SourceError
from market_data_pipeline.models import MarketDataRequest


def request(adjustment: str = "none", asset_type: str = "stock") -> MarketDataRequest:
    return MarketDataRequest.model_validate(
        {
            "asset_type": asset_type,
            "dataset": "ohlcv",
            "symbols": ["600519.SH"],
            "frequency": "1d",
            "start_date": "2025-07-04",
            "end_date": "2025-07-10",
            "adjustment": adjustment,
            "fields": ["open", "high", "low", "close", "volume", "turnover"],
        }
    )


def test_parse_sse_json_response_extracts_data_event() -> None:
    raw = 'event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{"ok":true}}\n\n'
    assert parse_sse_json_response(raw)["result"] == {"ok": True}


def test_parse_sse_json_response_rejects_missing_data() -> None:
    with pytest.raises(SourceError, match="data event"):
        parse_sse_json_response("event: ping\n")


def test_mcp_client_retries_transient_timeout_only() -> None:
    attempts = 0

    def transport(url: str, payload: bytes, timeout: int) -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise TimeoutError("temporary")
        request_payload = json.loads(payload)
        return f'data: {{"jsonrpc":"2.0","id":{request_payload["id"]},"result":{{"ok":true}}}}\n'

    client = McpJsonRpcClient(
        "https://secret.invalid/mcp?token=hidden",
        timeout_seconds=1,
        max_attempts=3,
        transport=transport,
        sleeper=lambda _: None,
    )
    assert client.request("tools/list", {})["result"] == {"ok": True}
    assert attempts == 3
    assert "secret.invalid" not in repr(client)


class FakeClient:
    def __init__(self) -> None:
        self.tools: list[tuple[str, dict]] = []

    def initialize(self) -> dict:
        return {"name": "tushare", "version": "0.0.1"}

    def call_tool(self, name: str, arguments: dict) -> list[dict]:
        self.tools.append((name, arguments))
        if name == "adj_factor":
            return [{"ts_code": "600519.SH", "trade_date": "20250704", "adj_factor": 2.0}]
        return [
            {
                "ts_code": "600519.SH",
                "trade_date": "20250704",
                "open": 1,
                "high": 2,
                "low": 0.5,
                "close": 1.5,
                "pre_close": 1,
                "change": 0.5,
                "pct_chg": 50,
                "vol": 1,
                "amount": 1,
            }
        ]


def test_tushare_fetch_selects_asset_tool_and_adjustment_factors() -> None:
    client = FakeClient()
    batch = TushareMcpAdapter(client=client).fetch(request(adjustment="qfq"))
    assert [name for name, _ in client.tools] == ["daily", "adj_factor"]
    assert batch.source_metadata == {
        "provider": "tushare_mcp",
        "server_name": "tushare",
        "server_version": "0.0.1",
        "tools": ["daily", "adj_factor"],
    }


def test_multi_symbol_fetch_calls_price_and_factor_tools_per_symbol() -> None:
    client = FakeClient()
    multi_request = request(adjustment="qfq").model_copy(
        update={"symbols": ["600519.SH", "000001.SZ"]}
    )
    TushareMcpAdapter(client=client).fetch(multi_request)
    assert [(name, arguments["ts_code"]) for name, arguments in client.tools] == [
        ("daily", "600519.SH"),
        ("adj_factor", "600519.SH"),
        ("daily", "000001.SZ"),
        ("adj_factor", "000001.SZ"),
    ]
