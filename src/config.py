from __future__ import annotations

from decimal import Decimal
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # Database
    database_url: str = "postgresql+asyncpg://polybars:changeme@postgres:5432/polybars"

    # Polymarket
    polymarket_private_key: str = ""
    polymarket_funder_address: str = ""
    polymarket_chain_id: int = 137
    polymarket_host: str = "https://clob.polymarket.com"
    polymarket_gamma_host: str = "https://gamma-api.polymarket.com"

    # Binance
    binance_host: str = "https://api.binance.com"
    binance_symbol: str = "BTCUSDT"

    # Telegram
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_admin_user_ids: str = ""

    # Strategy — spec §10
    starting_balance: Decimal = Decimal("3000")
    starting_bet: Decimal = Decimal("50")
    max_bet: Decimal = Decimal("100")           # Polymarket liquidity cap
    compound_step: Decimal = Decimal("0.10")    # +10% balance → bet × 1.10
    token_price: Decimal = Decimal("0.22")      # fixed LIMIT maker price
    min_liquidity_usd: Decimal = Decimal("50")  # skip signal if <$50 available at token_price

    # Order cancellation cutoffs — 15M FREQUENT: 5 min, 1H FREQUENT: 20 min
    order_timeout_15m_sec: int = 300   # 5 min for 15M systems
    order_timeout_1h_sec: int = 1200   # 20 min for 1H systems

    # Systems — 1H FREQUENT (N=3,4,5,6) and 15M FREQUENT (N=4,5,6,7,8)
    system_1h_n3_enabled: bool = True
    system_1h_n4_enabled: bool = True
    system_1h_n5_enabled: bool = True
    system_1h_n6_enabled: bool = True
    system_15m_n4_enabled: bool = True
    system_15m_n5_enabled: bool = True
    system_15m_n6_enabled: bool = True
    system_15m_n7_enabled: bool = True
    system_15m_n8_enabled: bool = True

    # Risk — spec §8
    stop_loss_consecutive: int = 10
    stop_loss_daily_pct: Decimal = Decimal("0.30")  # -30% balance in one day → stop
    min_balance: Decimal = Decimal("500")

    # Operations
    timezone: str = "Europe/Moscow"
    heartbeat_interval_hours: int = 6
    reconcile_interval_minutes: int = 30
    log_level: str = "INFO"

    @property
    def admin_ids(self) -> list[int]:
        if not self.telegram_admin_user_ids:
            return []
        return [int(x.strip()) for x in self.telegram_admin_user_ids.split(",") if x.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
