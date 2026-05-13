from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config import get_settings
from src.utils.logger import get_logger

log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class PolymarketMarket:
    slug: str
    condition_id: str
    end_date_iso: str
    token_up: str   # token_id of the YES/UP outcome
    token_down: str  # token_id of the NO/DOWN outcome


class GammaClient:
    def __init__(self, host: str | None = None) -> None:
        s = get_settings()
        self.host = host or s.polymarket_gamma_host
        self._client = httpx.AsyncClient(base_url=self.host, timeout=10.0)

    async def aclose(self) -> None:
        await self._client.aclose()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=0.3, max=3))
    async def _get(self, path: str, params: dict | None = None) -> dict | list:
        r = await self._client.get(path, params=params)
        r.raise_for_status()
        return r.json()

    @staticmethod
    def _slug_for(window: Literal["5m", "15m", "1h"], close_unix_ts: int) -> str:
        # Polymarket slug format: btc-updown-{window}-{unix_close_ts}
        return f"btc-updown-{window}-{close_unix_ts}"

    @staticmethod
    def _bucket_close_15m(now_ms: int) -> int:
        """Return the closing unix timestamp (sec) of the 15m bucket containing now_ms."""
        sec = now_ms // 1000
        bucket_start = sec - (sec % 900)
        return bucket_start + 900

    async def find_market_by_slug(self, slug: str) -> PolymarketMarket | None:
        try:
            data = await self._get(f"/markets/slug/{slug}")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise
        if not isinstance(data, dict):
            return None
        return self._parse_market(data)

    async def find_active_15m_market(self, close_unix_ts: int) -> PolymarketMarket | None:
        slug = self._slug_for("15m", close_unix_ts)
        log.debug("gamma.lookup", slug=slug)
        return await self.find_market_by_slug(slug)

    async def find_active_1h_market(self, close_unix_ts: int) -> PolymarketMarket | None:
        slug = self._slug_for("1h", close_unix_ts)
        log.debug("gamma.lookup", slug=slug)
        return await self.find_market_by_slug(slug)

    @staticmethod
    def _parse_market(data: dict) -> PolymarketMarket | None:
        outcomes = data.get("outcomes") or []
        if isinstance(outcomes, str):
            # Some Gamma responses encode as JSON-string list
            import json
            outcomes = json.loads(outcomes)

        token_ids_raw = data.get("clobTokenIds") or data.get("token_ids") or []
        if isinstance(token_ids_raw, str):
            import json
            token_ids_raw = json.loads(token_ids_raw)

        if len(outcomes) != 2 or len(token_ids_raw) != 2:
            return None

        # Determine UP / DOWN by outcome label
        labels = [str(o).lower() if isinstance(o, str) else str(o.get("name", "")).lower() for o in outcomes]
        up_idx = next((i for i, lbl in enumerate(labels) if "up" in lbl or "yes" in lbl), 0)
        down_idx = 1 - up_idx

        return PolymarketMarket(
            slug=str(data.get("slug", "")),
            condition_id=str(data.get("conditionId") or data.get("condition_id") or ""),
            end_date_iso=str(data.get("endDate") or data.get("end_date_iso") or ""),
            token_up=str(token_ids_raw[up_idx]),
            token_down=str(token_ids_raw[down_idx]),
        )

    async def get_mid_price(self, token_id: str) -> Decimal | None:
        """Best-effort mid price via Gamma (falls back to None if not available)."""
        try:
            # Polymarket exposes a price endpoint via CLOB; gamma may also include lastPrice.
            data = await self._get(f"/markets", params={"clob_token_ids": token_id})
            if isinstance(data, list) and data:
                price = data[0].get("lastTradePrice") or data[0].get("bestBid")
                if price is not None:
                    return Decimal(str(price))
        except Exception as e:
            log.warning("gamma.mid_price_failed", token_id=token_id, error=str(e))
        return None
