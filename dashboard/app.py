from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard import data

st.set_page_config(page_title="Job Market Pulse", layout="wide")
st.title("Job Market Pulse")


@st.cache_resource
def get_conn():
    conn = data.connect()
    conn.autocommit = True  # read-only dashboard: avoid a stuck transaction after one failed query
    return conn


def safe(fetch, *args):
    """Run a query; show a friendly message instead of a traceback if the table is not built yet."""
    try:
        return fetch(get_conn(), *args)
    except Exception as exc:  # noqa: BLE001 - surface any DB problem in the UI
        get_conn.clear()
        st.warning(f"Data not available yet ({type(exc).__name__}). Run ingestion, dbt and analytics first.")
        return None


trends_tab, forecast_tab, health_tab, ask_tab = st.tabs(["Skill trends", "Forecast", "Pipeline health", "Ask"])

with trends_tab:
    rows = safe(data.fetch_trends)
    if rows:
        ranked = data.rank_trends(rows)
        st.subheader("Fastest-growing skills (last 7 days vs previous 7)")
        st.dataframe(pd.DataFrame(ranked), use_container_width=True, hide_index=True)
    elif rows is not None:
        st.info("No trend features yet. Run `python -m analytics.trend_features`.")

with forecast_tab:
    rows = safe(data.fetch_trends)
    if rows:
        skills = sorted(r[0] for r in rows)
        skill = st.selectbox("Skill", skills)
        history = safe(data.fetch_skill_history, skill) or []
        forecast = safe(data.fetch_forecast, skill) or []
        frame = pd.DataFrame(
            {
                "actual": pd.Series({pd.Timestamp(d): c for d, c in history}, dtype="float"),
                "forecast": pd.Series({pd.Timestamp(d): p for d, p, _ in forecast}, dtype="float"),
            }
        )
        if frame.empty:
            st.info("No data for this skill.")
        else:
            st.line_chart(frame)
            if forecast:
                st.caption(f"Forecast model: {forecast[0][2]}")
            else:
                st.caption("No forecast yet (needs 14+ days of history).")

with health_tab:
    row = safe(data.fetch_latest_drift)
    st.subheader("Drift status")
    summary = data.drift_summary(row)
    (st.error if row and (row[3] or row[4]) else st.success if row else st.info)(summary)
    if row:
        c1, c2 = st.columns(2)
        c1.metric("Skill-mix divergence (JS)", "n/a" if row[1] is None else f"{row[1]:.3f}")
        c2.metric("Forecast error ratio", "n/a" if row[2] is None else f"{row[2]:.2f}")

with ask_tab:
    question = st.text_input("Ask about the job market")
    if question:
        with st.spinner("Searching postings..."):
            try:
                from rag.chat import answer

                st.write(answer(question))
            except Exception as exc:  # noqa: BLE001
                st.error(f"Could not answer ({type(exc).__name__}). Check GROQ_API_KEY and that `python -m rag.embed` ran.")
