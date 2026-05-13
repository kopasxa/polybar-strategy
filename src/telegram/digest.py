from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from src.config import get_settings
from src.db import repository as repo
from src.db.session import session_scope
from src.telegram.notifier import TelegramNotifier
from src.utils.logger import get_logger

log = get_logger(__name__)


def _format_period(label: str, agg: dict, balance: Decimal, current_bet: Decimal) -> str:
    wr = agg["wr"] * 100
    return (
        f"\U0001F4CA *{label} Digest*\n"
        f"Bets: {agg['bets_count']} (resolved: {agg['resolved_count']})\n"
        f"WR: {wr:.1f}% ({agg['wins']}/{agg['resolved_count']})\n"
        f"PnL actual: {agg['pnl_actual']:+}\n"
        f"PnL predicted (Binance): {agg['pnl_predicted']:+}\n"
        f"Balance: ${balance}\n"
        f"Current bet: ${current_bet}"
    )


async def send_daily(notifier: TelegramNotifier) -> None:
    s = get_settings()
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday = today - timedelta(days=1)
    async with session_scope() as session:
        agg = await repo.aggregate_period(session, since=yesterday)
        state = await repo.get_or_create_state(session, s.starting_balance)
    from src.strategy.bet_sizing import calculate_bet
    bet = calculate_bet(state.current_balance)
    await notifier.send(_format_period("Daily", agg, state.current_balance, bet))


async def send_weekly(notifier: TelegramNotifier) -> None:
    s = get_settings()
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = today - timedelta(days=7)
    async with session_scope() as session:
        agg = await repo.aggregate_period(session, since=week_ago)
        state = await repo.get_or_create_state(session, s.starting_balance)
    from src.strategy.bet_sizing import calculate_bet
    bet = calculate_bet(state.current_balance)
    await notifier.send(_format_period("Weekly", agg, state.current_balance, bet))


async def send_monthly(notifier: TelegramNotifier) -> None:
    s = get_settings()
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    month_ago = today - timedelta(days=30)
    async with session_scope() as session:
        agg = await repo.aggregate_period(session, since=month_ago)
        state = await repo.get_or_create_state(session, s.starting_balance)
    from src.strategy.bet_sizing import calculate_bet
    bet = calculate_bet(state.current_balance)
    await notifier.send(_format_period("Monthly", agg, state.current_balance, bet))


async def send_heartbeat(notifier: TelegramNotifier, hours: int) -> None:
    s = get_settings()
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    async with session_scope() as session:
        agg = await repo.aggregate_period(session, since=since)
        state = await repo.get_or_create_state(session, s.starting_balance)
        await repo.update_heartbeat(session, datetime.now(timezone.utc))
    await notifier.notify_heartbeat(
        hours=hours,
        bets=agg["bets_count"],
        wins=agg["wins"],
        pnl=agg["pnl_actual"],
        balance=state.current_balance,
    )
