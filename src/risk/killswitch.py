from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db import repository as repo
from src.utils.logger import get_logger

log = get_logger(__name__)


async def is_paused(session: AsyncSession) -> bool:
    s = get_settings()
    state = await repo.get_or_create_state(session, s.starting_balance)
    return state.is_paused


async def pause(session: AsyncSession, reason: str) -> None:
    log.warning("killswitch.engaged", reason=reason)
    await repo.set_paused(session, True, reason)


async def resume(session: AsyncSession) -> None:
    log.info("killswitch.released")
    await repo.set_paused(session, False, None)
