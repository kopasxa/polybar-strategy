from __future__ import annotations

from decimal import Decimal

from src.config import get_settings


def calculate_bet(
    current_balance: Decimal | float | int,
    starting_balance: Decimal | None = None,
    starting_bet: Decimal | None = None,
    step: Decimal | None = None,
) -> Decimal:
    """Compound bet sizing per spec §6.3.

    For each +step (default 10%) over starting_balance, multiply bet by (1 + step).
    Never decrease bet below starting_bet.

    Uses Decimal iteration (not math.log) to avoid floating-point boundary errors
    that would otherwise misclassify e.g. balance=6655 ($5500 * 1.21) as one step instead of two.
    """
    s = get_settings()
    starting_balance = starting_balance or s.starting_balance
    starting_bet = starting_bet or s.starting_bet
    step = step or s.compound_step

    balance = Decimal(str(current_balance))
    starting_balance = Decimal(starting_balance)
    starting_bet = Decimal(starting_bet)
    step = Decimal(step)

    if balance <= 0 or starting_balance <= 0:
        return starting_bet

    factor = Decimal(1) + step
    threshold = starting_balance * factor    # next-step boundary
    multiplier = Decimal(1)
    # Cap iterations to avoid runaway in degenerate inputs.
    for _ in range(100):
        if balance < threshold:
            break
        threshold *= factor
        multiplier *= factor
    bet = (starting_bet * multiplier).quantize(Decimal("0.01"))
    return min(bet, s.max_bet)


def tokens_for_bet(bet_size: Decimal, token_price: Decimal | None = None) -> Decimal:
    s = get_settings()
    price = token_price or s.token_price
    return (Decimal(bet_size) / Decimal(price)).quantize(Decimal("0.000001"))
