from __future__ import annotations

from decimal import Decimal
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config import get_settings
from src.utils.logger import get_logger

log = get_logger(__name__)


class TelegramNotifier:
    """Thin wrapper over Bot API sendMessage. Used by the bot to push status updates.

    Interactive command handling lives in src/telegram/commands.py (uses python-telegram-bot).
    """

    def __init__(self) -> None:
        s = get_settings()
        self.token = s.telegram_bot_token
        self.chat_id = s.telegram_chat_id
        self._client = httpx.AsyncClient(
            base_url=f"https://api.telegram.org/bot{self.token}",
            timeout=10.0,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=0.3, max=3))
    async def send(self, text: str, parse_mode: str = "Markdown") -> dict[str, Any] | None:
        if not self.token or not self.chat_id:
            log.warning("telegram.skip_send_no_creds")
            return None
        r = await self._client.post(
            "/sendMessage",
            json={
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": parse_mode,
                "disable_web_page_preview": True,
            },
        )
        if r.status_code != 200:
            log.error("telegram.send_failed", status=r.status_code, body=r.text[:200])
            r.raise_for_status()
        return r.json()

    # ---------- domain helpers ----------

    async def notify_bet_placed(
        self,
        system: str,
        streak_n: int,
        streak_dir: str,
        bet_side: str,
        bet_size: Decimal,
        tokens: Decimal,
        order_id: str,
        market_slug: str,
        price: Decimal,
    ) -> None:
        msg = (
            f"\U0001F3AF *BET PLACED*\n"
            f"System: `{system}` (streak {streak_n}× {streak_dir})\n"
            f"Side: *{bet_side}* @ ${price}\n"
            f"Size: ${bet_size} ({tokens} tokens)\n"
            f"Market: `{market_slug}`\n"
            f"Order: `{order_id}`"
        )
        await self.send(msg)

    async def notify_bet_filled(self, order_id: str, fill_price: Decimal, candle_close_iso: str) -> None:
        await self.send(
            f"✅ *FILLED* `{order_id}` @ ${fill_price}\nWaiting candle close at {candle_close_iso}"
        )

    async def notify_bet_cancelled(self, order_id: str, reason: str) -> None:
        await self.send(f"⚠️ *CANCELLED* `{order_id}` ({reason})")

    async def notify_preliminary(self, system: str, outcome: str, est_pnl: Decimal) -> None:
        emoji = "\U0001F7E2" if "WIN" in outcome.upper() else "\U0001F534"
        await self.send(f"{emoji} *Predicted {outcome}* by Binance close — `{system}` est PnL: {est_pnl:+}")

    async def notify_final(self, system: str, outcome: str, pnl: Decimal, balance: Decimal) -> None:
        emoji = "✅" if "WIN" in outcome.upper() else "❌"
        await self.send(
            f"{emoji} *Final {outcome}* — `{system}`\nPnL: {pnl:+}\nBalance: ${balance}"
        )

    async def notify_alert(self, level: str, message: str) -> None:
        prefix = {"INFO": "ℹ️", "WARNING": "⚠️", "ERROR": "\U0001F6A8"}.get(level.upper(), "ℹ️")
        await self.send(f"{prefix} *{level}*: {message}")

    async def notify_heartbeat(
        self, hours: int, bets: int, wins: int, pnl: Decimal, balance: Decimal
    ) -> None:
        wr = (wins / bets * 100) if bets else 0
        await self.send(
            f"\U0001F493 *Heartbeat ({hours}h)*\n"
            f"Bets: {bets}, WR: {wr:.1f}%, PnL: {pnl:+}\n"
            f"Balance: ${balance}"
        )

    async def notify_killswitch(self, paused: bool, reason: str | None) -> None:
        if paused:
            await self.send(f"\U0001F6D1 *KILLSWITCH ENGAGED*\nReason: {reason}")
        else:
            await self.send("▶️ *Resumed* trading")
