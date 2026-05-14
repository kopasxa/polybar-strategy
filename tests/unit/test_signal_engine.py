from __future__ import annotations

from decimal import Decimal
from typing import Literal

from src.config import Settings
from src.strategy.signal_engine import match_signals
from src.strategy.streak_detector import Candle, Streak


def _candle() -> Candle:
    return Candle(0, Decimal("100"), Decimal("101"), Decimal("99"), Decimal("101"))


def _streak(
    n: int,
    direction: Literal["UP", "DOWN"] = "UP",
    streak_move_pct: str = "1.0",
    pre15_abs_move_pct: str = "3.0",
    pre50_range_pct: str = "3.0",
) -> Streak:
    """Build a Streak that passes all quality filters by default."""
    candle = _candle()
    return Streak(
        n=n,
        direction=direction,
        last_candle=candle,
        first_candle=candle,
        streak_move_pct=Decimal(streak_move_pct),
        pre15_abs_move_pct=Decimal(pre15_abs_move_pct),
        pre50_range_pct=Decimal(pre50_range_pct),
    )


def _settings(**overrides) -> Settings:
    base = dict(
        system_1h_n3_enabled=False,
        system_1h_n4_enabled=False,
        system_1h_n5_enabled=False,
        system_1h_n6_enabled=False,
        system_15m_n4_enabled=False,
        system_15m_n5_enabled=False,
        system_15m_n6_enabled=False,
        system_15m_n7_enabled=False,
        system_15m_n8_enabled=False,
    )
    base.update(overrides)
    return Settings(**base)


# ── streak_n matching ────────────────────────────────────────────────────────

def test_no_match_when_streak_too_short_for_15m():
    s = _settings(system_15m_n4_enabled=True)
    assert match_signals("15M", _streak(3), s) == []


def test_15m_n4_fires():
    s = _settings(system_15m_n4_enabled=True)
    out = match_signals("15M", _streak(4, "UP"), s)
    assert len(out) == 1
    assert out[0].system.id == "15M_N4"
    assert out[0].bet_direction == "DOWN"


def test_15m_n5_fires():
    s = _settings(system_15m_n5_enabled=True)
    out = match_signals("15M", _streak(5, "DOWN"), s)
    assert len(out) == 1
    assert out[0].system.id == "15M_N5"
    assert out[0].bet_direction == "UP"


def test_15m_n6_fires():
    s = _settings(system_15m_n6_enabled=True)
    out = match_signals("15M", _streak(6, "UP"), s)
    assert len(out) == 1
    assert out[0].system.id == "15M_N6"
    assert out[0].bet_direction == "DOWN"


def test_15m_n7_fires():
    s = _settings(system_15m_n7_enabled=True)
    out = match_signals("15M", _streak(7, "DOWN"), s)
    assert len(out) == 1
    assert out[0].system.id == "15M_N7"
    assert out[0].bet_direction == "UP"


def test_15m_n8_fires():
    s = _settings(system_15m_n8_enabled=True)
    out = match_signals("15M", _streak(8, "UP"), s)
    assert len(out) == 1
    assert out[0].system.id == "15M_N8"
    assert out[0].bet_direction == "DOWN"


def test_1h_n3_fires():
    s = _settings(system_1h_n3_enabled=True)
    out = match_signals("1H", _streak(3, "DOWN"), s)
    assert len(out) == 1
    assert out[0].system.id == "1H_N3"
    assert out[0].bet_direction == "UP"


def test_1h_n4_fires():
    s = _settings(system_1h_n4_enabled=True)
    out = match_signals("1H", _streak(4, "UP"), s)
    assert len(out) == 1
    assert out[0].system.id == "1H_N4"
    assert out[0].bet_direction == "DOWN"


def test_1h_n5_fires():
    s = _settings(system_1h_n5_enabled=True)
    out = match_signals("1H", _streak(5, "DOWN"), s)
    assert len(out) == 1
    assert out[0].system.id == "1H_N5"
    assert out[0].bet_direction == "UP"


def test_1h_n6_fires():
    s = _settings(system_1h_n6_enabled=True)
    out = match_signals("1H", _streak(6, "UP"), s)
    assert len(out) == 1
    assert out[0].system.id == "1H_N6"
    assert out[0].bet_direction == "DOWN"


# ── 15M quality filters (streak_move + pre50_range) ─────────────────────────

def test_15m_streak_move_filter_blocks_signal():
    s = _settings(system_15m_n6_enabled=True)
    # streak_move_pct=0.5 < 0.65 threshold
    out = match_signals("15M", _streak(6, streak_move_pct="0.5"), s)
    assert out == []


def test_15m_streak_move_at_threshold_passes():
    s = _settings(system_15m_n6_enabled=True)
    out = match_signals("15M", _streak(6, streak_move_pct="0.65"), s)
    assert len(out) == 1


def test_15m_pre50_range_filter_blocks_signal():
    s = _settings(system_15m_n6_enabled=True)
    # pre50_range=1.5 < 2.0 threshold
    out = match_signals("15M", _streak(6, pre50_range_pct="1.5"), s)
    assert out == []


def test_15m_pre50_range_at_threshold_passes():
    s = _settings(system_15m_n6_enabled=True)
    out = match_signals("15M", _streak(6, pre50_range_pct="2.0"), s)
    assert len(out) == 1


def test_15m_pre15_filter_not_applied():
    # 15M systems don't use pre15_abs_move — low value should still pass
    s = _settings(system_15m_n6_enabled=True)
    out = match_signals("15M", _streak(6, pre15_abs_move_pct="0.0"), s)
    assert len(out) == 1


# ── 1H quality filters (streak_move + pre15_abs_move) ───────────────────────

def test_1h_streak_move_filter_blocks_signal():
    s = _settings(system_1h_n4_enabled=True)
    out = match_signals("1H", _streak(4, streak_move_pct="0.5"), s)
    assert out == []


def test_1h_pre15_filter_blocks_signal():
    s = _settings(system_1h_n4_enabled=True)
    # pre15_abs_move=1.5 < 2.0 threshold
    out = match_signals("1H", _streak(4, pre15_abs_move_pct="1.5"), s)
    assert out == []


def test_1h_pre15_filter_at_threshold_passes():
    s = _settings(system_1h_n4_enabled=True)
    out = match_signals("1H", _streak(4, pre15_abs_move_pct="2.0"), s)
    assert len(out) == 1


def test_1h_pre50_range_not_applied():
    # 1H systems don't use pre50_range — low value should still pass
    s = _settings(system_1h_n4_enabled=True)
    out = match_signals("1H", _streak(4, pre50_range_pct="0.0"), s)
    assert len(out) == 1


# ── enable / disable ─────────────────────────────────────────────────────────

def test_disabled_system_does_not_fire():
    s = _settings(system_15m_n7_enabled=False)
    assert match_signals("15M", _streak(7), s) == []


# ── timeframe isolation ──────────────────────────────────────────────────────

def test_1h_system_does_not_fire_on_15m_data():
    s = _settings(system_1h_n5_enabled=True)
    assert match_signals("15M", _streak(5), s) == []


def test_15m_system_does_not_fire_on_1h_data():
    s = _settings(system_15m_n5_enabled=True)
    assert match_signals("1H", _streak(5), s) == []


def test_correct_system_fires_per_timeframe():
    s = _settings(system_15m_n5_enabled=True, system_1h_n5_enabled=True)
    out_15m = match_signals("15M", _streak(5), s)
    assert len(out_15m) == 1
    assert out_15m[0].system.id == "15M_N5"

    out_1h = match_signals("1H", _streak(5), s)
    assert len(out_1h) == 1
    assert out_1h[0].system.id == "1H_N5"
