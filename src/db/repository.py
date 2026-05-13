from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import BalanceSnapshot, Bet, BotState, Event, SignalLog


# ---------- BotState ----------

async def get_or_create_state(session: AsyncSession, starting_balance: Decimal) -> BotState:
    res = await session.execute(select(BotState).where(BotState.id == 1))
    state = res.scalar_one_or_none()
    if state is None:
        state = BotState(id=1, current_balance=starting_balance)
        session.add(state)
        await session.flush()
    return state


async def set_paused(session: AsyncSession, paused: bool, reason: str | None = None) -> None:
    await session.execute(
        update(BotState)
        .where(BotState.id == 1)
        .values(is_paused=paused, paused_reason=reason if paused else None)
    )


async def update_balance(session: AsyncSession, balance: Decimal) -> None:
    await session.execute(update(BotState).where(BotState.id == 1).values(current_balance=balance))


async def update_consecutive_losses(session: AsyncSession, n: int) -> None:
    await session.execute(update(BotState).where(BotState.id == 1).values(consecutive_losses=n))


async def update_heartbeat(session: AsyncSession, ts: datetime) -> None:
    await session.execute(update(BotState).where(BotState.id == 1).values(last_heartbeat_ts=ts))


# ---------- Bets ----------

async def insert_bet(session: AsyncSession, bet: Bet) -> Bet:
    session.add(bet)
    await session.flush()
    return bet


async def get_bet_by_order(session: AsyncSession, order_id: str) -> Bet | None:
    res = await session.execute(select(Bet).where(Bet.order_id == order_id))
    return res.scalar_one_or_none()


async def get_pending_bets(session: AsyncSession) -> list[Bet]:
    res = await session.execute(select(Bet).where(Bet.order_status.in_(("pending", "placed", "filled"))))
    return list(res.scalars())


async def update_bet(session: AsyncSession, bet_id: int, **fields: Any) -> None:
    await session.execute(update(Bet).where(Bet.id == bet_id).values(**fields))


async def get_bets_in_range(session: AsyncSession, since: datetime, until: datetime | None = None) -> list[Bet]:
    until = until or datetime.now(timezone.utc)
    res = await session.execute(
        select(Bet).where(Bet.signal_ts >= since, Bet.signal_ts < until).order_by(Bet.signal_ts)
    )
    return list(res.scalars())


async def get_recent_resolved_bets(session: AsyncSession, limit: int = 20) -> list[Bet]:
    res = await session.execute(
        select(Bet)
        .where(Bet.binance_outcome.is_not(None))
        .order_by(Bet.signal_ts.desc())
        .limit(limit)
    )
    return list(res.scalars())


# ---------- Signals log ----------

async def log_signal(
    session: AsyncSession, timeframe: str, streak_n: int, streak_dir: str, system: str | None, action: str
) -> None:
    session.add(SignalLog(timeframe=timeframe, streak_n=streak_n, streak_dir=streak_dir, system=system, action=action))


# ---------- Events ----------

async def log_event(session: AsyncSession, level: str, message: str, payload: dict | None = None) -> None:
    session.add(Event(level=level, message=message, payload=payload))


# ---------- Balance snapshots ----------

async def insert_balance_snapshot(session: AsyncSession, balance: Decimal, source: str) -> None:
    session.add(BalanceSnapshot(balance_usdc=balance, source=source))


# ---------- Aggregates for digests ----------

async def aggregate_period(session: AsyncSession, since: datetime) -> dict[str, Any]:
    bets = await get_bets_in_range(session, since=since)
    resolved = [b for b in bets if b.binance_outcome is not None and b.bet_side]
    wins = [b for b in resolved if b.bet_side == b.binance_outcome]
    total_pnl_actual = sum((b.pnl_actual or Decimal("0")) for b in resolved)
    total_pnl_predicted = sum((b.pnl_predicted or Decimal("0")) for b in resolved)
    return {
        "bets_count": len(bets),
        "resolved_count": len(resolved),
        "wins": len(wins),
        "wr": (len(wins) / len(resolved)) if resolved else 0.0,
        "pnl_actual": total_pnl_actual,
        "pnl_predicted": total_pnl_predicted,
    }


def utc_day_start(dt: datetime | None = None) -> datetime:
    dt = dt or datetime.now(timezone.utc)
    return dt.replace(hour=0, minute=0, second=0, microsecond=0)


def utc_n_days_ago(n: int) -> datetime:
    return utc_day_start() - timedelta(days=n)
