from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from src.config import get_settings
from src.db import repository as repo
from src.db.session import session_scope
from src.polymarket.clob_client import ClobClient
from src.risk import killswitch
from src.utils.logger import get_logger

log = get_logger(__name__)


def _admin_only(handler):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        s = get_settings()
        admins = s.admin_ids
        user = update.effective_user
        if admins and (user is None or user.id not in admins):
            await update.message.reply_text("⛔ Not authorized")
            return
        return await handler(update, context)
    return wrapper


@_admin_only
async def cmd_stats(update: Update, _ctx: ContextTypes.DEFAULT_TYPE) -> None:
    s = get_settings()
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = today - timedelta(days=7)
    async with session_scope() as session:
        state = await repo.get_or_create_state(session, s.starting_balance)
        daily = await repo.aggregate_period(session, since=today)
        weekly = await repo.aggregate_period(session, since=week_ago)
    msg = (
        f"\U0001F4C8 *Stats*\n"
        f"Balance: ${state.current_balance}\n"
        f"Paused: {state.is_paused} ({state.paused_reason or '-'})\n"
        f"Consecutive losses: {state.consecutive_losses}\n"
        f"\n*Today*: {daily['bets_count']} bets, WR {daily['wr']*100:.1f}%, PnL {daily['pnl_actual']:+}\n"
        f"*Week*:  {weekly['bets_count']} bets, WR {weekly['wr']*100:.1f}%, PnL {weekly['pnl_actual']:+}"
    )
    await update.message.reply_markdown(msg)


@_admin_only
async def cmd_balance(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    clob: ClobClient | None = ctx.bot_data.get("clob")
    if clob is None:
        await update.message.reply_text("CLOB client not initialised")
        return
    try:
        balance = await clob.get_balance_usdc()
    except Exception as e:
        await update.message.reply_text(f"Failed to fetch balance: {e}")
        return
    await update.message.reply_markdown(f"\U0001F4B0 Polymarket USDC: *${balance}*")


@_admin_only
async def cmd_pause(update: Update, _ctx: ContextTypes.DEFAULT_TYPE) -> None:
    async with session_scope() as session:
        await killswitch.pause(session, reason="manual:/pause")
    await update.message.reply_text("⏸ Paused")


@_admin_only
async def cmd_resume(update: Update, _ctx: ContextTypes.DEFAULT_TYPE) -> None:
    async with session_scope() as session:
        await killswitch.resume(session)
    await update.message.reply_text("▶️ Resumed")


@_admin_only
async def cmd_stop(update: Update, _ctx: ContextTypes.DEFAULT_TYPE) -> None:
    async with session_scope() as session:
        await killswitch.pause(session, reason="hard_stop:/stop")
    await update.message.reply_text("\U0001F6D1 HARD STOP — bot will not place new bets until /resume")


def build_application(clob: ClobClient | None = None) -> Application:
    s = get_settings()
    app = Application.builder().token(s.telegram_bot_token).build()
    if clob is not None:
        app.bot_data["clob"] = clob
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("balance", cmd_balance))
    app.add_handler(CommandHandler("pause", cmd_pause))
    app.add_handler(CommandHandler("resume", cmd_resume))
    app.add_handler(CommandHandler("stop", cmd_stop))
    return app


async def run_polling(app: Application) -> None:
    await app.initialize()
    await app.start()
    if app.updater is not None:
        await app.updater.start_polling(drop_pending_updates=True)
    log.info("telegram.polling_started")
    try:
        # Block forever; cancellation handled by shutdown signal.
        while True:
            await asyncio.sleep(3600)
    finally:
        if app.updater is not None:
            await app.updater.stop()
        await app.stop()
        await app.shutdown()
