# 4011 Risk Desk — Complete Team Demo

The LangGraph extension runs from [langgraph_demo/](langgraph_demo/README.md). It adds portfolio comparison, two local A2A analysts, and an MCP market-data tool.

## 1. View the demo — no installation or API key
Extract this ZIP and double-click **OPEN_DEMO.html** in Safari, Chrome or Edge. You can switch historical windows and see portfolio return, volatility, Sharpe, maximum drawdown, beta, growth/drawdown charts and risk contributions. Default portfolio: NVDA 35%, MSFT 25%, AAPL 20%, SPY 20%.

This is an offline demonstration, not live AI chat. Figures are precomputed using the original dashboard functions and the **course-provided CSV**, 2016-01-04 through 2026-11-17. It is not a live data feed, and source accuracy was not independently verified. Original screenshots are included as historical examples, not fresh agent outputs.

## 2. Run the editable dashboard locally
Requires Python 3.11; no model/API key needed for dashboard charts.
Mac: double-click **START_MAC.command**. It prefers the project's `.venv`, then recognizes the existing `/opt/anaconda3/envs/eventlens/bin/python` environment or `python3.11` on PATH. It checks and installs dependencies on launch. Open **http://localhost:8504**; keep Terminal open.
Windows: open Anaconda Prompt, navigate to this folder and run **START_WINDOWS.bat**.

For a new Conda setup:
```bash
conda create -n eventlens python=3.11 pip -y
conda activate eventlens
```
Then from this project folder:
```bash
python -m pip install -r frontend/requirements.txt
python -m streamlit run frontend/app.py --server.port=8504 --server.address=127.0.0.1
```
Alternative without Conda: create a Python 3.11 virtual environment once with `python3.11 -m venv .venv`, activate it with `source .venv/bin/activate` (Mac/Linux), and run the pip/Streamlit commands above. If `.venv` is already set up, only activation is needed. On macOS, if a command file is blocked, use the manual terminal commands.

## 3. Run the actual original Langflow workflow locally
This is the main path for teammates developing/testing the complete project. Requires **Docker Desktop** (installed and running), internet for image downloads/news/model requests, and access to a supported model provider. Docker supplies Python; you do not need section 2's Python environment for this path.

### Start Langflow
From this project root, copy `.env.example` to `.env` (leave placeholders blank initially). Mac/Linux:
```bash
cp .env.example .env
docker compose up -d --build langflow
```
Windows: copy/rename `.env.example` to `.env` using your editor, then run the Docker command in PowerShell/Anaconda Prompt. Open **http://localhost:7860** when startup finishes. Initial image downloads can be large.

### Import and test specialists
Import these files in Langflow:
1. `flows/A4 - Risk Analyst Flow.json` — the user's completed financial workflow.
2. `flows/A4 - News Analyst.json` — supplied course News Analyst workflow.
3. `flows/A4 - Risk Desk.json` — the user's completed coordinator workflow.

Configure model provider credentials on each Agent node. Credentials are not distributed in this ZIP. The provider/model must be available to you; configure or change the imported model if needed.

Check the Price Analytics node uses `/app/workspace/a4/a4_prices.csv`. Both custom tools are supplied through the mounted custom_components directory. If tools are missing, inspect Langflow logs and restart after confirming the component files are present.

Test Risk Analyst alone with a historical numerical question. Test News Analyst alone with a company-news question. News Headlines uses Google News RSS: headlines/source/date/link only, not full articles; network availability varies.

### Reconnect A2A
Imported flows can receive new IDs. Copy the **actual agent-card URL** exposed by each specialist in your Langflow instance, and replace the corresponding Risk Desk A2A node's old URL. The expected route shape in these exports is:
`http://localhost:7860/api/v1/a2a/<actual-specialist-id>/.well-known/agent-card.json`
Use the addresses provided by your installed Langflow rather than assuming retained export IDs. Both specialists run in the same Langflow container, so localhost here refers to that container. Fill required A2A authentication fields with the appropriate Langflow key. Test the complete Coordinator inside Langflow before connecting the dashboard.

### Connect the front end
Create a **Langflow API key** in its settings. This is different from the model-provider API key. In `.env`, set:
```dotenv
LANGFLOW_API_KEY=your_langflow_key
FLOW=your_actual_imported_risk_desk_flow_id
```
The Docker dashboard uses `http://langflow:7860` internally; keep that URL unchanged in docker-compose.yaml.
```bash
docker compose up -d --build frontend
```
Open **http://localhost:8501**. For subsequent `.env` changes run `docker compose up -d --force-recreate frontend`.

Alternatively connect the locally launched dashboard (8504): sidebar → Langflow connection → URL `http://127.0.0.1:7860`, actual Coordinator flow ID and Langflow key. Session-only connection inputs are not saved to source files.

### Example test question
“Using my saved portfolio, report annualised return, volatility, Sharpe, maximum drawdown and beta versus SPY from 2025-11-17 to 2026-11-17. Identify the largest contributor to risk. Also provide up to three recent NVIDIA headlines with sources and dates. Distinguish the historical price window from news publication dates.”
Dashboard default 1-year window is anchored to the CSV's last date. Match weights/dates when comparing tool and dashboard figures. Later headlines are not reflected in the earlier historical metrics. The original application's optional chart parsed from a question uses a simple parser; verify its exact dates before comparing it with the report.

## Troubleshooting
- 8501/7860 already in use: stop older project containers or change the host ports; then use the new browser URLs.
- Frontend fails before startup: confirm `.env` exists; run `docker compose logs --tail=80 frontend`.
- Agent fails: test each specialist, check model credentials, imported IDs and A2A URLs. Run `docker compose logs --tail=100 langflow`.
- A dashboard opens but AI does not respond: charts are local Python calculations; AI requires a running configured Langflow flow.
- Streamlit dependencies use pinned compatible versions and container-width compatibility edits. All other original financial methods and completed workflows are retained.
- Stop local app: Control+C. Stop Docker services: `docker compose down` (keeps local files).

## Included and provenance
Original completed Risk Desk/Risk Analyst exports, Price Analytics tool, Streamlit frontend, Docker files, original walkthrough/evaluation records/screenshots. Added course starter's News Analyst export, News Headlines tool and price CSV. Baseline and unfinished starter workflows do not replace the user's completed work. Added launchers, `.env.example`, connection settings, offline preview and this guide. No personal keys or Langflow database included.

## Verification and limits
CSV checked: 2,735 rows, six assets, no missing values. Dashboard tested with Streamlit AppTest; preview figures are generated by the same original calculation functions. ZIP integrity checked. This packaging environment has not executed the full Docker/Langflow A2A workflow with live credentials; teammates must complete section 3 and validate actual tool calls. This is a local demo package, not an online deployment.
