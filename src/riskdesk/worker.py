"""Durable job consumer: LangGraph stages, real specialists, and streamed OpenAI output."""

from __future__ import annotations

import asyncio
import base64
import copy
import json
import logging
import math
import os
import socket
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from langgraph.errors import NodeCancelledError

from riskdesk import store
from riskdesk.agent_client import call_mcp, delegate
from riskdesk.analysis_window import window_dates
from riskdesk.agent_models import (
    ADVISOR_SYSTEM,
    FOLLOWUP_SYSTEM,
    PROMPT_VERSION,
    add_usage,
    analysis_history,
    analysis_references,
    allocation_context,
    allocation_scope,
    capacity_clarification,
    capacity_conflict,
    openai_client,
    percentage,
    profile_context,
    proposal_answer,
    proposal_rationale,
    retrieved_headlines,
    route_request,
    unresolved_questions,
)
from riskdesk.config import settings

log = logging.getLogger(__name__)


def research_symbols(run: dict) -> list[str]:
    from riskdesk.profiles import asset_catalog

    assets = asset_catalog()
    profile = run["profile"].get("summary", {})
    excluded = set(profile.get("exclusions", []))
    owned = [h["symbol"] for h in run.get("holdings", []) if h.get("quantity", 0) > 0]
    if run.get("intent") != "generate" and owned:
        return owned[:8]
    interests = set(profile.get("sectors", []))
    ranked = sorted(
        assets,
        key=lambda a: (a["asset_class"] != "stock", a["sector"] not in interests, a["symbol"] not in owned),
    )
    return [
        a["symbol"]
        for a in ranked
        if a["symbol"] not in excluded and (a["asset_class"] != "crypto" or profile.get("crypto_inclusion"))
    ][:8]


def invested_weights(holdings: list[dict], prices: dict) -> dict[str, float]:
    amounts = {}
    for holding in holdings:
        if holding["quantity"] <= 0:
            continue
        price = prices.get(holding["symbol"])
        if price is None:
            raise ValueError(f"Current valuation is unavailable for {holding['symbol']}.")
        amounts[holding["symbol"]] = holding["quantity"] * price
    total = sum(amounts.values())
    return {symbol: value / total for symbol, value in amounts.items()} if total else {}


class AnalysisState(TypedDict, total=False):
    research: dict
    plan: dict
    market: dict
    quant: dict
    result: dict


@asynccontextmanager
async def _checkpointer():
    if settings.database_url.startswith("postgresql"):
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        url = "postgresql://" + settings.database_url.split("://", 1)[1]
        async with AsyncPostgresSaver.from_conn_string(url) as saver:
            yield saver
    else:
        # SQLite is a local test option. Durable application stages still persist.
        yield None


async def execute_run(run: dict) -> dict:
    if not settings.openai_api_key:
        raise ValueError("OpenAI is not configured. Add the school API key to the server environment.")
    run = dict(run)
    run["_requested_intent"] = run.get("intent", "auto")
    run_id, lease = run["id"], run["lease_token"]
    checkpoint = dict(run.get("checkpoint") or {})
    checkpoint.setdefault("stages", {})
    checkpoint.setdefault("profile_version", run["profile"]["version"])
    checkpoint.setdefault("holdings_version", run["holdings_version"])

    async def emit(kind: str, body: dict) -> None:
        if await asyncio.to_thread(store.is_cancelled, run_id, lease):
            raise asyncio.CancelledError()
        await asyncio.to_thread(store.append_event, run_id, kind, body, lease)

    async def stage(name: str, action):
        if name in checkpoint["stages"]:
            return checkpoint["stages"][name]
        result = await action()
        checkpoint["stages"][name] = result
        await asyncio.to_thread(store.checkpoint_run, run_id, lease, checkpoint)
        return result

    if run.get("intent", "auto") == "auto":
        if settings.max_model_calls < 2:
            raise ValueError("The configured analysis budget is too small for routing and an answer.")
        routing = await stage("route", lambda: route_request(run, emit))
        run["intent"], run["_route_usage"] = routing["intent"], routing["usage"]
    available_models = settings.max_model_calls - run.get("_route_usage", {}).get("model_calls", 0)
    explaining = run.get("intent") == "explain"
    clarifying = run.get("intent") == "generate" and not run.get("profile", {}).get("complete")
    run["_capacity_clarification"] = (
        run.get("intent") == "generate"
        and run.get("profile", {}).get("complete")
        and capacity_conflict(run["profile"])
    )
    minimum_models, minimum_tools = (
        (0, 0)
        if run["_capacity_clarification"]
        else (1, 0)
        if explaining
        else (3, 1)
        if clarifying
        else (6, 5)
    )
    if available_models < minimum_models or settings.max_tool_calls < minimum_tools:
        raise ValueError(
            "The configured analysis budget is too small for the required specialist and data steps."
        )
    planner_models = 2 if clarifying else min(4, available_models - 3)
    research_models = 2
    planner_tools = 1 if clarifying else max(2, min(3, (settings.max_tool_calls - 2) // 2))
    research_tools = max(1, min(3, settings.max_tool_calls - planner_tools - 2))

    def envelope(role: str, **kwargs) -> dict:
        return {
            "run_id": run_id,
            "user_id": run["user_id"],
            "operation_id": f"{run_id}:{role}:{run['revision']}",
            "question": run["question"],
            "intent": run.get("intent", "review"),
            "profile": run["profile"],
            "holdings": run["holdings"],
            "holdings_version": run["holdings_version"],
            "portfolio_version": run["portfolio_version"],
            "revision": run["revision"],
            "target": allocation_context(run.get("target")),
            "proposal": allocation_context(run.get("proposal")),
            "history": analysis_history(run.get("history", []), run.get("intent", "review")),
            "context_refs": analysis_references(run.get("context_refs", [])),
            "model_budget": research_models if role == "research" else planner_models,
            "tool_budget": research_tools if role == "research" else planner_tools,
            **kwargs,
        }

    async def research(_state: AnalysisState) -> dict:
        symbols = research_symbols(run)
        if not symbols:
            return {
                "research": {
                    "summary": "No supported holdings or candidate assets are available.",
                    "evidence": [],
                    "usage": {},
                }
            }
        return {
            "research": await stage(
                "research", lambda: delegate("research", envelope("research", symbols=symbols), emit)
            )
        }

    async def plan(_state: AnalysisState) -> dict:
        return {
            "plan": await stage(
                "plan",
                lambda: delegate("planner", envelope("planner"), emit),
            )
        }

    async def market(state: AnalysisState) -> dict:
        proposal = state["plan"].get("proposal")
        selected = set((proposal or {}).get("weights", {})) | {
            h["symbol"] for h in run["holdings"] if h["quantity"] > 0
        }
        if not selected:
            return {"market": {}}
        selected.add("SPY")
        first, last = window_dates(
            run.get("analysis_window", {}).get("years", 3), datetime.now(timezone.utc).date()
        )
        result = await stage(
            "market",
            lambda: call_mcp(
                "market_get_prices",
                {
                    "symbols": sorted(selected),
                    "start": first.isoformat(),
                    "end": last.isoformat(),
                    "refresh": False,
                },
                run["user_id"],
                "coordinator",
                emit,
            ),
        )
        checkpoint["market_snapshot_id"] = result["snapshot_id"]
        await asyncio.to_thread(store.checkpoint_run, run_id, lease, checkpoint)
        return {"market": result}

    async def quant(state: AnalysisState) -> dict:
        if not state["market"]:
            return {
                "quant": {
                    "artifacts": [],
                    "metrics": {},
                    "warnings": ["No invested holdings or validated proposal is available."],
                }
            }
        proposal = state["plan"].get("proposal")
        weights = (
            proposal["weights"]
            if proposal
            else invested_weights(run["holdings"], state["market"]["latest_prices"])
        )
        if not weights:
            return {
                "quant": {
                    "artifacts": [],
                    "metrics": {},
                    "warnings": ["The portfolio has no invested assets."],
                }
            }
        window = run.get("analysis_window", {"years": 3, "version": 0})
        first, last = window_dates(window["years"], datetime.now(timezone.utc).date())
        coverage = state["market"].get("coverage") or {}
        metadata = {
            "run_id": run_id,
            "revision": run["revision"],
            "profile_version": run["profile"]["version"],
            "portfolio_version": run["portfolio_version"] + (1 if proposal else 0),
            "portfolio_state": "proposal" if proposal else "actual",
            "holdings_version": run["holdings_version"],
            "analysis_weights": weights,
            "analysis_window": {
                **window,
                "start": coverage.get("requested_start", first.isoformat()),
                "end": coverage.get("requested_end", last.isoformat()),
            },
        }
        result = await stage(
            "quant",
            lambda: delegate(
                "quant",
                envelope(
                    "quant", snapshot_id=state["market"]["snapshot_id"], weights=weights, metadata=metadata
                ),
                emit,
            ),
        )
        return {"quant": result}

    async def respond(state: AnalysisState) -> dict:
        return {"result": await _respond(run, state, emit)}

    graph = StateGraph(AnalysisState)
    graph.add_node("research", research)
    graph.add_node("plan", plan)
    graph.add_node("market", market)
    graph.add_node("quant", quant)
    graph.add_node("respond", respond)
    if explaining or run["_capacity_clarification"]:
        graph.add_edge(START, "respond")
    elif clarifying:
        graph.add_edge(START, "plan")
        graph.add_edge("plan", "respond")
    else:
        graph.add_edge(START, "research")
        graph.add_edge("research", "plan")
        graph.add_conditional_edges(
            "plan", lambda state: "respond" if state["plan"].get("capacity_blocked") else "market"
        )
        graph.add_edge("market", "quant")
        graph.add_edge("quant", "respond")
    graph.add_edge("respond", END)
    async with _checkpointer() as saver:
        try:
            result = await graph.compile(checkpointer=saver).ainvoke(
                {}, {"configurable": {"thread_id": f"{run['user_id']}:{run_id}:{run['revision']}"}}
            )
        except NodeCancelledError as exc:
            # LangGraph wraps a node's explicit cancellation; preserve the job's
            # cancellation semantics instead of reporting an analysis failure.
            raise asyncio.CancelledError() from exc
    return result["result"]


def artifact_context(artifact: dict) -> dict:
    """Expose exact analytical periods without sending every chart point twice."""
    result = {
        key: artifact.get(key)
        for key in (
            "id",
            "title",
            "method",
            "portfolio_state",
            "analysis_kind",
            "data_as_of",
            "currency",
            "unit",
            "snapshot_id",
            "source",
            "status",
        )
    }
    data = artifact.get("data", {})
    dates = data.get("dates", [])
    historical_count = min(len(dates), max(0, int(data.get("historical_count", len(dates)))))
    if historical_count:
        result["historical_period"] = {"start": dates[0], "end": dates[historical_count - 1]}
    if historical_count < len(dates):
        result["scenario_period"] = {"start": dates[historical_count], "end": dates[-1]}
    return result


def holding_weight_bases(holdings: list[dict], cash) -> dict:
    """Name both denominators explicitly; incomplete valuation is never treated as zero."""
    values = [holding.get("value") for holding in holdings]
    complete = all(type(value) in (int, float) and math.isfinite(value) and value >= 0 for value in values)
    invested = sum(values) if complete else None
    account = invested + cash if complete and type(cash) in (int, float) and math.isfinite(cash) else None
    for holding in holdings:
        account_weight = holding["value"] / account if account and account > 0 else None
        holding.update(
            weight=account_weight,
            account_weight=account_weight,
            weight_basis="total_account_value_including_cash",
            invested_weight=holding["value"] / invested if invested and invested > 0 else None,
            invested_weight_basis="invested_assets_excluding_cash",
        )
    return {
        "account_value_including_cash": account,
        "invested_value_excluding_cash": invested,
        "cash_account_weight": cash / account if account and account > 0 else None,
    }


def holding_policy_checks(holdings: list[dict], profile: dict) -> dict:
    """Compare each saved limit on its actual basis, not on a model-inferred grouping."""
    from riskdesk.profiles import asset_catalog

    policy = profile.get("summary", {})
    catalog = {asset["symbol"]: asset for asset in asset_catalog()}
    evaluated = bool(holdings) and all(
        type(holding.get("invested_weight")) in (int, float) and math.isfinite(holding["invested_weight"])
        for holding in holdings
    )
    asset_cap = float(policy.get("max_asset_weight") or 0.25)
    rows = [
        {
            "symbol": holding["symbol"],
            "invested_weight": holding.get("invested_weight"),
            "single_asset_cap": asset_cap,
            "exceeds_single_asset_cap": holding["invested_weight"] > asset_cap + 1e-8 if evaluated else None,
        }
        for holding in holdings
    ]
    crypto_holdings = [
        holding for holding in holdings if catalog.get(holding["symbol"], {}).get("asset_class") == "crypto"
    ]
    crypto_weight = sum(holding["invested_weight"] for holding in crypto_holdings) if evaluated else None
    crypto_cap = float(policy.get("max_crypto_weight") or 0)
    return {
        "basis": "invested_assets_excluding_cash",
        "status": "evaluated" if evaluated else "valuation_unavailable",
        "single_asset": rows,
        "single_asset_violations": [row["symbol"] for row in rows if row["exceeds_single_asset_cap"]]
        if evaluated
        else None,
        "crypto": {
            "invested_weight": crypto_weight,
            "aggregate_cap": crypto_cap,
            "opted_in": policy.get("crypto_inclusion") is True,
            "exceeds_aggregate_cap": crypto_weight > crypto_cap + 1e-8 if evaluated else None,
        },
        "sector_policy": {"interests": policy.get("sectors", []), "allocation_limits": None},
    }


def target_weight_comparison(holdings: list[dict], target: dict | None) -> list[dict] | None:
    """Align both sides to the invested sleeve before calculating change direction."""
    if (
        not target
        or not holdings
        or any(
            type(holding.get("invested_weight")) not in (int, float)
            or not math.isfinite(holding["invested_weight"])
            for holding in holdings
        )
    ):
        return None
    actual = {holding["symbol"]: holding["invested_weight"] for holding in holdings}
    weights = target["weights"]
    rows = []
    for symbol in sorted(set(actual) | set(weights)):
        observed, desired = actual.get(symbol, 0), weights.get(symbol, 0)
        delta = desired - observed
        rows.append(
            {
                "symbol": symbol,
                "actual_invested_weight": observed,
                "target_weight": desired,
                "delta_percentage_points": delta * 100,
                "direction": "unchanged" if abs(delta) <= 1e-8 else "increase" if delta > 0 else "decrease",
            }
        )
    return rows


def standard_review_artifact(run: dict, quant: dict) -> dict | None:
    """The explicit Review action is a factual report; chat/selected context stays conversational."""
    if (
        run.get("_requested_intent", run.get("intent")) != "review"
        or run.get("context_refs")
        or run.get("attachments")
    ):
        return None
    metrics = quant.get("metrics", {})
    if not all(
        type(metrics.get(key)) in (int, float) and math.isfinite(metrics[key])
        for key in ("total_return", "annualized_volatility", "max_drawdown")
    ):
        return None
    return next(
        (
            artifact
            for artifact in quant.get("artifacts", [])
            if artifact.get("analysis_kind") == "backtest"
            and artifact.get("portfolio_state") == "actual"
            and artifact.get("data", {}).get("dates")
        ),
        None,
    )


def validated_review_answer(confirmed: dict, quant: dict, historical: dict) -> str:
    """Present current validated facts, without an LLM rewriting their financial meaning."""
    holdings, target = confirmed["holdings"], confirmed.get("target")
    comparisons = confirmed["target_comparison"]
    rows = ["**Invested allocation · cash excluded**", ""]
    if comparisons is not None:
        rows += ["| Asset | Actual | Accepted target | Δ pp |", "|---|---:|---:|---:|"]
        for item in comparisons:
            difference = item["delta_percentage_points"]
            delta = "0.00" if item["direction"] == "unchanged" else f"{difference:+.2f}"
            rows.append(
                f"| {item['symbol']} | {item['actual_invested_weight']:.2%} | "
                f"{item['target_weight']:.2%} | {delta} |"
            )
        rows += [
            "",
            "Δ is target minus actual, in percentage points; alignment only, not trade instructions.",
        ]
    else:
        rows += ["| Asset | Invested weight |", "|---|---:|"]
        rows += [f"| {h['symbol']} | {h['invested_weight']:.2%} |" for h in holdings]
        if not target:
            rows += ["", "No accepted target is set."]

    checks = confirmed["policy_checks"]
    breaches = [item for item in checks["single_asset"] if item["exceeds_single_asset_cap"]]
    if breaches:
        limit_text = "; ".join(
            f"{item['symbol']} {item['invested_weight']:.2%} > {percentage(item['single_asset_cap'])} cap"
            for item in breaches
        )
        rows += ["", f"Single-asset limit exceeded: {limit_text}."]
    else:
        rows += ["", "Each direct position is within its saved single-asset cap."]
    crypto = checks["crypto"]
    crypto_relation = "above" if crypto["exceeds_aggregate_cap"] else "within"
    rows.append(
        f"Spot crypto: {crypto['invested_weight']:.2%}, {crypto_relation} the "
        f"{percentage(crypto['aggregate_cap'])} aggregate cap; consent {'on' if crypto['opted_in'] else 'off'}."
    )
    policy = confirmed["profile"]["summary"]
    direct_exclusions = sorted(
        h["symbol"]
        for h in holdings
        if h["invested_weight"] > 0 and h["symbol"] in policy.get("exclusions", [])
    )
    rows.append("Direct excluded positions: " + (", ".join(direct_exclusions) or "none") + ".")
    allowed_crypto = policy.get("crypto_assets")
    catalog = {asset["symbol"]: asset for asset in confirmed["asset_catalog"]}
    if allowed_crypto is not None:
        outside_crypto = sorted(
            h["symbol"]
            for h in holdings
            if h["invested_weight"] > 0
            and catalog[h["symbol"]]["asset_class"] == "crypto"
            and h["symbol"] not in allowed_crypto
        )
        if outside_crypto:
            rows.append("Outside the confirmed crypto list: " + ", ".join(outside_crypto) + ".")
    scope = allocation_scope({h["symbol"]: h["invested_weight"] for h in holdings}, {"summary": policy})
    if scope:
        rows.append(scope)
    cash_weight = confirmed["valuation_bases"]["cash_account_weight"]
    rows += ["", f"Account cash: ${confirmed['cash']:,.2f} ({cash_weight:.2%} of total account value)."]

    dates = historical["data"]["dates"]
    metrics = quant["metrics"]
    rows += [
        "",
        f"**Hypothetical backtest · {dates[0]} to {dates[-1]}**",
        "Invested assets excluding cash; fixed weights rebalanced daily, adjusted prices, no fees or taxes. Not account profit.",
        f"Return {metrics['total_return']:+.1%} · annualized volatility {metrics['annualized_volatility']:.1%} "
        f"· maximum drawdown {metrics['max_drawdown']:.1%}.",
    ]
    notes = [note for note in quant.get("warnings", []) if not note.startswith("Current holdings:")]
    if notes:
        rows += ["", " ".join(notes)]
    return "\n".join(rows)


async def _respond(run: dict, state: AnalysisState, emit) -> dict:
    from riskdesk.profiles import asset_catalog

    quant = state.get("quant", {})
    plan = state.get("plan", {})
    research = state.get("research", {})
    market = state.get("market", {})
    usage: dict = dict(run.get("_route_usage", {}))
    for role in (research, plan):
        for key, value in role.get("usage", {}).items():
            usage[key] = usage.get(key, 0) + value
    if run.get("_capacity_clarification") or plan.get("capacity_blocked"):
        usage.setdefault("model_calls", 0)
        answer = capacity_clarification(run["profile"])
        await emit("text_delta", {"delta": answer, "source": "profile_clarification"})
        return {
            "content": answer,
            "artifacts": [],
            "usage": usage,
            "prompt_version": PROMPT_VERSION,
            "intent": run.get("intent", "review"),
        }
    holdings = copy.deepcopy(run["holdings"])
    if market:
        for holding in holdings:
            price = market.get("latest_prices", {}).get(holding["symbol"])
            holding.update(
                price=price,
                value=price * holding["quantity"] if price is not None else None,
                source=market["source"],
                data_as_of=market.get("latest_prices_as_of", {}).get(holding["symbol"], market["data_as_of"]),
            )
    valuation_bases = holding_weight_bases(holdings, run.get("cash", 0))
    confirmed = {
        "profile": profile_context(run["profile"]),
        "holdings": holdings,
        "cash": run.get("cash"),
        "target": allocation_context(run.get("target")),
        "proposal": allocation_context(run.get("proposal")),
        "profile_complete": run["profile"].get("complete", False),
        "asset_catalog": asset_catalog(),
        "valuation_bases": valuation_bases,
        "policy_checks": holding_policy_checks(holdings, run["profile"]),
        "target_comparison": target_weight_comparison(holdings, run.get("target")),
        "target_comparison_basis": "invested_assets_excluding_cash",
    }
    context = {
        "question": run["question"],
        "intent": run.get("intent", "review"),
        "unresolved_questions": unresolved_questions(run["profile"]),
        "references": analysis_references(run.get("context_refs", [])),
        "planner_outcome": {
            "draft_validated": bool(plan.get("proposal")),
            "limited": plan.get("limited", False),
            "capacity_blocked": plan.get("capacity_blocked", False),
        },
        "planner_limited": plan.get("limited", False),
        "proposal_validated_this_run": bool(plan.get("proposal")),
        "proposed_weights": (plan.get("proposal") or {}).get("weights"),
        "news_coverage": {
            "selected_headlines_appended_by_server": len(research.get("selected_evidence", [])),
            "retrieved_item_count": len(research.get("evidence", [])),
            "retrievals": [
                {key: item.get(key) for key in ("data_as_of", "delivery_source", "coverage")}
                for item in research.get("retrievals", [])
            ],
        },
        "metrics": quant.get("metrics"),
        "metrics_scope": "invested_assets_excluding_cash" if quant.get("metrics") else None,
        "warnings": quant.get("warnings", []),
        "market_source": market.get("source"),
        "market_data_as_of": market.get("data_as_of"),
        "delivery_source": market.get("delivery_source"),
        "artifact_methods": [artifact_context(a) for a in quant.get("artifacts", [])],
        "completed_stages": sorted(key for key in ("research", "plan", "market", "quant") if key in state),
    }
    # Authorized chart references retain exact data until an artifact lookup tool
    # exists. Never truncate JSON or silently replace selected numbers with samples.
    user_content: list[dict] = [
        {"type": "text", "text": json.dumps(context, sort_keys=True, ensure_ascii=True, allow_nan=False)}
    ]
    attachments = run.get("attachments", [])
    if len(attachments) > 4:
        raise ValueError("At most four image attachments can be analyzed together.")
    for attachment in attachments:
        if "remote_url" in attachment:
            from riskdesk.content import is_public_image_url

            url = attachment["remote_url"]
            if not is_public_image_url(url):
                raise ValueError("The referenced remote image URL is not allowed.")
            # Ownership is checked when resolving the message reference. OpenAI
            # receives the exact public URL; this worker never fetches that URL.
            user_content.append({"type": "image_url", "image_url": {"url": url}})
            continue
        path = Path(attachment["path"]).resolve()
        allowed_root = Path(settings.data_dir).resolve()
        if (
            not path.is_relative_to(allowed_root)
            or not path.is_file()
            or path.stat().st_size > 8 * 1024 * 1024
        ):
            raise ValueError("The referenced image is unavailable.")
        encoded = base64.b64encode(await asyncio.to_thread(path.read_bytes)).decode()
        user_content.append(
            {"type": "image_url", "image_url": {"url": f"data:{attachment['mime_type']};base64,{encoded}"}}
        )
    messages = [
        {
            "role": "system",
            "content": ADVISOR_SYSTEM,
        }
    ]
    messages.append(
        {
            "role": "user",
            "content": json.dumps(
                {"confirmed_account": confirmed}, sort_keys=True, ensure_ascii=True, allow_nan=False
            ),
        }
    )
    messages.extend(analysis_history(run.get("history", []), run.get("intent", "review")))
    messages.append({"role": "user", "content": user_content})
    content = ""
    presentation = None
    async with openai_client() as client:
        if plan.get("proposal"):
            # The Planner already applied the requested change. Never ask another
            # model to restate/reapply arithmetic or invent an acceptance action.
            content = proposal_answer(plan["proposal"]["weights"], run["profile"])
            if attachments:
                content += "\n\nAttached images were not used to select these weights."
            await emit("text_delta", {"delta": content, "source": "validated_proposal"})
            presentation = "validated_proposal"
        elif (
            (historical := standard_review_artifact(run, quant))
            and confirmed["policy_checks"]["status"] == "evaluated"
            and valuation_bases["cash_account_weight"] is not None
        ):
            content = validated_review_answer(confirmed, quant, historical)
            await emit("text_delta", {"delta": content, "source": "validated_review"})
            presentation = "validated_review"
        else:
            stream = await client.chat.completions.create(
                model=settings.openai_model,
                messages=messages,
                stream=True,
                stream_options={"include_usage": True},
                max_completion_tokens=1800,
            )
            stream_usage = None
            async for chunk in stream:
                if chunk.usage:
                    stream_usage = chunk.usage
                if chunk.choices:
                    delta = chunk.choices[0].delta.content
                    if delta:
                        content += delta
                        await emit("text_delta", {"delta": delta})
            add_usage(usage, stream_usage)
        if not content.strip():
            raise ValueError("OpenAI returned no answer. Please retry.")
        suggestion = None
        try:
            if usage.get("model_calls", 0) >= settings.max_model_calls:
                raise ValueError("Optional follow-up omitted at the model-call budget.")
            response = await client.chat.completions.create(
                model=settings.openai_model,
                messages=[
                    {
                        "role": "system",
                        "content": FOLLOWUP_SYSTEM,
                    },
                    {"role": "user", "content": content[:5000]},
                ],
                max_completion_tokens=60,
            )
            add_usage(usage, response.usage)
            candidate = (response.choices[0].message.content or "").strip()
            if len(candidate) <= 100 and candidate.endswith("?") and "\n" not in candidate:
                suggestion = candidate
        except Exception:
            # A failed optional suggestion does not replace a successful real answer.
            pass
    # Source excerpts bypass financial paraphrasing. They are streamed and stored
    # verbatim from selected records, not used as a company-merit allocation thesis.
    if research.get("retrievals") or research.get("selected_evidence"):
        sources = retrieved_headlines(research)
        content += sources
        await emit("text_delta", {"delta": sources})
    proposal = plan.get("proposal")
    result = {
        "content": content,
        "artifacts": quant.get("artifacts", []),
        "usage": usage,
        "prompt_version": PROMPT_VERSION,
        "intent": run.get("intent", "review"),
    }
    if presentation:
        result["presentation"] = presentation
    if proposal:
        result["proposal"] = {
            **proposal,
            "rationale": proposal_rationale(proposal["weights"], run["profile"]),
            "profile_version": run["profile"]["version"],
            "holdings_version": run["holdings_version"],
        }
    if market:
        result["valuation"] = {
            "prices": market.get("latest_prices", {}),
            "prices_as_of": market.get("latest_prices_as_of", {}),
            "fetched_at": market.get("fetched_at"),
            "data_as_of": market["data_as_of"],
            "source": market["source"],
            "snapshot_id": market["snapshot_id"],
        }
    if suggestion:
        result["suggestion"] = suggestion
    return result


async def _watch_lease(run: dict, task: asyncio.Task) -> None:
    while not task.done():
        await asyncio.sleep(10)
        if not await asyncio.to_thread(store.heartbeat, run["id"], run["lease_token"]):
            task.cancel()
            return


async def process_run(run: dict) -> None:
    execution = asyncio.create_task(execute_run(run))
    watcher = asyncio.create_task(_watch_lease(run, execution))
    try:
        result = await execution
        await asyncio.to_thread(store.complete_run, run["id"], run["lease_token"], result)
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        error = (
            str(exc)[:450]
            if isinstance(exc, ValueError)
            else "Analysis could not complete. Check model credentials and data service availability, then retry."
        )
        log.warning("Analysis %s failed (%s)", run["id"], type(exc).__name__)
        try:
            await asyncio.to_thread(store.fail_run, run["id"], run["lease_token"], error)
        except Exception:
            log.info("Analysis %s no longer has an active lease", run["id"])
    finally:
        watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)


async def main() -> None:
    worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid4()}"
    while True:
        try:
            run = await asyncio.to_thread(store.claim_run, worker_id)
            if run:
                await process_run(run)
            else:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("Worker storage unavailable; retrying shortly.")
            await asyncio.sleep(3)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
