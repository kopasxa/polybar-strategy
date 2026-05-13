from __future__ import annotations

from typing import Literal

from src.polymarket.gamma_client import GammaClient, PolymarketMarket
from src.utils.logger import get_logger

log = get_logger(__name__)


def bucket_close_unix(now_ms: int, window: Literal["5m", "15m", "1h"]) -> int:
    """Closing unix timestamp (sec) of the bucket containing now_ms.

    For window "15m" with now=14:23:10 returns ts of 14:30:00.
    """
    sec = now_ms // 1000
    width = {"5m": 300, "15m": 900, "1h": 3600}[window]
    bucket_start = sec - (sec % width)
    return bucket_start + width


async def resolve_15m_market(client: GammaClient, now_ms: int) -> PolymarketMarket | None:
    """Find the active Polymarket 15m BTC Up/Down market for the bucket containing now_ms.

    Polymarket slug convention: btc-updown-15m-{unix_close_ts}
    """
    close_ts = bucket_close_unix(now_ms, "15m")
    market = await client.find_active_15m_market(close_ts)
    if market is None:
        log.warning("market_resolver.not_found", close_ts=close_ts, window="15m")
    return market


async def resolve_1h_market(client: GammaClient, now_ms: int) -> PolymarketMarket | None:
    """Find the active Polymarket 1h BTC Up/Down market for the bucket containing now_ms.

    Polymarket slug convention: btc-updown-1h-{unix_close_ts}
    """
    close_ts = bucket_close_unix(now_ms, "1h")
    market = await client.find_active_1h_market(close_ts)
    if market is None:
        log.warning("market_resolver.not_found", close_ts=close_ts, window="1h")
    return market
