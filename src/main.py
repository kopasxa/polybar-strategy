from __future__ import annotations

import asyncio
import signal
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from src.config import get_settings
from src.db import repository as repo
from src.db.session import session_scope
from src.exchange.binance_client import BinanceClient
from src.polymarket.clob_client import ClobClient
from src.polymarket.gamma_client import GammaClient
from src.polymarket.reconciler import reconcile_balance
from src.risk.recovery import recover_on_startup
from src.strategy.engine import TradingEngine
from src.telegram.commands import build_application, run_polling
from src.telegram.digest import send_daily, send_heartbeat, send_monthly, send_weekly
from src.telegram.notifier import TelegramNotifier
from src.utils.logger import configure_logging, get_logger

log = get_logger(__name__)


async def amain() -> None:
    s = get_settings()
    configure_logging(s.log_level)
    log.info("bot.starting", env="docker", tz=s.timezone)

    binance = BinanceClient()
    gamma = GammaClient()
    clob = ClobClient()
    notifier = TelegramNotifier()

    # Startup tasks.
    await binance.sync_time()
    async with session_scope() as session:
        await repo.get_or_create_state(session, s.starting_balance)
    await recover_on_startup(clob)
    try:
        live_balance = await clob.get_balance_usdc()
        async with session_scope() as session:
            await repo.update_balance(session, live_balance)
            await repo.insert_balance_snapshot(session, live_balance, source="polymarket_api")
        log.info("bot.balance_synced", balance=str(live_balance))
    except Exception as e:
        log.warning("bot.balance_sync_failed", error=str(e))

    engine = TradingEngine(binance, gamma, clob, notifier)

    tz = ZoneInfo(s.timezone)
    scheduler = AsyncIOScheduler(timezone=tz)

    # 15M tick: 5 sec before close at :00/:15/:30/:45 UTC → fires at :14:55, :29:55, :44:55, :59:55
    scheduler.add_job(
        engine.tick,
        CronTrigger(minute="14,29,44,59", second="55", timezone="UTC"),
        kwargs={"timeframe": "15M"},
        id="tick_15m",
        max_instances=1,
    )

    # 1H tick: 20 sec before close → fires at :59:40 each hour UTC
    scheduler.add_job(
        engine.tick,
        CronTrigger(minute="59", second="40", timezone="UTC"),
        kwargs={"timeframe": "1H"},
        id="tick_1h",
        max_instances=1,
    )

    # Heartbeat
    scheduler.add_job(
        send_heartbeat,
        CronTrigger(hour=f"*/{s.heartbeat_interval_hours}", timezone=tz),
        kwargs={"notifier": notifier, "hours": s.heartbeat_interval_hours},
        id="heartbeat",
    )

    # Daily / weekly / monthly digests
    scheduler.add_job(send_daily, CronTrigger(hour=0, minute=0, timezone=tz), kwargs={"notifier": notifier}, id="daily")
    scheduler.add_job(send_weekly, CronTrigger(day_of_week="mon", hour=0, minute=5, timezone=tz), kwargs={"notifier": notifier}, id="weekly")
    scheduler.add_job(send_monthly, CronTrigger(day=1, hour=0, minute=10, timezone=tz), kwargs={"notifier": notifier}, id="monthly")

    # Reconciler
    scheduler.add_job(
        reconcile_balance,
        CronTrigger(minute=f"*/{s.reconcile_interval_minutes}", timezone="UTC"),
        kwargs={"clob": clob},
        id="reconcile",
    )

    scheduler.start()
    log.info("scheduler.started", jobs=[j.id for j in scheduler.get_jobs()])

    # Telegram commands polling.
    tg_app = build_application(clob=clob)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)

    await notifier.send(f"\U0001F680 *Bot started* {datetime.now(timezone.utc).isoformat()}")

    polling_task = asyncio.create_task(run_polling(tg_app))
    await stop_event.wait()

    log.info("bot.shutting_down")
    polling_task.cancel()
    scheduler.shutdown(wait=False)
    await binance.aclose()
    await gamma.aclose()
    await clob.aclose()
    await notifier.aclose()
    await notifier.send("\U0001F6D1 *Bot stopped*")


def main() -> None:
    asyncio.run(amain())


if __name__ == "__main__":
    main()
