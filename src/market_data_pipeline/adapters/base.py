from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

import pandas as pd

from market_data_pipeline.errors import CapabilityError
from market_data_pipeline.models import Adjustment, AssetType, Dataset, Frequency, MarketDataRequest


@dataclass(frozen=True)
class ProviderCapabilities:
    provider_id: str
    combinations: dict[tuple[AssetType, Dataset, Frequency], frozenset[Adjustment]]

    @classmethod
    def tushare_v1(cls) -> "ProviderCapabilities":
        return cls(
            provider_id="tushare_mcp",
            combinations={
                (AssetType.STOCK, Dataset.OHLCV, Frequency.DAILY): frozenset(
                    {Adjustment.NONE, Adjustment.QFQ, Adjustment.HFQ}
                ),
                (AssetType.INDEX, Dataset.OHLCV, Frequency.DAILY): frozenset({Adjustment.NONE}),
                (AssetType.FUND, Dataset.OHLCV, Frequency.DAILY): frozenset({Adjustment.NONE}),
            },
        )

    @classmethod
    def replay_v1(cls) -> "ProviderCapabilities":
        all_adjustments = frozenset(Adjustment)
        return cls(
            provider_id="file_replay",
            combinations={
                (asset, Dataset.OHLCV, Frequency.DAILY): all_adjustments
                for asset in AssetType
            },
        )

    @classmethod
    def yahoo_v1(cls) -> "ProviderCapabilities":
        return cls(
            provider_id="yahoo_finance",
            combinations={
                (AssetType.STOCK, Dataset.OHLCV, Frequency.DAILY): frozenset(
                    {Adjustment.NONE, Adjustment.QFQ}
                )
            },
        )

    def ensure_supported(self, request: MarketDataRequest) -> None:
        key = (request.asset_type, request.dataset, request.frequency)
        adjustments = self.combinations.get(key)
        if adjustments is None or request.adjustment not in adjustments:
            raise CapabilityError(
                "Provider "
                f"{self.provider_id!r} does not support asset_type={request.asset_type.value}, "
                f"dataset={request.dataset.value}, frequency={request.frequency.value}, "
                f"adjustment={request.adjustment.value}",
                details={"provider": self.provider_id, "request": request.model_dump(mode="json")},
            )


@dataclass
class RawBatch:
    records: list[dict[str, Any]]
    source_metadata: dict[str, Any] = field(default_factory=dict)
    adjustment_records: list[dict[str, Any]] | None = None


class ProviderAdapter(Protocol):
    provider_id: str

    def capabilities(self) -> ProviderCapabilities: ...

    def fetch(self, request: MarketDataRequest) -> RawBatch: ...

    def normalize(self, raw: RawBatch, request: MarketDataRequest) -> pd.DataFrame: ...
