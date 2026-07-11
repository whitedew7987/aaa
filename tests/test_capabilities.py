from __future__ import annotations

import pytest

from market_data_pipeline.adapters.base import ProviderCapabilities
from market_data_pipeline.errors import CapabilityError
from market_data_pipeline.models import MarketDataRequest
from market_data_pipeline.workflow import provider_capabilities


def request(asset_type: str = "stock", adjustment: str = "none") -> MarketDataRequest:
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


def test_capability_matrix_accepts_stock_qfq() -> None:
    capabilities = ProviderCapabilities.tushare_v1()
    capabilities.ensure_supported(request(adjustment="qfq"))


def test_capability_matrix_rejects_index_qfq_with_stable_code() -> None:
    capabilities = ProviderCapabilities.tushare_v1()
    with pytest.raises(CapabilityError) as exc_info:
        capabilities.ensure_supported(request(asset_type="index", adjustment="qfq"))
    assert exc_info.value.code == "UNSUPPORTED_CAPABILITY"
    assert "index" in str(exc_info.value)


def test_static_provider_capabilities_do_not_require_credentials() -> None:
    capabilities = provider_capabilities("tushare_mcp")
    capabilities.ensure_supported(request())
    assert capabilities.provider_id == "tushare_mcp"
