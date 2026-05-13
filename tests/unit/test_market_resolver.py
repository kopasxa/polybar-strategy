from __future__ import annotations

from src.polymarket.market_resolver import bucket_close_unix


def test_bucket_close_15m_at_start_of_window():
    # 14:00:00 UTC = 1715000400 ... use a deterministic example.
    now_ms = 1_715_000_400 * 1000  # 14:00:00 (start of 15m bucket)
    assert bucket_close_unix(now_ms, "15m") == 1_715_000_400 + 900


def test_bucket_close_15m_mid_window():
    now_ms = (1_715_000_400 + 7 * 60) * 1000  # 14:07:00
    assert bucket_close_unix(now_ms, "15m") == 1_715_000_400 + 900


def test_bucket_close_15m_just_before_close():
    now_ms = (1_715_000_400 + 14 * 60 + 59) * 1000  # 14:14:59
    assert bucket_close_unix(now_ms, "15m") == 1_715_000_400 + 900


def test_bucket_close_1h_mid_window():
    base = 1_715_000_400  # 14:00:00 (assumed hour-aligned for the test)
    now_ms = (base + 1800) * 1000  # 14:30:00
    assert bucket_close_unix(now_ms, "1h") == base + 3600


def test_bucket_close_5m():
    base = 1_715_000_400
    now_ms = (base + 60) * 1000  # 14:01:00
    assert bucket_close_unix(now_ms, "5m") == base + 300
