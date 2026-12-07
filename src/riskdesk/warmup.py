"""Initialize demo charts using real market tools and Quant; no model or chat replay."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from uuid import uuid4

from riskdesk import store
from riskdesk.agent_client import call_mcp, delegate
from riskdesk.analysis_window import window_dates
from riskdesk.config import settings
from riskdesk.worker import invested_weights


async def initialize_demo() -> dict:
    user_id = settings.demo_user_id
    portfolio = await asyncio.to_thread(store.get_user_portfolio, user_id)
    run_id = f"initialization-{uuid4()}"

    async def record(kind: str, body: dict) -> None:
        # This command is initialization, not a conversational AI run.
        print(
            json.dumps({"operation": "demo_initialization", "event": kind, **body}, ensure_ascii=True),
            flush=True,
        )

    symbols = sorted({h["symbol"] for h in portfolio["holdings"] if h["quantity"] > 0} | {"SPY"})
    window = portfolio.get("analysis_window", {"years": 3, "version": 0})
    start, end = window_dates(window["years"], datetime.now(timezone.utc).date())
    market = await call_mcp(
        "market_get_prices",
        {
            "symbols": symbols,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "refresh": True,
        },
        user_id,
        "initialization",
        record,
    )
    weights = invested_weights(portfolio["holdings"], market["latest_prices"])
    metadata = {
        "run_id": run_id,
        "revision": portfolio["revision"],
        "profile_version": portfolio["profile"]["version"],
        "portfolio_version": portfolio["portfolio_version"],
        "portfolio_state": "actual",
        "holdings_version": portfolio["holdings_version"],
        "analysis_weights": weights,
        "analysis_window": {**window, "start": start.isoformat(), "end": end.isoformat()},
    }
    result = await delegate(
        "quant",
        {
            "run_id": run_id,
            "user_id": user_id,
            "operation_id": run_id + ":quant",
            "profile": portfolio["profile"],
            "holdings": portfolio["holdings"],
            "snapshot_id": market["snapshot_id"],
            "weights": weights,
            "metadata": metadata,
        },
        record,
    )
    value = {
        "artifacts": result["artifacts"],
        "expected_profile_version": portfolio["profile"]["version"],
        "expected_holdings_version": portfolio["holdings_version"],
        "expected_revision": portfolio["revision"],
        "expected_analysis_window": window,
        "valuation": {
            "prices": market["latest_prices"],
            "prices_as_of": market.get("latest_prices_as_of", {}),
            "fetched_at": market.get("fetched_at"),
            "data_as_of": market["data_as_of"],
            "source": market["source"],
            "snapshot_id": market["snapshot_id"],
        },
    }
    await asyncio.to_thread(store.publish_demo_snapshot, user_id, value)
    return {
        "status": "ready",
        "snapshot_id": market["snapshot_id"],
        "data_as_of": market["data_as_of"],
        "artifacts": len(result["artifacts"]),
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(initialize_demo()), ensure_ascii=True))
