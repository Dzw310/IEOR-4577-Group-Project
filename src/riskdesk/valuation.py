"""Quote-only holdings valuation through the market MCP, without an advisor run."""

import asyncio
from datetime import date, datetime, timedelta, timezone
import math

from riskdesk import store
from riskdesk.agent_client import call_mcp


class ValuationUnavailable(Exception):
    """The quote lookup could not supply a complete, valid valuation."""


def _quotes(market: dict, symbols: list[str], quantities: dict, start: date, end: date) -> dict:
    prices = market["latest_prices"]
    dates = market["latest_prices_as_of"]
    for field in ("source", "snapshot_id", "fetched_at"):
        if not isinstance(market.get(field), str) or not market[field].strip():
            raise ValueError("Missing quote provenance.")
    fetched = datetime.fromisoformat(market["fetched_at"])
    if fetched.tzinfo is None:
        raise ValueError("Quote timestamp requires a timezone.")
    quotes = {}
    for symbol in symbols:
        price = prices[symbol]
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            raise ValueError("Invalid quote.")
        if not math.isfinite(price) or price <= 0 or not math.isfinite(price * quantities[symbol]):
            raise ValueError("Invalid quote.")
        quoted_date = date.fromisoformat(dates[symbol])
        if not start <= quoted_date <= end:
            raise ValueError("Quote date is outside the requested window.")
        quotes[symbol] = {
            "price": float(price),
            "data_as_of": quoted_date.isoformat(),
            "valuation_source": market["source"],
            "valuation_snapshot_id": market["snapshot_id"],
            "valuation_fetched_at": market["fetched_at"],
            "valuation_delivery_source": market.get("delivery_source"),
            "valuation_cache_hit": market.get("cache_hit"),
            "valuation_upstream_attempted": market.get("upstream_attempted"),
            "valuation_upstream_succeeded": market.get("upstream_succeeded"),
        }
    return quotes


async def refresh_holdings(user_id: str, expected_holdings_version: int, refresh: bool = False) -> dict:
    portfolio = await asyncio.to_thread(store.get_user_portfolio, user_id)
    if portfolio["holdings_version"] != expected_holdings_version:
        raise ValueError("Holdings changed. Reload and try again.")
    generation = portfolio["revision"]
    quantities = {position["symbol"]: position["quantity"] for position in portfolio["holdings"]}
    symbols = sorted(quantities)
    events = []

    async def emit(event_type, payload):
        events.append({"type": event_type, "payload": payload})

    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=90)
    quotes = {}
    try:
        for offset in range(0, len(symbols), 24):
            batch = symbols[offset : offset + 24]
            market = await call_mcp(
                "market_get_prices",
                {"symbols": batch, "start": start.isoformat(), "end": end.isoformat(), "refresh": refresh},
                user_id,
                "valuation",
                emit,
            )
            quotes.update(_quotes(market, batch, quantities, start, end))
        if not math.isfinite(portfolio["cash"] + sum(quantities[s] * q["price"] for s, q in quotes.items())):
            raise ValueError("Invalid account value.")
    except Exception:
        await asyncio.to_thread(
            store.record_valuation_attempt, user_id, expected_holdings_version, generation, events, "failed"
        )
        raise ValuationUnavailable("Prices could not be updated. Try again.") from None
    # No database transaction is held during the MCP requests. A late reply must
    # still belong to this account generation and exact holdings version.
    try:
        await asyncio.to_thread(
            store.apply_valuation, user_id, expected_holdings_version, generation, quotes, events
        )
    except ValueError:
        if events:
            await asyncio.to_thread(
                store.record_valuation_attempt, user_id, expected_holdings_version, generation, events, "discarded"
            )
        raise
    return await asyncio.to_thread(store.dashboard, user_id)
