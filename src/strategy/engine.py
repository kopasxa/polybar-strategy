from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from src.config import Settings, get_settings
from src.db import repository as repo
from src.db.models import Bet
from src.db.session import session_scope
from src.exchange.binance_client import BinanceClient, BinanceInterval
from src.polymarket.clob_client import ClobClient
from src.polymarket.gamma_client import GammaClient
from src.polymarket.market_resolver import resolve_15m_market, resolve_1h_market
from src.polymarket.price_guard import is_price_acceptable
from src.risk import killswitch, stop_loss
from src.strategy.bet_sizing import calculate_bet, tokens_for_bet
from src.strategy.signal_engine import Signal, SYSTEMS, match_signals, system_enabled
from src.strategy.streak_detector import detect_streak, opposite
from src.telegram.notifier import TelegramNotifier
from src.utils.logger import get_logger

log = get_logger(__name__)

Timeframe = Literal["15M", "1H"]
INTERVAL_MAP: dict[Timeframe, BinanceInterval] = {"15M": "15m", "1H": "1h"}


class TradingEngine:
    def __init__(
        self,
        binance: BinanceClient,
        gamma: GammaClient,
        clob: ClobClient,
        notifier: TelegramNotifier,
    ) -> None:
        self.binance = binance
        self.gamma = gamma
        self.clob = clob
        self.notifier = notifier
        self._active_systems: set[str] = set()  # de-duplication for currently-pending bets

    async def tick(self, timeframe: Timeframe) -> None:
        """Called shortly before candle close. Detects streak, fires matching signals."""
        s = get_settings()
        async with session_scope() as session:
            if await killswitch.is_paused(session):
                log.info("engine.skip_paused", tf=timeframe)
                return
            decision = await stop_loss.evaluate(session)
            if decision.triggered:
                await killswitch.pause(session, reason=f"auto_stoploss:{decision.reason}")
                await self.notifier.notify_killswitch(True, decision.reason)
                return

        if not self._any_system_enabled(timeframe, s):
            log.debug("engine.no_systems_enabled", tf=timeframe)
            return

        try:
            await self.binance.sync_time()
            # 15M: 50 pre-context + 8 streak + buffer = 65; 1H: 15 pre-context + 6 streak + buffer = 30
            limit = 65 if timeframe == "15M" else 30
            candles = await self.binance.get_klines(INTERVAL_MAP[timeframe], limit=limit)
        except Exception as e:
            log.error("engine.binance_failed", tf=timeframe, error=str(e))
            await self._log_error("binance.fetch_failed", {"tf": timeframe, "error": str(e)})
            return

        streak = detect_streak(candles)
        if streak is None:
            return

        async with session_scope() as session:
            await repo.log_signal(
                session,
                timeframe=timeframe,
                streak_n=streak.n,
                streak_dir=streak.direction,
                system=None,
                action="observed",
            )

        signals = match_signals(timeframe, streak, s)
        log.info(
            "engine.signals",
            tf=timeframe,
            streak_n=streak.n,
            dir=streak.direction,
            streak_move_pct=round(float(streak.streak_move_pct), 4),
            pre15_abs_move_pct=round(float(streak.pre15_abs_move_pct), 4),
            fired=len(signals),
        )
        for signal in signals:
            await self._handle_signal(signal)

    def _any_system_enabled(self, tf: Timeframe, s: Settings) -> bool:
        return any(sys_.timeframe == tf and system_enabled(sys_, s) for sys_ in SYSTEMS)

    async def _handle_signal(self, signal: Signal) -> None:
        s = get_settings()
        sid = signal.system.id

        # Duplicate guard: don't open a second bet from the same system while previous is pending.
        if sid in self._active_systems:
            log.info("engine.skip_duplicate", system=sid)
            async with session_scope() as session:
                await repo.log_signal(
                    session,
                    timeframe=signal.system.timeframe,
                    streak_n=signal.streak.n,
                    streak_dir=signal.streak.direction,
                    system=sid,
                    action="skipped:duplicate",
                )
            return

        # Find market.
        now_ms = self.binance.now_ms()
        if signal.system.timeframe == "15M":
            market = await resolve_15m_market(self.gamma, now_ms)
        else:
            market = await resolve_1h_market(self.gamma, now_ms)

        if market is None:
            await self._log_error("engine.market_not_found", {"system": sid})
            return

        token_id = market.token_up if signal.bet_direction == "UP" else market.token_down
        limit_price = signal.system.limit_price

        ok, liquidity = await is_price_acceptable(self.clob, token_id, limit_price)
        if not ok:
            async with session_scope() as session:
                await repo.log_signal(
                    session,
                    timeframe=signal.system.timeframe,
                    streak_n=signal.streak.n,
                    streak_dir=signal.streak.direction,
                    system=sid,
                    action=f"skipped:liquidity:{liquidity}",
                )
            return

        # Sizing.
        async with session_scope() as session:
            state = await repo.get_or_create_state(session, s.starting_balance)
            bet_size = calculate_bet(state.current_balance)
        tokens = tokens_for_bet(bet_size, limit_price)

        # Insert bet row before placing.
        bet_row = Bet(
            system=sid,
            timeframe=signal.system.timeframe,
            signal_ts=datetime.now(timezone.utc),
            streak_n=signal.streak.n,
            streak_dir=signal.streak.direction,
            bet_side=signal.bet_direction,
            bet_size=bet_size,
            polymarket_market_slug=market.slug,
            condition_id=market.condition_id,
            token_id=token_id,
            order_status="pending",
            binance_open=signal.streak.last_candle.open,
        )
        async with session_scope() as session:
            await repo.insert_bet(session, bet_row)
            await repo.log_signal(
                session,
                timeframe=signal.system.timeframe,
                streak_n=signal.streak.n,
                streak_dir=signal.streak.direction,
                system=sid,
                action="fired",
            )
            bet_id = bet_row.id

        # Place limit order.
        try:
            order = await self.clob.place_limit_buy(token_id, limit_price, tokens)
        except Exception as e:
            log.error("engine.place_failed", system=sid, error=str(e))
            async with session_scope() as session:
                await repo.update_bet(session, bet_id, order_status="error")
                await repo.log_event(session, "ERROR", "place_order_failed", {"system": sid, "error": str(e)})
            await self.notifier.notify_alert("ERROR", f"Place failed for {sid}: {e}")
            return

        async with session_scope() as session:
            await repo.update_bet(
                session,
                bet_id,
                order_id=order.order_id,
                order_status="placed",
            )

        await self.notifier.notify_bet_placed(
            system=sid,
            streak_n=signal.streak.n,
            streak_dir=signal.streak.direction,
            bet_side=signal.bet_direction,
            bet_size=bet_size,
            tokens=tokens,
            order_id=order.order_id,
            market_slug=market.slug,
            price=limit_price,
        )

        self._active_systems.add(sid)

        # Schedule fill check + post-close resolution.
        asyncio.create_task(self._track_order(bet_id, order.order_id, signal))

    async def _track_order(self, bet_id: int, order_id: str, signal: Signal) -> None:
        s = get_settings()
        sid = signal.system.id
        cutoff_sec = s.order_timeout_15m_sec if signal.system.timeframe == "15M" else s.order_timeout_1h_sec
        try:
            await asyncio.sleep(cutoff_sec)
            status = await self.clob.get_order(order_id)
            if status.status.upper() not in ("MATCHED", "FILLED", "PARTIALLY_FILLED"):
                # Cancel
                try:
                    await self.clob.cancel_order(order_id)
                except Exception as e:
                    log.warning("engine.cancel_failed", order_id=order_id, error=str(e))
                async with session_scope() as session:
                    await repo.update_bet(session, bet_id, order_status="cancelled_timeout")
                await self.notifier.notify_bet_cancelled(order_id, f"timeout {cutoff_sec}s")
                self._active_systems.discard(sid)
                return

            async with session_scope() as session:
                await repo.update_bet(
                    session,
                    bet_id,
                    order_status="filled",
                    fill_price=status.avg_price,
                    filled_size=status.filled_size,
                )
            await self.notifier.notify_bet_filled(
                order_id, status.avg_price or signal.system.limit_price, signal.system.timeframe
            )

            # Wait until candle closes, then evaluate Binance outcome.
            await self._wait_until_candle_close(signal.system.timeframe)
            await self._evaluate_preliminary(bet_id, signal)
        finally:
            self._active_systems.discard(sid)

    async def _wait_until_candle_close(self, tf: Timeframe) -> None:
        # Compute next close boundary: 15M = next :00/:15/:30/:45, 1H = next :00.
        now_s = self.binance.now_ms() // 1000
        width = 900 if tf == "15M" else 3600
        next_close = (now_s // width + 1) * width
        delay = max(0, next_close - now_s) + 5  # +5s buffer for Binance to publish closed candle
        log.info("engine.waiting_close", tf=tf, delay_sec=delay)
        await asyncio.sleep(delay)

    async def _evaluate_preliminary(self, bet_id: int, signal: Signal) -> None:
        s = get_settings()
        # Refresh klines: now the candle that was forming is closed.
        try:
            candles = await self.binance.get_klines(INTERVAL_MAP[signal.system.timeframe], limit=2)
        except Exception as e:
            await self._log_error("engine.preliminary_fetch_failed", {"error": str(e)})
            return
        if not candles:
            return
        # The candle that fired the signal is the second-to-last (now closed) row.
        target = candles[-2] if len(candles) >= 2 else candles[-1]
        outcome = target.direction  # UP or DOWN
        async with session_scope() as session:
            # We bet against the streak; we win if the new candle's outcome equals our bet_side.
            bet_side = signal.bet_direction
            won = outcome == bet_side
            # PnL estimate at $0.22 maker: win → (1 - 0.22) * tokens, loss → -0.22 * tokens.
            from src.db.models import Bet as BetModel
            from sqlalchemy import select
            res = await session.execute(select(BetModel).where(BetModel.id == bet_id))
            bet = res.scalar_one()
            tokens = (bet.filled_size or Decimal("0"))
            limit_price = signal.system.limit_price
            if won:
                pnl_est = (Decimal("1") - limit_price) * tokens
            else:
                pnl_est = -limit_price * tokens
            await repo.update_bet(
                session,
                bet_id,
                binance_close=target.close,
                binance_outcome=outcome,
                pnl_predicted=pnl_est,
            )
            # Update consecutive loss counter (preliminary).
            state = await repo.get_or_create_state(session, s.starting_balance)
            new_consec = 0 if won else state.consecutive_losses + 1
            await repo.update_consecutive_losses(session, new_consec)

        await self.notifier.notify_preliminary(
            system=signal.system.id,
            outcome="WIN" if won else "LOSS",
            est_pnl=pnl_est,
        )

    async def _log_error(self, message: str, payload: dict) -> None:
        async with session_scope() as session:
            await repo.log_event(session, "ERROR", message, payload)
