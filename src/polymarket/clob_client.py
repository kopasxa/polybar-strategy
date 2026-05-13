from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx

from src.config import get_settings
from src.utils.logger import get_logger

log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class PlacedOrder:
    order_id: str
    token_id: str
    side: str  # "BUY"
    price: Decimal
    size: Decimal
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class OrderStatus:
    order_id: str
    status: str  # "MATCHED", "LIVE", "CANCELLED", "OPEN", "FILLED", "PARTIALLY_FILLED"
    filled_size: Decimal
    avg_price: Decimal | None


class ClobClient:
    """Async wrapper around py-clob-client-v2.

    Uses POLY_1271 (signature_type=3) when funder is set — deposit wallet flow.
    Falls back to EOA (signature_type=0) when no funder is configured.
    """

    def __init__(self) -> None:
        from py_clob_client_v2.client import ClobClient as _ClobClient

        s = get_settings()
        funder = s.polymarket_funder_address or None

        # L1: derive API credentials using the private key
        _l1 = _ClobClient(
            host=s.polymarket_host,
            chain_id=s.polymarket_chain_id,
            key=s.polymarket_private_key,
        )

        # Determine signature type: use POLY_1271 (3) only when funder is a separate
        # deposit-wallet contract; use EOA (0) when key and funder are the same address.
        from eth_account import Account
        key_address = Account.from_key(s.polymarket_private_key).address
        if funder and funder.lower() != key_address.lower():
            sig_type = 3  # POLY_1271: separate deposit wallet controlled by EOA
        else:
            sig_type = 0  # EOA: key IS the trading wallet
            funder = None
        creds = _l1.create_or_derive_api_key()

        # L2: full client with credentials + signature type
        self._sync = _ClobClient(
            host=s.polymarket_host,
            chain_id=s.polymarket_chain_id,
            key=s.polymarket_private_key,
            creds=creds,
            signature_type=sig_type,
            funder=funder,
        )
        self._http = httpx.AsyncClient(base_url=s.polymarket_host, timeout=10.0)
        log.info("clob.initialized", funder=funder, signature_type=sig_type)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _run(self, fn, *args, **kwargs):
        return await asyncio.to_thread(fn, *args, **kwargs)

    async def place_limit_buy(self, token_id: str, price: Decimal, size: Decimal) -> PlacedOrder:
        from py_clob_client_v2.clob_types import OrderArgsV2, OrderType

        args = OrderArgsV2(
            token_id=token_id,
            price=float(price),
            size=float(size),
            side="BUY",
        )
        signed = await self._run(self._sync.create_order, args)
        result = await self._run(self._sync.post_order, signed, OrderType.GTC)
        order_id = str(result.get("orderID") or result.get("orderId") or "")
        log.info("clob.order_placed", token_id=token_id, price=str(price), size=str(size), order_id=order_id)
        return PlacedOrder(
            order_id=order_id,
            token_id=token_id,
            side="BUY",
            price=price,
            size=size,
            raw=result,
        )

    async def cancel_order(self, order_id: str) -> dict[str, Any]:
        from py_clob_client_v2.clob_types import OrderPayload

        result = await self._run(self._sync.cancel_order, OrderPayload(orderID=order_id))
        log.info("clob.order_cancelled", order_id=order_id)
        return result

    async def get_order(self, order_id: str) -> OrderStatus:
        data = await self._run(self._sync.get_order, order_id)
        return OrderStatus(
            order_id=order_id,
            status=str(data.get("status", "UNKNOWN")),
            filled_size=Decimal(str(data.get("size_matched", "0"))),
            avg_price=Decimal(str(data["price"])) if data.get("price") else None,
        )

    async def get_open_orders(self) -> list[OrderStatus]:
        data = await self._run(self._sync.get_open_orders)
        out: list[OrderStatus] = []
        for o in data or []:
            out.append(OrderStatus(
                order_id=str(o.get("id") or o.get("order_id") or ""),
                status=str(o.get("status", "UNKNOWN")),
                filled_size=Decimal(str(o.get("size_matched", "0"))),
                avg_price=Decimal(str(o["price"])) if o.get("price") else None,
            ))
        return out

    async def get_ask_liquidity_at_price(self, token_id: str, max_price: Decimal) -> Decimal:
        """Total USD value of sell orders (asks) at price <= max_price.

        Used to verify ≥$50 liquidity exists at $0.22 before placing (spec §8).
        Returns 0 on error — caller decides whether to skip or proceed.
        """
        try:
            r = await self._http.get("/book", params={"token_id": token_id})
            r.raise_for_status()
            data = r.json()
            asks = data.get("asks", [])
            total_usd = Decimal("0")
            for ask in asks:
                p = Decimal(str(ask.get("price", "999")))
                s = Decimal(str(ask.get("size", "0")))
                if p <= max_price:
                    total_usd += p * s
            return total_usd
        except Exception as e:
            log.warning("clob.liquidity_check_failed", token_id=token_id, error=str(e))
            return Decimal("0")

    async def get_balance_usdc(self) -> Decimal:
        from py_clob_client_v2.clob_types import AssetType, BalanceAllowanceParams

        params = BalanceAllowanceParams(asset_type=AssetType.COLLATERAL)
        data = await self._run(self._sync.get_balance_allowance, params)
        bal = data.get("balance") if isinstance(data, dict) else None
        if bal is None:
            return Decimal("0")
        v = Decimal(str(bal))
        if v > Decimal("1000000"):
            v = v / Decimal("1000000")
        return v
