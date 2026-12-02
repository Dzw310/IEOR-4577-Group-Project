"""MCP server for daily adjusted closing prices."""
from datetime import date
from pathlib import Path
import re

import pandas as pd
from mcp.server.fastmcp import FastMCP

server = FastMCP("Risk Desk Market Data")


@server.tool()
def adjusted_prices(symbols: list[str], start: str, end: str, source: str) -> dict:
    """Return adjusted closes over an inclusive ISO date range."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if not 1 <= len(symbols) <= 12 or any(not re.fullmatch(r"[A-Z0-9^][A-Z0-9.^=\-]{0,14}", s) for s in symbols):
        raise ValueError("Provide up to 12 valid ticker symbols.")
    if not 0 < (last - first).days <= 4000:
        raise ValueError("Choose a window between 1 and 4,000 calendar days.")
    if source == "course":
        prices = pd.read_csv(Path(__file__).resolve().parents[1] / "workspace/a4/a4_prices.csv", index_col="date", parse_dates=True)
        if set(symbols) - set(prices):
            raise ValueError("Course CSV supports NVDA, AMD, INTC, AAPL, MSFT and SPY.")
        prices = prices.loc[start:end, symbols]
    elif source == "yahoo":
        import yfinance as yf

        exclusive_end = (pd.Timestamp(end) + pd.Timedelta(days=1)).date().isoformat()
        raw = yf.download(symbols, start=start, end=exclusive_end, auto_adjust=True,
                          progress=False, threads=False, timeout=12)
        prices = raw["Close"].reindex(columns=symbols)
    else:
        raise ValueError("Choose course or yahoo.")
    prices = prices.where(prices.gt(0) & prices.lt(float("inf"))).dropna().sort_index()
    if len(prices) < 3:
        raise ValueError("Insufficient aligned prices for the requested tickers and date range.")
    return {
        "source": source,
        "dates": prices.index.strftime("%Y-%m-%d").tolist(),
        "prices": prices.to_dict(orient="list"),
    }


if __name__ == "__main__":
    server.run(transport="stdio")
