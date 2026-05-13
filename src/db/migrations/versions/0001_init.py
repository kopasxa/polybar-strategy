"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-05-10 00:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "bets",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("system", sa.String(16), nullable=False, index=True),
        sa.Column("timeframe", sa.String(8), nullable=False),
        sa.Column("signal_ts", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("streak_n", sa.Integer, nullable=False),
        sa.Column("streak_dir", sa.String(4), nullable=False),
        sa.Column("bet_side", sa.String(4), nullable=False),
        sa.Column("bet_size", sa.Numeric(18, 8), nullable=False),
        sa.Column("polymarket_market_slug", sa.String(128)),
        sa.Column("condition_id", sa.String(80)),
        sa.Column("token_id", sa.String(80)),
        sa.Column("order_id", sa.String(80), index=True),
        sa.Column("order_status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("fill_price", sa.Numeric(10, 6)),
        sa.Column("filled_size", sa.Numeric(18, 8)),
        sa.Column("binance_open", sa.Numeric(18, 8)),
        sa.Column("binance_close", sa.Numeric(18, 8)),
        sa.Column("binance_outcome", sa.String(4)),
        sa.Column("chainlink_outcome", sa.String(4)),
        sa.Column("polymarket_resolution_ts", sa.DateTime(timezone=True)),
        sa.Column("pnl_predicted", sa.Numeric(18, 8)),
        sa.Column("pnl_actual", sa.Numeric(18, 8)),
        sa.Column("balance_after", sa.Numeric(18, 8)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "balance_snapshots",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, index=True),
        sa.Column("balance_usdc", sa.Numeric(18, 8), nullable=False),
        sa.Column("source", sa.String(24), nullable=False),
    )

    op.create_table(
        "signals_log",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, index=True),
        sa.Column("timeframe", sa.String(8), nullable=False),
        sa.Column("streak_n", sa.Integer, nullable=False),
        sa.Column("streak_dir", sa.String(4), nullable=False),
        sa.Column("system", sa.String(16)),
        sa.Column("action", sa.String(48), nullable=False),
    )

    op.create_table(
        "events",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, index=True),
        sa.Column("level", sa.String(16), nullable=False),
        sa.Column("message", sa.String(512), nullable=False),
        sa.Column("payload", sa.JSON),
    )

    op.create_table(
        "bot_state",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("is_paused", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("paused_reason", sa.String(256)),
        sa.Column("current_balance", sa.Numeric(18, 8), nullable=False, server_default="0"),
        sa.Column("consecutive_losses", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_heartbeat_ts", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("bot_state")
    op.drop_table("events")
    op.drop_table("signals_log")
    op.drop_table("balance_snapshots")
    op.drop_table("bets")
