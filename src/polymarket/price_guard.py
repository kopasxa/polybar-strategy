from __future__ import annotations

from decimal import Decimal

from src.config import get_settings
from src.utils.logger import get_logger

log = get_logger(__name__)


async def is_price_acceptable(client, token_id: str, max_price: Decimal) -> tuple[bool, Decimal | None]:
    """Check that ≥min_liquidity_usd of sell orders exist at max_price.

    Per spec §8: skip signal if no $50+ liquidity available at the system's limit price.
    Returns (acceptable, liquidity_usd_observed).
    When orderbook is unreachable (returns 0) we allow the trade — the
    limit order itself will simply rest unfilled and be cancelled by the timeout.
    """
    s = get_settings()
    liquidity = await client.get_ask_liquidity_at_price(token_id, max_price)
    if liquidity == Decimal("0"):
        log.debug("price_guard.no_data", token_id=token_id)
        return True, None
    ok = liquidity >= s.min_liquidity_usd
    if not ok:
        log.info(
            "price_guard.rejected",
            token_id=token_id,
            liquidity_usd=str(liquidity),
            min_required=str(s.min_liquidity_usd),
            price=str(max_price),
        )
    return ok, liquidity
