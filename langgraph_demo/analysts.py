"""Specialist services. Run one ASGI process per analyst."""
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

import anyio
import httpx
import pandas as pd
from fastapi import FastAPI, Request
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent


def weights(raw):
    values = pd.Series(raw, dtype=float)
    if values.empty or not (values.ge(0) & values.lt(float("inf"))).all() or values.sum() <= 0:
        raise ValueError("Weights must be finite and nonnegative, with at least one positive weight.")
    values = values[values > 0]
    return values / values.sum()


async def risk(task):
    current = weights(task["current"])
    proposed = weights(task["proposed"])
    benchmark = task["benchmark"]
    symbols = list(dict.fromkeys([*current.index, *proposed.index, benchmark]))
    command = StdioServerParameters(command=sys.executable, args=[str(ROOT / "market.py")])
    with anyio.fail_after(40):
        async with stdio_client(command) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                result = await session.call_tool("adjusted_prices", arguments={
                    "symbols": symbols, "start": task["start"], "end": task["end"], "source": task["source"],
                })
    if result.isError:
        raise ValueError(result.content[0].text)
    data = result.structuredContent or json.loads(result.content[0].text)
    returns = pd.DataFrame(data["prices"]).pct_change().iloc[1:]
    benchmark_returns = returns[benchmark]

    def calculate(allocation):
        daily = returns[allocation.index].mul(allocation).sum(axis=1)
        growth = pd.concat([pd.Series([1.0]), (1 + daily).cumprod()], ignore_index=True)
        volatility = float(daily.std() * 252 ** 0.5)
        variance = daily.var()
        contributions = {
            symbol: float(weight * returns[symbol].cov(daily) / variance)
            for symbol, weight in allocation.items()
        } if variance > 0 else {}
        benchmark_variance = benchmark_returns.var()
        return {
            "weights": allocation.to_dict(), "growth": growth.tolist(),
            "return": float(growth.iloc[-1] - 1), "volatility": volatility,
            "drawdown": float((growth / growth.cummax() - 1).min()),
            "sharpe": float(daily.mean() * 252 / volatility) if volatility > 0 else None,
            "beta": float(daily.cov(benchmark_returns) / benchmark_variance) if benchmark_variance > 0 else None,
            "contributions": contributions,
        }

    return {"dates": data["dates"], "source": data["source"], "benchmark": benchmark,
            "current": calculate(current), "proposed": calculate(proposed), "tool": "MCP adjusted_prices"}


async def news(task):
    tickers = task["tickers"][:3]
    if task["source"] == "course":
        return {"items": [], "status": "Offline mode skips news search.", "tickers": tickers}
    key = os.getenv("TAVILY_API_KEY")
    if not key:
        return {"items": [], "status": "Set TAVILY_API_KEY to enable news.", "tickers": tickers}
    items = []
    seen = set()
    async with httpx.AsyncClient(timeout=12) as client:
        for ticker in tickers:
            response = await client.post("https://api.tavily.com/search",
                headers={"Authorization": f"Bearer {key}"},
                json={"query": f"{ticker} US financial company recent earnings business news",
                      "topic": "news", "days": 14, "max_results": 3})
            response.raise_for_status()
            for item in response.json().get("results", []):
                url = item.get("url", "")
                if url.startswith(("https://", "http://")) and url not in seen:
                    seen.add(url)
                    items.append({"ticker": ticker, "title": item["title"], "url": url,
                                  "published": item.get("published_date"),
                                  "excerpt": (item.get("content") or "")[:450]})
    return {"items": items, "status": "Tavily search completed.", "tickers": tickers}


def service(name, port, handler):
    app = FastAPI()
    description = f"{name} specialist for portfolio research."
    url = os.getenv(f"{name.upper()}_URL", f"http://127.0.0.1:{port}").rstrip("/")

    @app.get("/.well-known/agent-card.json")
    async def card():
        return {
            "name": f"{name.title()} Analyst", "description": description, "url": url,
            "version": "0.1.0", "protocolVersion": "0.3.0", "preferredTransport": "JSONRPC",
            "capabilities": {"streaming": False}, "defaultInputModes": ["application/json"],
            "defaultOutputModes": ["application/json"],
            "skills": [{"id": name, "name": name.title(), "description": description,
                        "tags": ["portfolio", name]}],
        }

    @app.post("/")
    async def send(request: Request):
        rpc_id = None
        try:
            payload = await request.json()
            rpc_id = payload.get("id")
            if payload.get("jsonrpc") != "2.0":
                return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32600, "message": "Invalid request."}}
            if payload.get("method") != "message/send":
                return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32601, "message": "Unsupported method."}}
            message = payload["params"]["message"]
            part = message["parts"][0]
            if message["role"] != "user" or part["kind"] != "data":
                raise ValueError("Expected a user message with structured data.")
            outcome = await handler(part["data"])
            reply = {"kind": "message", "role": "agent", "messageId": str(uuid4()),
                     "parts": [{"kind": "data", "data": outcome}]}
            return {"jsonrpc": "2.0", "id": rpc_id, "result": reply}
        except (KeyError, ValueError, TypeError, IndexError, AttributeError) as error:
            detail = str(error)[:450]
        except httpx.HTTPStatusError as error:
            detail = f"Upstream provider returned HTTP {error.response.status_code}."
        except Exception:
            detail = "Specialist execution failed. Check local services and upstream availability."
        return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32000, "message": detail}}

    return app


risk_app = service("risk", 8761, risk)
news_app = service("news", 8762, news)
