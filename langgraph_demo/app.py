from datetime import date, timedelta

import pandas as pd
import streamlit as st

from workflow import graph

st.set_page_config(page_title="Portfolio Risk Desk", layout="wide")
st.title("Portfolio Risk Desk")
st.caption("Compare two allocations over the same historical window and inspect the research workflow.")
source = st.radio("Price source", ["course", "yahoo"], horizontal=True,
    format_func=lambda value: {"course": "Course CSV · offline", "yahoo": "Yahoo Finance · latest available daily history"}[value])
latest = date(2026, 11, 17) if source == "course" else date.today()

with st.form("analysis"):
    left, right = st.columns(2)
    current = left.text_input("Current weights", "NVDA:35, MSFT:25, AAPL:20, SPY:20")
    proposed = right.text_input("Proposed weights", "NVDA:20, MSFT:25, AAPL:20, SPY:35")
    start = left.date_input("Start date", latest - timedelta(days=365), key=f"start-{source}")
    end = right.date_input("End date", latest, key=f"end-{source}")
    benchmark = st.text_input("Benchmark", "SPY")
    question = st.text_input("Question for the interpretation", "How does the adjustment change portfolio risk?")
    submitted = st.form_submit_button("Run comparison", type="primary")


def allocation(text):
    result = {}
    for pair in text.split(","):
        symbol, value = pair.split(":", maxsplit=1)
        symbol = symbol.strip().upper()
        if not symbol or symbol in result:
            raise ValueError("Use one entry per ticker.")
        result[symbol] = float(value.strip().removesuffix("%"))
    return result


if submitted:
    try:
        task = {"current": allocation(current), "proposed": allocation(proposed),
                "benchmark": benchmark.strip().upper(), "start": start.isoformat(),
                "end": end.isoformat(), "source": source}
        with st.spinner("Running risk comparison and looking up relevant evidence…"):
            st.session_state.output = graph.invoke({"task": task, "question": question})
    except ValueError:
        st.error("Use weights such as NVDA:35, SPY:65 and select a valid date range.")
        st.stop()

if result := st.session_state.get("output"):
    risk = result["risk"]
    with st.expander("Actual A2A calls"):
        st.dataframe(result["trace"], hide_index=True)
    if "error" in risk:
        st.error(risk["error"])
        st.stop()
    st.caption(f"{risk['source']} adjusted closes · {risk['dates'][0]} to {risk['dates'][-1]} · Benchmark {risk['benchmark']}")
    st.subheader("Allocation comparison")
    labels = {"return": "Cumulative return", "volatility": "Annualized volatility",
              "drawdown": "Maximum drawdown", "sharpe": "Sharpe (zero risk-free rate)", "beta": "Beta"}
    rows = []
    for key, label in labels.items():
        before, after = risk["current"][key], risk["proposed"][key]
        fmt = ".2%" if key in ("return", "volatility", "drawdown") else ".2f"
        rows.append({"Metric": label, "Current": format(before, fmt) if before is not None else "—",
                     "Proposed": format(after, fmt) if after is not None else "—"})
    st.dataframe(rows, hide_index=True)
    st.line_chart(pd.DataFrame({"Current": risk["current"]["growth"], "Proposed": risk["proposed"]["growth"]},
                               index=pd.to_datetime(risk["dates"])), y_label="Growth of $1")
    st.subheader("Share of portfolio variance")
    st.bar_chart(pd.DataFrame({name.title(): risk[name]["contributions"] for name in ("current", "proposed")}))
    st.subheader("News evidence")
    evidence = result["news"]
    st.caption(evidence.get("error") or evidence["status"])
    for item in evidence.get("items", []):
        st.text(f"{item['ticker']} · {item.get('published') or 'Date unavailable'} · {item['title']}")
        st.link_button("Open source", item["url"])
    st.subheader("Interpretation")
    st.text(result["commentary"])
