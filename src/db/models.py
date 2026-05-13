from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, Numeric, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Bet(Base):
    __tablename__ = "bets"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    system: Mapped[str] = mapped_column(String(16), index=True)          # 1H_N5 / 1H_N6 / 15M_N6 / 15M_N7
    timeframe: Mapped[str] = mapped_column(String(8))                    # 15M / 1H
    signal_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    streak_n: Mapped[int]
    streak_dir: Mapped[str] = mapped_column(String(4))                   # UP / DOWN
    bet_side: Mapped[str] = mapped_column(String(4))                     # UP / DOWN (opposite of streak_dir)
    bet_size: Mapped[Decimal] = mapped_column(Numeric(18, 8))

    polymarket_market_slug: Mapped[str | None] = mapped_column(String(128), nullable=True)
    condition_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    token_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    order_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    order_status: Mapped[str] = mapped_column(String(24), default="pending")  # pending/placed/filled/cancelled/error
    fill_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    filled_size: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)

    binance_open: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    binance_close: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    binance_outcome: Mapped[str | None] = mapped_column(String(4), nullable=True)        # UP / DOWN
    chainlink_outcome: Mapped[str | None] = mapped_column(String(4), nullable=True)
    polymarket_resolution_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    pnl_predicted: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    pnl_actual: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    balance_after: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class BalanceSnapshot(Base):
    __tablename__ = "balance_snapshots"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, server_default=func.now())
    balance_usdc: Mapped[Decimal] = mapped_column(Numeric(18, 8))
    source: Mapped[str] = mapped_column(String(24))     # polymarket_api / derived


class SignalLog(Base):
    __tablename__ = "signals_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, server_default=func.now())
    timeframe: Mapped[str] = mapped_column(String(8))
    streak_n: Mapped[int]
    streak_dir: Mapped[str] = mapped_column(String(4))
    system: Mapped[str | None] = mapped_column(String(16), nullable=True)
    action: Mapped[str] = mapped_column(String(48))     # fired / skipped:reason


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, server_default=func.now())
    level: Mapped[str] = mapped_column(String(16))      # INFO / WARNING / ERROR
    message: Mapped[str] = mapped_column(String(512))
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class BotState(Base):
    """Single-row table holding global mutable state (paused, current_balance, last_heartbeat)."""

    __tablename__ = "bot_state"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    is_paused: Mapped[bool] = mapped_column(default=False)
    paused_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    current_balance: Mapped[Decimal] = mapped_column(Numeric(18, 8), default=Decimal("0"))
    consecutive_losses: Mapped[int] = mapped_column(default=0)
    last_heartbeat_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
