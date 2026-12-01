# Assignment 4 — Mini Project Walkthrough Log

This log records the seven required walkthrough responses. All financial metrics refer to the stated historical data windows unless otherwise noted.

## Record 1 — The Tool

### The description I wrote for `compare_to_benchmark`

Compare ONE ticker against a benchmark over a date window using daily adjusted-close returns. Returns beta (covariance of ticker and benchmark daily returns divided by benchmark variance), correlation (Pearson correlation of daily returns), and tracking_error (sample standard deviation of ticker minus benchmark daily returns times sqrt(252), annualised). Reads ticker, benchmark, start_date, end_date. Defaults benchmark to SPY. Ignores holdings.

### What the agent sees, and where each part comes from

The agent sees four callable actions exposed through the component's `outputs` list. Each action's callable name is specified by `Output(method=...)`, while its descriptive information is supplied through `Output(info=...)`. Argument names, input descriptions, and tool availability are determined by the input definitions such as `MessageTextInput(..., tool_mode=True)`. I wrote `_DESC_BENCHMARK` to explain the intended calculation, expected inputs, and interpretation of the returned metrics. The computations themselves are implemented in the `compare_to_benchmark()` Python method using pandas; the LLM chooses and invokes the tool, rather than calculating beta, correlation, or tracking error from memory.

## Record 2 — Add a Package, Two Ways

### What happened to `arch` on container recreation, and why?

When I installed `arch` directly inside a running container, it remained installed after a normal restart. However, after `docker compose up -d --force-recreate`, the package disappeared. The temporary installation had changed only the original container's writable filesystem, not the Docker image used to create replacement containers.

### Final installation method and pinned versions

For the submitted project, I use the Dockerfile-based installation so the dependency is part of the reproducible image. The Langflow base image is pinned to `langflowai/langflow:1.11.4`, and the Python package is pinned to `arch==9.0.0`. After rebuilding the image, the GARCH-based functionality remained available when the container was recreated. This removes the need to install the package manually after deployment.

## Record 3 — Connect the Agents over A2A

### Most important system-prompt rule

The most important rule is: “Never state a number the risk analyst did not give you, or a news fact the news analyst did not give you.” It creates an explicit provenance boundary: quantitative claims should come from the specialist that runs the financial tools, and news claims should come from the analyst that retrieves headlines. This matters because a fluent Coordinator response could otherwise conceal unsupported numbers or news assertions, especially after a tool error.

### One rule I would change, and why

I would extend the instruction “Do not recompute, round further or ‘correct’ them” with a rule to **flag and clarify apparent inconsistencies without independently changing the figures**. For example, a negative geometric annualised return can coexist with a positive Sharpe ratio based on the arithmetic mean of daily excess returns; that is not automatically a calculation error. However, the Coordinator should identify the differing definitions and ask the Risk Analyst to confirm them when the result might otherwise mislead the user. This preserves the original tool outputs while improving interpretability and quality control.

### What separate agents buy, and what they cost

Placing the tools behind a Risk Analyst and a News Analyst provides specialized responsibilities, modularity, independently testable components, and clearer provenance in the A2A traces. The Coordinator can route numerical questions and time-sensitive news requests to the appropriate specialist instead of mixing them in one tool-use context. The trade-offs are additional messages, more LLM tokens, latency, configuration and maintenance overhead, and extra points of failure. In my Step 3 test, the overall Desk request took roughly 24 seconds, illustrating the cost of coordinating separate flows. A single agent with direct access to the same tools might reduce overhead, but it would not provide the same separation of responsibilities.

## Record 4 — Read the Traces

### Two figures and the exact calculation source

I traced two figures in the Step 3 Desk memo back to the Risk Analyst's `portfolio_metrics` tool: **portfolio total return of approximately -1.58%** and **annualised volatility of 23.44%**. The recorded tool arguments were:

```text
holdings:   "NVDA:40%, MSFT:30%, SPY:30%"
start_date: "2025-11-17"
end_date:   "2026-11-17"
benchmark:  "SPY"
ticker:     ""
```

The recorded output included `total_return: -0.0158` and `annualised_volatility: 0.2344`. These correspond to approximately -1.58% and 23.44%, respectively. The numbers originated in the Risk Analyst's Python calculation, not in arithmetic invented by the Coordinator.

### What the Desk sent to each specialist

The Coordinator did **not** send my original question word for word. Instead, it separated the work into two specialized requests.

**Risk Analyst (`ask_risk_analyst`):**

> For my portfolio exactly as given: [Portfolio] NVDA 40%, MSFT 30%, SPY 30%. Calculate portfolio performance over the last year, using the window 2025-11-17 to 2026-11-17, based on daily data. Return the portfolio total return, annualized volatility, Sharpe ratio, maximum drawdown, and any other relevant portfolio metrics, with the exact figures and window labels. Do not recompute or round the figures.

**News Analyst (`ask_news_analyst`):**

> Give me recent news headlines about NVIDIA (NVDA), my portfolio's biggest holding. Provide at most three headlines, each with the source and publication date. Headlines only; do not provide numerical market or performance figures.

The Risk Analyst received holdings, dates, and numerical requirements; the News Analyst received a focused headline request. This is evidence of task decomposition rather than a verbatim broadcast of the user's message.

### Tokens, latency, and the cost of one memo

The Step 3 trace exports recorded the following usage:

| Flow | Tokens | Latency |
|---|---:|---:|
| Risk Desk (Coordinator) | 3,485 | 24.227 seconds |
| Risk Analyst | 4,455 | 6.511 seconds |
| News Analyst | 3,239 | 10.119 seconds |

Adding these reported token counts yields 11,179 tokens, **not** merely the Coordinator's 3,485. This is a rough cross-flow accounting, not a billed API-cost estimate; each flow's trace and model-specific input/output token accounting would need to be reconciled. If a manager gave me only the Desk trace, I would say that it cannot establish the full cost of a memo because downstream specialist activity is recorded separately. Accurate cost estimation requires the specialist traces and the relevant models' pricing. The three Step 3 trace exports were marked with an overall `error` status even though the tool calls returned results and the Coordinator generated a memo. This is why both the top-level run status and the detailed tool outputs matter when assessing reliability.

## Record 5 — Evaluation Against a Baseline

### Actual `--compare` output

The following table is the actual result of `python run_eval.py --compare`, re-generated from the saved evaluation JSONL files. The main comparison uses the 12-run `desk` and `baseline` rows; the other rows are individual debugging/test runs, not additional observations in the principal comparison.

```text
label              runs  errors  numbers correct  runs fully correct  mean time  mean trace tokens
baseline-q3-check  1     1       0/2 (0%)         0/1                 0s         -
baseline-retest    1     0       5/5 (100%)       1/1                 24s        11483
baseline           12    7       9/26 (35%)       5/12                12s        5545
desk-test          1     0       5/5 (100%)       1/1                 13s        2046
desk               12    0       26/26 (100%)     12/12               8s         1642
```

The Risk Desk completed 12/12 runs with 0 errors and matched all 26 expected numerical values (100%). The Baseline finished 5/12 runs, with 7 errors and 9/26 expected numbers correct overall (35%). The mean time and trace-token figures apply to completed runs, not the unsuccessful runs.

### Failed Baseline run 1 — Q1: NVDA historical risk and return

The Baseline first attempted to import `pandas` and `numpy` inside its Python Interpreter; the tool rejected these statements because imports needed to be configured through Global Imports. The agent then tried undefined aliases and restricted functions such as `__import__()` and `open()`. Eventually, it found that the libraries were already accessible under their full module names. Its eighth Python call produced the needed values, including a 70.58% annualised return, 52.22% volatility, and 2.13 beta. Nevertheless, it reached the recursion limit of 35 before returning a final answer. This shows that even a successful intermediate calculation does not guarantee end-to-end agent success.

### Failed Baseline run 2 — Q6: NVDA GARCH volatility forecast

The Baseline again attempted unsupported imports, used undefined variables, and encountered restricted Python functions. It also attempted a Web Search for historical NVDA prices even though the local CSV was supplied. After seven Python calls and one Web Search call, it had not completed the GARCH(1,1) forecast and terminated at the recursion limit without a final answer. The trace illustrates poor recovery from tool errors and unnecessary tool switching.

### Is the Baseline fair, and what one change would improve it?

The comparison is useful because both systems were evaluated on the same question set and historical price data. However, it does not isolate the effect of multi-agent architecture: the Risk Desk has a specialized, preimplemented Price Analytics tool, while the Baseline must generate code through a restricted Python Interpreter. For a stronger controlled comparison, I would give a single-agent Baseline access to the **same Price Analytics tool**, while keeping the model, dataset, evaluation questions, and execution limits consistent. This would better isolate the costs and benefits of multi-agent coordination. Also, the reported Desk trace tokens omit separately executed specialist flows, and completed-run Baseline averages exclude failures, so the averages should not be presented as fully comparable end-to-end costs.

## Record 6 — Ship the Dashboard

### What I changed, and why

I changed three configuration points in `frontend/app.py`:

- **`TITLE`**: set to `Equity Portfolio Risk Desk` so the interface clearly communicates its use.
- **`DEFAULT_PORTFOLIO`**: set to NVDA 35%, MSFT 25%, AAPL 20%, and SPY 20%, providing a technology-heavy sample with a broad-market ETF for concentration and benchmark-risk analysis.
- **`EXAMPLES`**: replaced with questions about performance versus SPY, holdings' contributions to risk, and NVIDIA headlines, illustrating the available analytics and news functions.

I also added a `frontend` service in `docker-compose.yaml`, with its `FLOW` environment variable pointing to the Risk Desk flow ID. The dashboard's KPIs and charts are calculated from the supplied price CSV using pandas, while the chat report is generated by the Langflow Desk and its specialist agents. This gives an additional calculation path with which to cross-check some numerical outputs, though both paths depend on the same historical dataset.

### Why `http://langflow:7860` works inside Docker and `http://localhost:7860` does not

The two services share a Docker Compose network. From inside the `frontend` container, `localhost` identifies that frontend container; it does not refer to either the host computer or the separate `langflow` container. Consequently, `http://localhost:7860` would target the wrong network namespace. `http://langflow:7860` uses Docker's service-name DNS to reach the Langflow container. In the browser on my Mac, `http://localhost:7860` works because the Langflow port is published from the container to the host.

### How to start the desk from the ZIP

Docker Desktop must be running. The price file `a4_prices.csv` is supplied separately with the course starter and is **not** bundled into the submission.

```bash
unzip yd2903_a4.zip -d a4_project
cd a4_project/yd2903_a4
mkdir -p workspace/a4 a4_langflow_data knowledge
# Copy the course-provided a4_prices.csv to workspace/a4/a4_prices.csv
printf 'LANGFLOW_API_KEY=\n' > .env
docker compose up -d --build langflow
```

Open `http://localhost:7860`. Import the exported Risk Analyst and Risk Desk flows from `flows/`, as well as the course-provided News Analyst starter flow. Configure the required model credentials; confirm that the two specialists are available as A2A agents, and update the Risk Desk's Agent Card URLs to the imported specialists' **current** flow IDs. Create a new Langflow API key, place it in the local `.env`, and replace the `FLOW` value in `docker-compose.yaml` with the imported Risk Desk's actual flow ID.

Then start the dashboard and check both services:

```bash
docker compose up -d --build
docker compose ps
```

Open `http://localhost:8501`, save a portfolio, submit a question, and confirm that the report and Agents consulted section load. The ZIP excludes `.env`, keys, the historical price CSV, and the local Langflow database. This setup therefore requires the course starter's price file and News Analyst export, plus valid credentials, to reproduce the system.

## Record 7 — My Portfolio Investigation

### The question and why I asked it

I saved a portfolio with NVDA 35%, MSFT 25%, AAPL 20%, and SPY 20%. I asked:

> Using my saved portfolio, assess its performance and risk from November 17, 2025, to November 17, 2026. Please report annualised return, volatility, Sharpe ratio, maximum drawdown, and beta versus SPY. Identify the largest contributor to portfolio risk. Also provide up to three recent NVIDIA headlines with sources and publication dates. Based on the risk figures and headlines, what is one important risk-management issue I should investigate? Clearly distinguish the historical price-data window from the timing of the news.

I chose this question because the portfolio has substantial exposure to large technology companies and especially NVIDIA. I wanted to identify whether risk was concentrated more heavily than the allocation weights suggest, and to assess how recent company news should be interpreted alongside historical rather than live price-based metrics.

### Independent verification of two report figures

I compared the Risk Desk's report with the independently displayed Dashboard KPIs for the same saved weights and 2025-11-17 to 2026-11-17 price window:

| Metric | Risk Desk report | Dashboard KPI | Result |
|---|---:|---:|---|
| Annualised volatility | 20.94% | 20.9% | Agree after rounding |
| Beta versus SPY | 1.196 | 1.20 | Agree after rounding |

Annualised return also agreed after rounding: 4.29% in the report versus 4.3% on the dashboard. The dashboard and Risk Analyst use separate calculation paths, although both rely on the same historical CSV; the agreement is a useful cross-check, not proof that the underlying data are independently verified.

### What worked well, and what I would trust

The Coordinator delegated quantitative analysis to the Risk Analyst and recent news retrieval to the News Analyst, as confirmed by the A2A trace. The report separated the historical pricing window from later news publication dates. It also identified NVDA as the largest contributor to portfolio risk at 54.31%, despite a 35% portfolio weight. I would place the most confidence in historical metrics that agree with the dashboard's separate calculations and can be linked to a particular tool call; the explicit source/date labeling of headlines and the visible agent trace also improve auditability.

### What was wrong, missing, or potentially risky

The dashboard's drawdown graph appeared to extend below -20%, whereas the report stated a maximum drawdown of -14.74% and the dashboard's summary KPI was approximately -15%. This is an **apparent** inconsistency that should be checked against the chart's exact series, dates, and metric definition before calling it a software error. The chart shown under “From your last question” also appeared to use a broader date window than the requested November 2025–November 2026 interval.

In addition, the historical price dataset stopped on November 17, 2026, while the reported NVIDIA headlines were dated November 18, 22, and 23, 2026. The later news therefore cannot be treated as already reflected in the historical performance figures. Direct article links were not included with the headlines, limiting convenient source verification. The portfolio's technology concentration also means risk may be driven by correlated exposures rather than just the largest position.

### Single highest-priority improvement and testable criterion

I would add an **automated report-to-dashboard consistency check** before displaying a completed report. The check should compare the saved portfolio weights, start/end dates, metric definitions, and any comparable numerical KPIs and charts, and should explicitly flag mismatches rather than silently present conflicting values.

To test this, I would use the six existing evaluation questions plus several portfolios and intentionally introduce mismatched dates or metrics. Success means the displayed report and dashboard agree to their stated rounding precision whenever they use the same definitions, and **every deliberately introduced inconsistency is flagged** before the report is accepted.
