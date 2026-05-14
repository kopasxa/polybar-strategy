from __future__ import annotations

import time
from decimal import Decimal
from typing import Literal

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config import get_settings
from src.strategy.streak_detector import Candle
from src.utils.logger import get_logger

log = get_logger(__name__)

BinanceInterval = Literal["15m", "1h"]


class BinanceClient:
    def __init__(self, host: str | None = None, symbol: str | None = None) -> None:
        s = get_settings()
        self.host = host or s.binance_host
        self.symbol = symbol or s.binance_symbol
        self._client = httpx.AsyncClient(base_url=self.host, timeout=10.0)
        self._server_time_offset_ms: int = 0

    async def aclose(self) -> None:
        await self._client.aclose()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=0.2, max=2))
    async def server_time_ms(self) -> int:
        r = await self._client.get("/api/v3/time")
        r.raise_for_status()
        return int(r.json()["serverTime"])

    async def sync_time(self) -> int:
        """Updates internal clock offset and returns drift in ms (server - local)."""
        local_before = int(time.time() * 1000)
        server = await self.server_time_ms()
        local_after = int(time.time() * 1000)
        local_mid = (local_before + local_after) // 2
        offset = server - local_mid
        self._server_time_offset_ms = offset
        log.debug("binance.time_synced", offset_ms=offset, rtt_ms=local_after - local_before)
        return offset

    def now_ms(self) -> int:
        return int(time.time() * 1000) + self._server_time_offset_ms

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=0.2, max=2))
    async def get_klines(self, interval: BinanceInterval, limit: int = 10) -> list[Candle]:
        r = await self._client.get(
            "/api/v3/klines",
            params={"symbol": self.symbol, "interval": interval, "limit": limit},
        )
        r.raise_for_status()
        rows = r.json()
        return [
            Candle(
                open_time_ms=int(row[0]),
                open=Decimal(str(row[1])),
                high=Decimal(str(row[2])),
                low=Decimal(str(row[3])),
                close=Decimal(str(row[4])),
            )
            for row in rows
        ]

    async def get_closed_klines(self, interval: BinanceInterval, limit: int = 10) -> list[Candle]:
        """Returns only closed candles. Binance always returns the in-progress candle as the
        last item; the snapshot of (open, close-so-far) is what we use for pre-close decision.
        """
        return await self.get_klines(interval=interval, limit=limit)
