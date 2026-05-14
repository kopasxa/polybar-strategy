from __future__ import annotations

from decimal import Decimal

from src.strategy.streak_detector import Candle, candle_direction, detect_streak, opposite


def c(o: str, cl: str, h: str | None = None, l: str | None = None, t: int = 0) -> Candle:
    o_d, cl_d = Decimal(o), Decimal(cl)
    return Candle(
        open_time_ms=t,
        open=o_d,
        high=Decimal(h) if h else max(o_d, cl_d),
        low=Decimal(l) if l else min(o_d, cl_d),
        close=cl_d,
    )


def test_direction_up_when_close_equal_open():
    assert candle_direction("100", "100") == "UP"


def test_direction_up_when_close_above_open():
    assert candle_direction("100", "101") == "UP"


def test_direction_down_when_close_below_open():
    assert candle_direction("100", "99") == "DOWN"


def test_streak_empty():
    assert detect_streak([]) is None


def test_streak_single():
    s = detect_streak([c("100", "101")])
    assert s is not None
    assert s.n == 1
    assert s.direction == "UP"
    assert s.first_candle == s.last_candle


def test_streak_three_same():
    candles = [c("100", "101"), c("101", "102"), c("102", "103")]
    s = detect_streak(candles)
    assert s is not None
    assert s.n == 3
    assert s.direction == "UP"


def test_streak_breaks_on_opposite():
    candles = [
        c("100", "99"),    # DOWN
        c("99", "100"),    # UP <-- streak start
        c("100", "101"),   # UP
        c("101", "102"),   # UP (last)
    ]
    s = detect_streak(candles)
    assert s is not None
    assert s.n == 3
    assert s.direction == "UP"
    assert s.first_candle.open == Decimal("99")


def test_streak_seven_15m():
    candles = [c("101", "100")] + [c("100", "101")] * 7
    s = detect_streak(candles)
    assert s is not None
    assert s.n == 7
    assert s.direction == "UP"


def test_streak_move_pct():
    # Streak of 3 UP: open_first=100, close_last=103 → move=3%
    candles = [c("100", "101"), c("101", "102"), c("102", "103")]
    s = detect_streak(candles)
    assert s is not None
    expected = abs(Decimal("103") - Decimal("100")) / Decimal("100") * Decimal("100")
    assert s.streak_move_pct == expected  # 3.0


def test_streak_move_pct_single_candle():
    s = detect_streak([c("100", "101")])
    assert s is not None
    assert s.streak_move_pct == Decimal("1")


def test_pre15_abs_move_zero_when_insufficient_history():
    candles = [c("100", "99")] + [c("99", "100")] * 3
    s = detect_streak(candles)
    assert s is not None
    assert s.pre15_abs_move_pct == Decimal("0")


def test_pre50_range_zero_when_insufficient_history():
    candles = [c("100", "99")] + [c("99", "100")] * 3
    s = detect_streak(candles)
    assert s is not None
    assert s.pre50_range_pct == Decimal("0")


def test_pre50_range_pct_computed():
    # 50 pre-context candles with known high/low, then a DOWN breaker, then 1 UP streak candle
    pre_candles = [c("100", "101", h="102", l="99") for _ in range(50)]
    breaker = c("101", "100", h="101", l="99")   # DOWN
    streak_candle = c("100", "101", h="102", l="100")  # UP

    candles = pre_candles + [breaker] + [streak_candle]
    s = detect_streak(candles)
    assert s is not None
    assert s.n == 1
    assert s.direction == "UP"
    # pre50 window = indices 0..49 (the 50 UP candles)
    # max_high=102, min_low=99 → range = 3/99 * 100 ≈ 3.03%
    expected = (Decimal("102") - Decimal("99")) / Decimal("99") * Decimal("100")
    assert abs(s.pre50_range_pct - expected) < Decimal("0.0001")


def test_pre15_abs_move_pct_computed():
    # 15 UP pre-context candles, then a DOWN breaker, then 1 UP streak candle
    pre_candles = []
    price = Decimal("100")
    for _ in range(15):
        next_price = price * Decimal("1.001")
        pre_candles.append(c(str(price), str(next_price)))
        price = next_price
    breaker = c(str(price), str(price - Decimal("1")))
    price_after = price - Decimal("1")
    streak_candle = c(str(price_after), str(price_after * Decimal("1.002")))
    candles = pre_candles + [breaker] + [streak_candle]

    s = detect_streak(candles)
    assert s is not None
    assert s.n == 1
    assert s.direction == "UP"
    pre15_open = candles[1].open
    pre15_close = candles[15].close
    expected_pre15 = abs(pre15_close - pre15_open) / pre15_open * Decimal("100")
    assert abs(s.pre15_abs_move_pct - expected_pre15) < Decimal("0.0001")


def test_opposite():
    assert opposite("UP") == "DOWN"
    assert opposite("DOWN") == "UP"
