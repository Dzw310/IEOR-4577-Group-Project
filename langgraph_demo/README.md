# Portfolio Risk Desk · LangGraph prototype

This prototype extends the IEOR 4011 Risk Desk with an allocation comparison and a coordinator that sends analysis tasks to two independent services. It runs separately from the original Langflow project. It uses common risk definitions from that project and the bundled course price dataset.

## Run locally

Use Python 3.11 or 3.12. Clone this repository and run the commands from its `langgraph_demo/` directory. The demo reads the existing course dataset at `workspace/a4/a4_prices.csv` in the repository root.

Mac and Linux:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python launch.py
```

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe launch.py
```

Open http://127.0.0.1:8505. Keep the terminal open while using the dashboard. Ctrl+C stops all three local processes. The dashboard uses port 8505, Risk Analyst 8761 and News Analyst 8762.

Choose **Course CSV** and click **Run comparison**. The default example reallocates 15 percentage points from NVDA to SPY. The risk calculation, A2A calls and MCP call still execute in this mode. External news and model interpretation are skipped. The course dataset ends November 17, 2026.

## Enable external sources

Copy `.env.example` to `.env`, enter your own keys and restart the launcher. Select **Yahoo Finance**. Yahoo supplies its latest available daily adjusted history for the dates you request, which can lag current quotes. The dashboard displays the actual shared data window. Tavily searches recent news about the two assets that contribute most to current portfolio variance. An OpenAI key enables an optional explanation of calculated metrics and retrieved excerpts. The question, aggregates and excerpts are sent to that model. The two keys operate independently. Keep `.env` out of shared archives. Check the provider's data-use permissions before distributing external price or news data.

The form controls dates, allocations and benchmark. The question guides the explanation. Portfolio metrics use daily fixed-weight rebalancing over overlapping trading dates, 252 trading days per year and a zero risk-free rate. Risk contributions are shares of portfolio variance. News relevance is contextual and the model receives no order execution tools.

## Where to work

- `market.py` exposes adjusted_prices over MCP stdio. The analyst launches it as a separate process using the MCP SDK.
- `analysts.py` exposes two independent HTTP services. Both publish Agent Cards and handle the synchronous A2A 0.3 JSON-RPC message/send flow with structured parts. This prototype implements that subset, with local-only listeners and without streaming or task storage. Risk Analyst uses MCP and Python calculations. News Analyst uses Tavily.
- `workflow.py` builds the LangGraph coordinator. It discovers each specialist via its Agent Card, delegates risk analysis and then uses the result to choose which assets News Analyst should research. It records actual A2A response status and elapsed time.
- `app.py` displays comparisons, growth curves, risk contributions, source links and call records.
- `launch.py` starts and stops the local processes. Use the original project's separate package for its legacy Langflow UI.

References: [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api), [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [A2A 0.3 specification](https://a2a-protocol.org/v0.3.0/specification/), [Tavily Search](https://docs.tavily.com/api-reference/endpoint/search).
