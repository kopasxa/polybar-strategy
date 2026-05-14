from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from src.config import Settings
from src.strategy.streak_detector import Streak, opposite

Timeframe = Literal["15M", "1H"]
SystemId = Literal[
    "1H_N3", "1H_N4", "1H_N5", "1H_N6",
    "15M_N4", "15M_N5", "15M_N6", "15M_N7", "15M_N8",
]


@dataclass(frozen=True, slots=True)
class System:
    id: SystemId
    timeframe: Timeframe
    streak_n: int
    limit_price: Decimal
    streak_move_min_pct: Decimal
    pre15_abs_move_min_pct: Decimal  # net-move filter for 1H (0 = disabled)
    pre50_range_min_pct: Decimal     # high-low range filter for 15M (0 = disabled)


SYSTEMS: tuple[System, ...] = (
    # 1H FREQUENT: N=3,4,5,6 — streak_move>=0.75%, pre15_abs_move>=2.0%
    System(id="1H_N3", timeframe="1H", streak_n=3, limit_price=Decimal("0.22"), streak_move_min_pct=Decimal("0.75"), pre15_abs_move_min_pct=Decimal("2.0"), pre50_range_min_pct=Decimal("0")),
    System(id="1H_N4", timeframe="1H", streak_n=4, limit_price=Decimal("0.22"), streak_move_min_pct=Decimal("0.75"), pre15_abs_move_min_pct=Decimal("2.0"), pre50_range_min_pct=Decimal("0")),
    System(id="1H_N5", timeframe="1H", streak_n=5, limit_price=Decimal("0.22"), streak_move_min_pct=Decimal("0.75"), pre15_abs_move_min_pct=Decimal("2.0"), pre50_range_min_pct=Decimal("0")),
    System(id="1H_N6", timeframe="1H", streak_n=6, limit_price=Decimal("0.22"), streak_move_min_pct=Decimal("0.75"), pre15_abs_move_min_pct=Decimal("2.0"), pre50_range_min_pct=Decimal("0")),
    # 15M FREQUENT: N=4,5,6,7,8 — streak_move>=0.65%, pre50_range>=2.0%
    System(id="15M_N4", timeframe="15M", streak_n=4, limit_price=Decimal("0.22"), streak_move_min_pct=Decimal("0.65"), pre15_abs_move_min_pct=Decimal("0"), pre50_range_min_pct=Decimal("2.0")),
    System(id="15M_N5", timeframe="15M", streak_n=5, limit_price=Decimal("0.22"), streak_move_min_pct=Decimal("0.65"), pre15_abs_move_min_pct=Decimal("0"), pre50_range_min_pct=Decimal("2.0")),
    System(id="15M_N6", timeframe="15M", streak_n=6, limit_price=Decimal("0.22"), streak_move_min_pct=Decimal("0.65"), pre15_abs_move_min_pct=Decimal("0"), pre50_range_min_pct=Decimal("2.0")),
    System(id="15M_N7", timeframe="15M", streak_n=7, limit_price=Decimal("0.22"), streak_move_min_pct=Decimal("0.65"), pre15_abs_move_min_pct=Decimal("0"), pre50_range_min_pct=Decimal("2.0")),
    System(id="15M_N8", timeframe="15M", streak_n=8, limit_price=Decimal("0.22"), streak_move_min_pct=Decimal("0.65"), pre15_abs_move_min_pct=Decimal("0"), pre50_range_min_pct=Decimal("2.0")),
)


@dataclass(frozen=True, slots=True)
class Signal:
    system: System
    streak: Streak
    bet_direction: Literal["UP", "DOWN"]


def system_enabled(system: System, settings: Settings) -> bool:
    return {
        "1H_N3":  settings.system_1h_n3_enabled,
        "1H_N4":  settings.system_1h_n4_enabled,
        "1H_N5":  settings.system_1h_n5_enabled,
        "1H_N6":  settings.system_1h_n6_enabled,
        "15M_N4": settings.system_15m_n4_enabled,
        "15M_N5": settings.system_15m_n5_enabled,
        "15M_N6": settings.system_15m_n6_enabled,
        "15M_N7": settings.system_15m_n7_enabled,
        "15M_N8": settings.system_15m_n8_enabled,
    }[system.id]


def match_signals(timeframe: Timeframe, streak: Streak, settings: Settings) -> list[Signal]:
    """Return all enabled systems whose streak_n, timeframe, and quality filters match."""
    out: list[Signal] = []
    for system in SYSTEMS:
        if system.timeframe != timeframe:
            continue
        if streak.n != system.streak_n:
            continue
        if not system_enabled(system, settings):
            continue
        if streak.streak_move_pct < system.streak_move_min_pct:
            continue
        if streak.pre15_abs_move_pct < system.pre15_abs_move_min_pct:
            continue
        if streak.pre50_range_pct < system.pre50_range_min_pct:
            continue
        out.append(Signal(system=system, streak=streak, bet_direction=opposite(streak.direction)))
    return out
