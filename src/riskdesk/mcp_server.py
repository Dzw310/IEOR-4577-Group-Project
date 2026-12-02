"""Private, real MCP Streamable HTTP data service."""

from __future__ import annotations

import asyncio

import uvicorn
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from starlette.routing import Route

from riskdesk.internal_auth import InternalTokenMiddleware
from riskdesk.providers import market_prices, market_research, snapshot_by_id


mcp = MCPServer("Portfolio data")


@mcp.tool()
async def market_get_prices(symbols: list[str], start: str, end: str, refresh: bool = False) -> dict:
    """Retrieve supported USD asset history with adjusted prices and source/cache provenance."""
    return await asyncio.to_thread(market_prices, symbols, start, end, refresh)


@mcp.tool()
async def market_get_research(symbols: list[str], refresh: bool = False) -> dict:
    """Retrieve dated Yahoo headlines and source links for supported assets."""
    return await asyncio.to_thread(market_research, symbols, refresh)


@mcp.tool()
async def market_read_snapshot(snapshot_id: str) -> dict:
    """Read an immutable public market snapshot without fetching newer observations."""
    return await asyncio.to_thread(snapshot_by_id, snapshot_id)


@mcp.tool()
async def portfolio_get_context(ctx: Context) -> dict:
    """Read the authenticated task owner's profile and actual holdings."""
    from riskdesk.store import get_user_portfolio

    request = ctx.request_context.request
    user_id = request.headers.get("x-user-id") if request else None
    if not user_id:
        raise ValueError("An authenticated task owner is required.")
    return await asyncio.to_thread(get_user_portfolio, user_id)


async def health(_request):
    return JSONResponse({"status": "ok", "service": "mcp", "protocol": "MCP"})


app = mcp.streamable_http_app(
    stateless_http=True,
    json_response=True,
    host="0.0.0.0",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["localhost:*", "127.0.0.1:*", "mcp:*", "mcp", "testserver"],
    ),
)
app.routes.insert(0, Route("/healthz", health))
app.add_middleware(InternalTokenMiddleware)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8200)
