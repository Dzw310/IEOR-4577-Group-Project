"""Risk Desk dashboard. Assignment 4, Step 6.

A small web app in front of your agents, in its own container:

    browser --> this app (port 8501) --> Langflow /api/v1/run --> Risk Desk flow
                   |                                               |-- A2A --> Risk Analyst
                   |                                               '-- A2A --> News Analyst
                   '--> /data: the price CSV and your saved portfolio

Two kinds of numbers appear on this page, and the difference is the lesson:
  - The cards and charts on the left are computed HERE, by pandas, from the price
    file. They are the dashboard.
  - The figures in the chat come from your agents, which got them from the Risk
    Analyst's tool. Both use the same definitions, so if they ever disagree, one of
    them has a bug worth finding.
No chart is ever drawn from numbers an LLM wrote.

Run it with `docker compose up -d --build`, then open http://localhost:8501.
After editing this file, run the same command again.

The places you are most likely to change are marked  # EDIT.
Streamlit reruns this whole file on every click; anything that must survive a
click lives in st.session_state. Docs: https://docs.streamlit.io
"""
import json
import os
import re
import uuid

import altair as alt
import pandas as pd
import requests
import streamlit as st

# -- settings: from docker-compose.yaml and .env, never typed into the code ------
LANGFLOW_URL = os.environ.get("LANGFLOW_URL", "http://127.0.0.1:7860")
API_KEY = os.environ.get("LANGFLOW_API_KEY", "")
FLOW = os.environ.get("FLOW", "a4-risk-desk")     # the Desk's endpoint name, or its flow id
DATA_DIR = os.environ.get("DATA_DIR", str(__import__("pathlib").Path(__file__).resolve().parent.parent / "workspace" / "a4"))
PRICES_CSV = os.path.join(DATA_DIR, "a4_prices.csv")
PORTFOLIO_JSON = os.path.join(DATA_DIR, "portfolio.json")

# EDIT: the page title, the benchmark, the starting portfolio and the example questions.
TITLE = "Equity Portfolio Risk Desk"
BENCHMARK = "SPY"
DEFAULT_PORTFOLIO = {"NVDA": 35.0, "MSFT": 25.0, "AAPL": 20.0, "SPY": 20.0}
WINDOWS = {"1 year": 1, "3 years": 3, "5 years": 5, "Since 2016": None}
EXAMPLES = [
    "How has my portfolio performed over the last year compared with SPY?",
    "Which holding contributes the most risk to my portfolio?",
    "What are the recent headlines about NVDA, and what risks should I watch?",
]
TRADING_DAYS = 252


# -- data ------------------------------------------------------------------------

@st.cache_data
def load_prices() -> pd.DataFrame:
    path = PRICES_CSV if os.path.exists(PRICES_CSV) else os.path.join(DATA_DIR, "sample_prices.csv")
    return pd.read_csv(path, index_col="date", parse_dates=True).sort_index()


def load_portfolio() -> dict:
    try:
        with open(PORTFOLIO_JSON) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return dict(DEFAULT_PORTFOLIO)


def save_portfolio(weights: dict) -> None:
    with open(PORTFOLIO_JSON, "w") as fh:
        json.dump(weights, fh, indent=2)


def window_start(prices: pd.DataFrame, years):
    if years is None:
        return prices.index[0]
    return prices.index[-1] - pd.DateOffset(years=years)


def portfolio_series(prices: pd.DataFrame, weights: dict) -> pd.DataFrame:
    """Growth of $1 for the portfolio (fixed weights, rebalanced daily) and the benchmark.

    Same definition as the Risk Analyst's portfolio_metrics action.
    """
    w = pd.Series(weights, dtype=float)
    w = w / w.sum()
    returns = prices[list(w.index)].pct_change().dropna()
    port = returns.mul(w, axis=1).sum(axis=1)
    bench = prices[BENCHMARK].pct_change().dropna()
    growth = pd.DataFrame({"Portfolio": (1 + port).cumprod(),
                           BENCHMARK: (1 + bench).cumprod()})
    start = pd.DataFrame({"Portfolio": [1.0], BENCHMARK: [1.0]}, index=[prices.index[0]])
    return pd.concat([start, growth])


def kpis(growth: pd.Series, bench: pd.Series) -> dict:
    r, b = growth.pct_change().dropna(), bench.pct_change().dropna()
    vol = r.std() * TRADING_DAYS ** 0.5
    return {
        "return": growth.iloc[-1] ** (TRADING_DAYS / len(r)) - 1,
        "volatility": vol,
        "sharpe": r.mean() * TRADING_DAYS / vol,
        "drawdown": (growth / growth.cummax() - 1).min(),
        "beta": r.cov(b) / b.var(),
    }


def risk_contribution(prices: pd.DataFrame, weights: dict) -> pd.DataFrame:
    w = pd.Series(weights, dtype=float)
    w = w / w.sum()
    returns = prices[list(w.index)].pct_change().dropna()
    port = returns.mul(w, axis=1).sum(axis=1)
    share = {t: w[t] * returns[t].cov(port) / port.var() for t in w.index}
    return pd.DataFrame({"ticker": list(w.index),
                         "Weight": list(w.values),
                         "Share of risk": [share[t] for t in w.index]})


# -- charts: Altair, so the time axis says which year it is -------------------------

def time_axis(index) -> alt.Axis:
    long = (index[-1] - index[0]).days > 2 * 365
    return alt.Axis(format="%Y" if long else "%b %Y", tickCount="year" if long else "month",
                    title=None, labelAngle=0)


def line_chart(frame: pd.DataFrame, y_title: str, y_format: str = ".1f") -> alt.Chart:
    data = frame.rename_axis("date").reset_index().melt("date", var_name="series",
                                                         value_name="value")
    return (alt.Chart(data).mark_line(strokeWidth=1.6)
            .encode(x=alt.X("date:T", axis=time_axis(frame.index)),
                    y=alt.Y("value:Q", title=y_title, axis=alt.Axis(format=y_format),
                            scale=alt.Scale(zero=False)),
                    color=alt.Color("series:N", title=None, legend=alt.Legend(orient="top")),
                    tooltip=[alt.Tooltip("date:T", format="%Y-%m-%d"), "series:N",
                             alt.Tooltip("value:Q", format=y_format)])
            .properties(height=320))


def area_chart(frame: pd.DataFrame, y_title: str) -> alt.Chart:
    data = frame.rename_axis("date").reset_index().melt("date", var_name="series",
                                                         value_name="value")
    return (alt.Chart(data).mark_area(opacity=0.35, line=True)
            .encode(x=alt.X("date:T", axis=time_axis(frame.index)),
                    y=alt.Y("value:Q", title=y_title, axis=alt.Axis(format="%")),
                    color=alt.Color("series:N", title=None, legend=alt.Legend(orient="top")),
                    tooltip=[alt.Tooltip("date:T", format="%Y-%m-%d"), "series:N",
                             alt.Tooltip("value:Q", format=".1%")])
            .properties(height=320))


def bar_chart(frame: pd.DataFrame) -> alt.Chart:
    data = frame.melt("ticker", var_name="measure", value_name="value")
    return (alt.Chart(data).mark_bar()
            .encode(x=alt.X("ticker:N", title=None, axis=alt.Axis(labelAngle=0)),
                    xOffset="measure:N",
                    y=alt.Y("value:Q", title=None, axis=alt.Axis(format="%")),
                    color=alt.Color("measure:N", title=None, legend=alt.Legend(orient="top")),
                    tooltip=["ticker:N", "measure:N", alt.Tooltip("value:Q", format=".1%")])
            .properties(height=320))


def chart_request(question: str, columns) -> dict | None:
    """Tickers and dates named in a question, for the 'From your last question' chart.

    EDIT: a deliberately simple parser. It finds ticker symbols, and dates written
    as 2021-01-01 or as bare years (2021 means the whole year).
    """
    words = set(re.findall(r"[A-Z]{2,5}", question.upper()))
    tickers = [t for t in columns if t in words]
    if not tickers:
        return None
    if BENCHMARK not in tickers:
        tickers.append(BENCHMARK)
    dates = re.findall(r"\b(20\d\d)(-\d\d-\d\d)?\b", question)
    start = end = None
    if dates:
        start = dates[0][0] + (dates[0][1] or "-01-01")
        end = dates[-1][0] + (dates[-1][1] or "-12-31")
    return {"tickers": tickers, "start": start, "end": end}


# -- talking to the desk -----------------------------------------------------------

def portfolio_line(weights: dict) -> str:
    total = sum(weights.values())
    return "[Portfolio] " + ", ".join(f"{t} {100 * w / total:.0f}%" for t, w in weights.items())


def ask_desk(question: str, weights: dict) -> dict:
    """Send one question, with the saved portfolio attached, to the Desk flow."""
    message = f"{portfolio_line(weights)}\n\n{question}"     # EDIT: what context to send
    response = requests.post(
        f"{LANGFLOW_URL}/api/v1/run/{FLOW}",
        params={"stream": "false"},
        headers={"x-api-key": API_KEY},
        json={"input_type": "chat", "output_type": "chat", "input_value": message,
              "session_id": st.session_state.session_id},
        timeout=300,
    )
    response.raise_for_status()
    result = response.json()["outputs"][0]["outputs"][0]["results"]["message"]
    steps = []
    for block in result.get("content_blocks") or []:
        for item in block.get("contents", []):
            if item.get("type") == "tool_use":
                steps.append({"tool": item.get("name"),
                              "sent": (item.get("tool_input") or {}).get("input_value", ""),
                              "seconds": round((item.get("duration") or 0) / 1000, 1)})
    usage = (result.get("properties") or {}).get("usage") or {}
    return {"text": result["text"], "steps": steps, "tokens": usage.get("total_tokens")}


def show_answer(answer: dict) -> None:
    st.markdown(answer["text"])
    with st.expander(f"Agents consulted: {', '.join(s['tool'] for s in answer['steps']) or 'none'}"):
        for step in answer["steps"]:
            st.markdown(f"**{step['tool']}** · {step['seconds']} s")
            st.caption(step["sent"])
        # Coordinator only. Step 4 of the assignment explains what this leaves out.
        st.caption(f"Coordinator tokens: {answer['tokens']}")


# -- page --------------------------------------------------------------------------

st.set_page_config(page_title=TITLE, layout="wide")
if "session_id" not in st.session_state:
    st.session_state.session_id = f"dashboard-{uuid.uuid4().hex[:12]}"
    st.session_state.history = []                # (question, answer) pairs
    st.session_state.focus = None

st.info("Original 4011 Risk Desk · Course-provided historical CSV through 2026-11-17. Charts compute locally; AI chat connects to your Langflow instance. This is not a live market feed.")
with st.sidebar.expander("Langflow connection", expanded=False):
    LANGFLOW_URL = st.text_input("Langflow URL", value=LANGFLOW_URL).rstrip("/")
    FLOW = st.text_input("Imported flow ID or endpoint", value=FLOW)
    API_KEY = st.text_input("Langflow API key", value=API_KEY, type="password")
    st.caption("These values stay in this local Streamlit session. Use the Risk Analyst flow directly for numerical questions, or the complete Risk Desk after configuring its A2A analysts.")

if not os.path.exists(PRICES_CSV):
    st.warning("SYNTHETIC SAMPLE DATA: no a4_prices.csv supplied. These prices are simulated and are not original assignment results. Replace workspace/a4/a4_prices.csv with your real adjusted-close data, then restart.")
prices = load_prices()
tickers = list(prices.columns)

# Sidebar: the portfolio you are tracking.
with st.sidebar:
    st.header("My portfolio")
    saved = load_portfolio()
    edited = st.data_editor(
        pd.DataFrame({"ticker": list(saved), "weight %": list(saved.values())}),
        num_rows="dynamic", hide_index=True, use_container_width=True,
        column_config={
            "ticker": st.column_config.SelectboxColumn("Ticker", options=tickers, required=True),
            "weight %": st.column_config.NumberColumn("Weight %", min_value=0.0, max_value=100.0,
                                                      step=5.0, required=True)})
    weights = {t: float(w) for t, w in zip(edited["ticker"], edited["weight %"])
               if pd.notna(t) and pd.notna(w) and w > 0}
    if st.button("Save portfolio", use_container_width=True):
        save_portfolio(weights)
        st.success("Saved to workspace/a4/portfolio.json")
    window = st.radio("Window", list(WINDOWS), horizontal=True)
    st.caption(f"Prices: {prices.index[0].date()} to {prices.index[-1].date()}. "
               "Not investment advice.")

if not weights:
    st.warning("Add at least one holding in the sidebar.")
    st.stop()

st.title(TITLE)
dash, chat = st.columns([4, 3], gap="large")

# Left: the dashboard, computed here from the price file.
with dash:
    view = prices.loc[window_start(prices, WINDOWS[window]):]
    growth = portfolio_series(view, weights)
    k, kb = kpis(growth["Portfolio"], growth[BENCHMARK]), kpis(growth[BENCHMARK], growth[BENCHMARK])
    st.caption(f"Portfolio, {view.index[0].date()} to {view.index[-1].date()}. Arrows compare "
               f"with {BENCHMARK}. Computed by this dashboard from the price file.")
    cards = st.columns(5)                                          # EDIT: which cards
    cards[0].metric("Return p.a.", f"{k['return']:.1%}", f"{k['return'] - kb['return']:+.1%}")
    cards[1].metric("Volatility", f"{k['volatility']:.1%}",
                    f"{k['volatility'] - kb['volatility']:+.1%}", delta_color="inverse")
    cards[2].metric("Sharpe", f"{k['sharpe']:.2f}", f"{k['sharpe'] - kb['sharpe']:+.2f}")
    cards[3].metric("Drawdown", f"{k['drawdown']:.0%}",
                    f"{k['drawdown'] - kb['drawdown']:+.1%}")
    cards[4].metric("Beta", f"{k['beta']:.2f}")

    tabs = st.tabs(["Growth of $1", "Drawdown", "Weight vs risk"])   # EDIT: add a tab
    with tabs[0]:
        st.altair_chart(line_chart(growth, "Growth of $1", ".2f"), use_container_width=True)
    with tabs[1]:
        st.altair_chart(area_chart(growth / growth.cummax() - 1, "Drawdown"),
                        use_container_width=True)
    with tabs[2]:
        st.altair_chart(bar_chart(risk_contribution(view, weights)), use_container_width=True)
        st.caption("A holding whose share of risk is far above its weight is where the "
                   "portfolio's volatility comes from.")

    focus = st.session_state.focus
    if focus:
        sub = prices.loc[focus["start"]:focus["end"], focus["tickers"]].dropna()
        if len(sub) > 1:
            st.subheader("From your last question")
            st.altair_chart(line_chart(sub / sub.iloc[0], "Growth of $1", ".2f"),
                            use_container_width=True)

# Right: the chat with your desk.
with chat:
    st.subheader("Ask the desk")
    if not API_KEY:
        st.info("Dashboard is ready. To enable AI chat, start Langflow, import a flow, and fill in the Langflow connection settings in the sidebar. A Langflow API key is different from your model provider key.")
        st.stop()
    # The input sits at the top of the panel so it is visible without scrolling.
    question = st.chat_input("Ask about your portfolio, a stock, or the news")
    clicked = None
    if not st.session_state.history:
        st.caption("Your portfolio is sent with every question. Or try one of these:")
        for example in EXAMPLES:
            if st.button(example, use_container_width=True):
                clicked = example
    question = question or clicked
    # A scrolling box once there is a conversation; nothing tall and empty before.
    log = st.container(height=520) if st.session_state.history else st.container()
    with log:
        for past_question, past_answer in st.session_state.history:
            with st.chat_message("user"):
                st.markdown(past_question)
            with st.chat_message("assistant"):
                show_answer(past_answer)
    if question:
        with log:
            with st.chat_message("user"):
                st.markdown(question)
            with st.chat_message("assistant"):
                with st.spinner("The desk is consulting its analysts..."):
                    try:
                        answer = ask_desk(question, weights)
                    except requests.RequestException as exc:
                        st.error(f"Could not reach the Desk flow '{FLOW}' at {LANGFLOW_URL}. "
                                 f"Langflow takes about a minute to start. ({exc})")
                        st.stop()
                show_answer(answer)
        st.session_state.history.append((question, answer))
        st.session_state.focus = chart_request(question, tickers)
        st.rerun()
