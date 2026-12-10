"""Recalculate fixed allocations over a selected historical window through MCP/A2A."""

import asyncio
from datetime import date, datetime, timezone
import math
from uuid import uuid4

from riskdesk import store
from riskdesk.agent_client import call_mcp, delegate


class AnalysisWindowUnavailable(Exception):
    """A complete replacement analysis could not be produced."""


def window_dates(years: int, end: date) -> tuple[date, date]:
    if type(years) is not int or years not in (1, 3, 5):
        raise ValueError("Choose a 1, 3 or 5 year analysis window.")
    try:
        start = end.replace(year=end.year - years)
    except ValueError:
        start = end.replace(year=end.year - years, day=28)
    return start, end


def _unpriced_weights(holdings, market):
    values = {}
    for holding in holdings:
        price = market["latest_prices"][holding["symbol"]]
        if type(price) not in (int, float) or not math.isfinite(price) or price <= 0:
            raise ValueError("Current holdings need valid quotes.")
        value = price * holding["quantity"]
        if not math.isfinite(value) or value <= 0:
            raise ValueError("Current holdings need valid values.")
        values[holding["symbol"]] = value
    total = sum(values.values())
    if not math.isfinite(total) or total <= 0:
        raise ValueError("Current holdings need a valid invested total.")
    return {symbol: value / total for symbol, value in values.items()}


async def change_window(user_id: str, years: int, expected_version: int,
                        expected_holdings_version: int, expected_profile_version: int,
                        expected_portfolio_version: int) -> dict:
    start, end = window_dates(years, datetime.now(timezone.utc).date())
    snapshot = await asyncio.to_thread(
        store.analysis_window_input, user_id, expected_version, expected_holdings_version,
        expected_profile_version, expected_portfolio_version,
    )
    window = {"years": years, "version": expected_version + 1, "start": start.isoformat(), "end": end.isoformat()}
    operation_id = f"analysis-window-{uuid4()}"
    events, artifacts = [], []

    async def emit(kind, payload):
        events.append({"type": kind, "payload": payload})

    try:
        scopes = snapshot["scopes"]
        if scopes:
            symbols = {h["symbol"] for h in snapshot["holdings"]}
            for scope in scopes:
                symbols.update(scope.get("weights") or {})
            symbols.add("SPY")
            market = await call_mcp(
                "market_get_prices", {"symbols": sorted(symbols), "start": start.isoformat(),
                                      "end": end.isoformat(), "refresh": False},
                user_id, "analysis", emit,
            )
            if not isinstance(market.get("snapshot_id"), str) or not market["snapshot_id"]:
                raise ValueError("The market snapshot is unavailable.")
            for scope in scopes:
                if scope["weights"] is None:
                    scope["weights"] = _unpriced_weights(snapshot["holdings"], market)
                allocation = scope.get("allocation")
                metadata = {
                    "run_id": operation_id, "revision": snapshot["revision"],
                    "holdings_version": snapshot["holdings_version"],
                    "profile_version": scope["profile"]["version"],
                    "portfolio_version": allocation["version"] if allocation else snapshot["portfolio_version"],
                    "portfolio_state": scope["state"], "analysis_window": window,
                    "analysis_weights": scope["weights"],
                }
                if allocation:
                    metadata.update(allocation_id=allocation["id"], allocation_version=allocation["version"],
                                    allocation_source_run_id=allocation.get("source_run_id"))
                result = await delegate("quant", {
                    "run_id": operation_id, "user_id": user_id,
                    "operation_id": f"{operation_id}:quant:{scope['state']}",
                    "profile": scope["profile"], "holdings": snapshot["holdings"],
                    "snapshot_id": market["snapshot_id"], "weights": scope["weights"],
                    "metadata": metadata,
                }, emit)
                produced = result["artifacts"]
                if not isinstance(produced, list) or any(a.get("run_id") != operation_id for a in produced):
                    raise ValueError("Invalid analysis result.")
                artifacts.extend(produced)
    except Exception:
        await asyncio.to_thread(store.record_analysis_window_attempt, user_id, snapshot, window, events, "failed")
        raise AnalysisWindowUnavailable("Analysis could not be updated. Try again.") from None
    try:
        await asyncio.to_thread(store.publish_analysis_window, user_id, snapshot, window, artifacts, events)
    except ValueError as exc:
        stale = str(exc).startswith("Workspace changed")
        await asyncio.to_thread(store.record_analysis_window_attempt, user_id, snapshot, window, events,
                                "discarded" if stale else "failed")
        if stale:
            raise
        raise AnalysisWindowUnavailable("Analysis could not be updated. Try again.") from None
    return await asyncio.to_thread(store.dashboard, user_id)
