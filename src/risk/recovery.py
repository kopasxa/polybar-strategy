from __future__ import annotations

from datetime import datetime, timezone

from src.config import get_settings
from src.db import repository as repo
from src.db.session import session_scope
from src.polymarket.clob_client import ClobClient
from src.utils.logger import get_logger

log = get_logger(__name__)


async def recover_on_startup(clob: ClobClient) -> None:
    """On boot: cross-check pending bets in DB against Polymarket open orders.

    - If DB pending order is not on Polymarket → mark as cancelled (likely expired or filled out-of-band).
    - If DB pending order is on Polymarket → leave it; main loop will handle filling/cancellation.
    """
    s = get_settings()
    async with session_scope() as session:
        await repo.get_or_create_state(session, s.starting_balance)
        pending = await repo.get_pending_bets(session)
        if not pending:
            await repo.log_event(session, "INFO", "recovery.clean_state", {"pending_bets": 0})
            return

    try:
        open_orders = await clob.get_open_orders()
    except Exception as e:
        log.error("recovery.clob_failed", error=str(e))
        async with session_scope() as session:
            await repo.log_event(session, "ERROR", "recovery.clob_failed", {"error": str(e)})
        return

    open_ids = {o.order_id for o in open_orders}
    log.info("recovery.start", pending_db=len(pending), open_polymarket=len(open_orders))

    async with session_scope() as session:
        for bet in pending:
            if bet.order_id and bet.order_id in open_ids:
                continue
            await repo.update_bet(
                session,
                bet.id,
                order_status="cancelled_recovery",
                updated_at=datetime.now(timezone.utc),
            )
            await repo.log_event(
                session,
                "WARNING",
                "recovery.orphan_pending",
                {"bet_id": bet.id, "order_id": bet.order_id},
            )
