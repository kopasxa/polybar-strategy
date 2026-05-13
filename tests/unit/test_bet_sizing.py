from __future__ import annotations

from decimal import Decimal

from src.strategy.bet_sizing import calculate_bet, tokens_for_bet


def test_starting_bet_at_starting_balance():
    assert calculate_bet(Decimal("5500")) == Decimal("150.00")


def test_below_starting_returns_starting_bet():
    assert calculate_bet(Decimal("5000")) == Decimal("150")


def test_one_step_up():
    # +10% to balance → bet *= 1.1
    assert calculate_bet(Decimal("6050")) == Decimal("165.00")


def test_two_steps():
    # 5500 * 1.21 = 6655
    assert calculate_bet(Decimal("6655")) == Decimal("181.50")


def test_seven_steps():
    # 5500 * 1.1^7 = 10717.94..., bet = 150 * 1.1^7 = 292.31
    val = calculate_bet(Decimal("10718"))
    assert val == Decimal("292.31")


def test_no_decrease_at_zero_balance():
    assert calculate_bet(Decimal("0")) == Decimal("150")


def test_tokens_for_bet():
    # $150 / $0.51 = 294.117647...
    tokens = tokens_for_bet(Decimal("150"))
    assert tokens == Decimal("294.117647")
