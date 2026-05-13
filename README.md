# BTC Streak Reversal Bot v2.0

Trading bot for BTC/USDT streak mean-reversion via Polymarket Up/Down markets.

## Quick start

```bash
cp .env.example .env          # fill in private key + Telegram tokens
docker compose up -d postgres
docker compose run --rm bot alembic upgrade head
docker compose up -d bot
docker compose logs -f bot
```

## Architecture

See `/Users/pablo/.claude/plans/vast-fluttering-robin.md` for the full plan.

- `src/strategy/` — streak detection, signal engine, bet sizing
- `src/exchange/` — Binance klines + time sync
- `src/polymarket/` — Gamma market discovery, CLOB order placement, price guard, reconciler
- `src/db/` — SQLAlchemy models + Alembic migrations
- `src/risk/` — stop-loss rules, killswitch, recovery
- `src/telegram/` — notifier, digests, command handlers
- `src/main.py` — entrypoint with APScheduler

## Telegram commands

- `/stats` — current balance, today/week PnL, WR, bet count
- `/balance` — Polymarket USDC balance
- `/pause` — soft pause (resume with `/resume`)
- `/resume` — exit pause
- `/stop` — hard killswitch (stop placing new orders)
- `/skip <system>` — disable specific system (e.g. `/skip 15M_N6`)

## Verification

```bash
docker compose run --rm bot pytest tests/unit -v
docker compose run --rm bot pytest tests/integration -v   # requires Binance/Polymarket connectivity
```

## Configuration

All knobs live in `.env`. See `.env.example` for the full list.
Key safety defaults:
- `TIMING_BUFFER_15M_SEC=90` (was 5 in spec — extended for maker fill rate)
- `TIMING_BUFFER_1H_SEC=180` (was 20 in spec)
- `PRICE_GUARD_MAX=0.53` — skip bet if mid-price has run away
- `SYSTEM_1H_*=false` by default until hourly market mapping is validated
