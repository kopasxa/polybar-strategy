from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db import repository as repo


@dataclass(frozen=True, slots=True)
class StopLossDecision:
    triggered: bool
    reason: str | None = None


async def evaluate(session: AsyncSession) -> StopLossDecision:
    """Check stop-loss conditions per spec §8. Hardest conditions first."""
    s = get_settings()
    state = await repo.get_or_create_state(session, s.starting_balance)

    if state.current_balance < s.min_balance:
        return StopLossDecision(True, f"min_balance_breached:{state.current_balance}<{s.min_balance}")

    if state.consecutive_losses >= s.stop_loss_consecutive:
        return StopLossDecision(True, f"consecutive_losses:{state.consecutive_losses}")

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    daily = await repo.aggregate_period(session, since=today_start)
    daily_pnl = Decimal(str(daily["pnl_actual"]))
    if daily_pnl < 0 and abs(daily_pnl) >= Decimal(state.current_balance) * s.stop_loss_daily_pct:
        return StopLossDecision(True, f"daily_loss:{daily_pnl}")

    return StopLossDecision(False)
