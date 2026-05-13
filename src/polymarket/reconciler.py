from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from src.db import repository as repo
from src.db.session import session_scope
from src.polymarket.clob_client import ClobClient
from src.utils.logger import get_logger

log = get_logger(__name__)


async def reconcile_balance(clob: ClobClient) -> Decimal | None:
    """Pull live USDC balance from Polymarket and snapshot it."""
    try:
        balance = await clob.get_balance_usdc()
    except Exception as e:
        log.error("reconcile.balance_failed", error=str(e))
        async with session_scope() as session:
            await repo.log_event(session, "ERROR", "reconcile.balance_failed", {"error": str(e)})
        return None

    async with session_scope() as session:
        await repo.insert_balance_snapshot(session, balance, source="polymarket_api")
        if balance > Decimal("1"):
            await repo.update_balance(session, balance)
        else:
            log.warning("reconcile.balance_zero_skipped", balance=str(balance))
    log.info("reconcile.balance_updated", balance=str(balance), ts=datetime.now(timezone.utc).isoformat())
    return balance
