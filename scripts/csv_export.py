"""Export bets table to CSV.

Usage (inside container):
    python -m scripts.csv_export > bets.csv
or with date range:
    python -m scripts.csv_export 2026-05-01 2026-05-10 > may.csv
"""
from __future__ import annotations

import asyncio
import csv
import sys
from datetime import datetime, timezone

from sqlalchemy import select

from src.db.models import Bet
from src.db.session import session_scope


async def export(since: datetime | None = None, until: datetime | None = None) -> None:
    async with session_scope() as session:
        q = select(Bet).order_by(Bet.signal_ts)
        if since:
            q = q.where(Bet.signal_ts >= since)
        if until:
            q = q.where(Bet.signal_ts < until)
        rows = list((await session.execute(q)).scalars())

    writer = csv.writer(sys.stdout)
    cols = [c.name for c in Bet.__table__.columns]
    writer.writerow(cols)
    for r in rows:
        writer.writerow([getattr(r, c) for c in cols])


def main() -> None:
    args = sys.argv[1:]
    since = until = None
    if len(args) >= 1:
        since = datetime.fromisoformat(args[0]).replace(tzinfo=timezone.utc)
    if len(args) >= 2:
        until = datetime.fromisoformat(args[1]).replace(tzinfo=timezone.utc)
    asyncio.run(export(since, until))


if __name__ == "__main__":
    main()
