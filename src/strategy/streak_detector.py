from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

Direction = Literal["UP", "DOWN"]


@dataclass(frozen=True, slots=True)
class Candle:
    open_time_ms: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal

    @property
    def direction(self) -> Direction:
        return "UP" if self.close >= self.open else "DOWN"


@dataclass(frozen=True, slots=True)
class Streak:
    n: int
    direction: Direction
    last_candle: Candle
    first_candle: Candle
    streak_move_pct: Decimal      # abs(close_last - open_first) / open_first * 100
    pre15_abs_move_pct: Decimal   # net move over 15 bars before streak (for 1H filter)
    pre50_range_pct: Decimal      # (max_high - min_low) / min_low * 100 over 50 bars before streak (for 15M filter)


def candle_direction(open_price: Decimal | float | str, close_price: Decimal | float | str) -> Direction:
    o = Decimal(str(open_price))
    c = Decimal(str(close_price))
    return "UP" if c >= o else "DOWN"


def detect_streak(candles: list[Candle]) -> Streak | None:
    """Count consecutive same-direction candles from the end of the list.

    Candles must be ordered oldest -> newest.
    pre15_abs_move_pct requires >= 16 candles; pre50_range_pct requires >= 51 candles.
    Returns Decimal("0") for each metric when insufficient history.
    Returns None for empty list.
    """
    if not candles:
        return None
    last = candles[-1]
    direction = last.direction
    n = 1
    first_streak_idx = len(candles) - 1
    for i in range(len(candles) - 2, -1, -1):
        if candles[i].direction == direction:
            n += 1
            first_streak_idx = i
        else:
            break

    first_streak_candle = candles[first_streak_idx]
    streak_move_pct = (
        abs(last.close - first_streak_candle.open) / first_streak_candle.open * Decimal("100")
    )

    # pre15: net move over 15 bars before streak (used by 1H filter)
    pre15_end_idx = first_streak_idx - 1
    pre15_start_idx = pre15_end_idx - 14
    if pre15_start_idx >= 0:
        pre15_open = candles[pre15_start_idx].open
        pre15_close = candles[pre15_end_idx].close
        pre15_abs_move_pct = abs(pre15_close - pre15_open) / pre15_open * Decimal("100")
    else:
        pre15_abs_move_pct = Decimal("0")

    # pre50: high-low range over 50 bars before streak (used by 15M filter)
    pre50_end_idx = first_streak_idx - 1
    pre50_start_idx = pre50_end_idx - 49
    if pre50_start_idx >= 0:
        window = candles[pre50_start_idx:pre50_end_idx + 1]
        max_high = max(c.high for c in window)
        min_low = min(c.low for c in window)
        pre50_range_pct = (max_high - min_low) / min_low * Decimal("100")
    else:
        pre50_range_pct = Decimal("0")

    return Streak(
        n=n,
        direction=direction,
        last_candle=last,
        first_candle=first_streak_candle,
        streak_move_pct=streak_move_pct,
        pre15_abs_move_pct=pre15_abs_move_pct,
        pre50_range_pct=pre50_range_pct,
    )


def opposite(direction: Direction) -> Direction:
    return "DOWN" if direction == "UP" else "UP"
