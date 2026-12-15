from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard import data
from matching.data import add_manual_posting, fetch_candidates
from matching.profile_match import Profile, rank_matches, skill_gap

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


matches_tab, trends_tab, forecast_tab, health_tab, ask_tab = st.tabs(
    ["My job matches", "Skill trends", "Forecast", "Pipeline health", "Ask"]
)

with matches_tab:
    st.subheader("Match jobs to your profile")
    st.caption("Your profile stays in this browser session only. It is not saved anywhere.")
    left, right = st.columns([1, 2])
    with left:
        skills_text = st.text_area("Your skills (comma separated)", placeholder="python, sql, react, docker", height=90)
        about = st.text_area("Resume / about you (optional, paste the text)", height=160)
        roles_text = st.text_input("Target roles (comma separated)", placeholder="data engineer, backend developer")
        location = st.text_input("Location contains (optional)", placeholder="london")
        remote_only = st.checkbox("Remote only")
        min_score = st.slider("Minimum match score", 0, 100, 25)
    with right:
        profile = Profile.from_inputs(skills_text, about, roles_text, remote_only, location)
        if not profile.skills and not profile.about:
            st.info("Enter your skills or paste your resume to see matching jobs.")
        else:
            candidates = safe(fetch_candidates)
            if candidates is not None:
                matches = rank_matches(profile, candidates, limit=20, min_score=min_score)
                st.write(f"**{len(matches)}** matches from {len(candidates)} postings")
                gap = skill_gap(matches)
                if gap:
                    st.caption("Skills missing most often in your top matches (learn these to qualify for more):")
                    st.bar_chart(pd.DataFrame(gap, columns=["skill", "jobs"]).set_index("skill"))
                for m in matches:
                    c = m.candidate
                    with st.expander(f"{m.score:.0f}%  {c.title} - {c.company} ({c.location}) - {c.source}"):
                        st.write("**You have:** " + (", ".join(m.matched) or "none of the listed skills"))
                        st.write("**You are missing:** " + (", ".join(m.missing) or "nothing detected"))
                        if c.url:
                            st.markdown(f"[Open the posting on {c.source}]({c.url})")
                        st.text(c.description[:700] + ("..." if len(c.description) > 700 else ""))

    with st.expander("Add a job you found (for example on LinkedIn)"):
        st.caption("Paste the job's details here. It is added to your postings and matched like any other.")
        with st.form("add_job", clear_on_submit=True):
            j_title = st.text_input("Job title")
            j_company = st.text_input("Company")
            j_location = st.text_input("Location")
            j_url = st.text_input("Link to the posting (optional)")
            j_desc = st.text_area("Job description (paste it)", height=160)
            if st.form_submit_button("Add job"):
                try:
                    add_manual_posting(get_conn(), j_title, j_company, j_location, j_desc, j_url)
                    st.success("Added. Your matches will include it.")
                except ValueError as exc:
                    st.error(str(exc))
                except Exception as exc:  # noqa: BLE001
                    get_conn.clear()
                    st.error(f"Could not save the job ({type(exc).__name__}).")

with trends_tab:
    rows = safe(data.fetch_trends)
    if rows:
        ranked = data.rank_trends(rows)
        st.subheader("Fastest-growing skills (last 7 days vs previous 7)")
        st.dataframe(pd.DataFrame(ranked), width="stretch", hide_index=True)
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
