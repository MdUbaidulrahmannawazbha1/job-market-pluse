from __future__ import annotations

from datetime import datetime, timezone

import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Pulse · Job Market Intelligence", page_icon="◆", layout="wide")

from dashboard import data, ui  # noqa: E402  (set_page_config must run first)
from matching.data import add_manual_posting, fetch_candidates  # noqa: E402
from matching.profile_match import Profile, rank_matches, skill_gap  # noqa: E402

ui.inject_css()


@st.cache_resource
def get_conn():
    conn = data.connect()
    conn.autocommit = True  # read-mostly dashboard: avoid a stuck transaction after one failed query
    return conn


def safe(fetch, *args):
    """Run a query; show a friendly notice instead of a traceback if a table is not built yet."""
    try:
        return fetch(get_conn(), *args)
    except Exception as exc:  # noqa: BLE001 - surface any DB problem in the UI
        get_conn.clear()
        st.warning(f"Data not available yet ({type(exc).__name__}). Run ingestion, dbt and analytics first.")
        return None


def ago(ts) -> str:
    if ts is None:
        return "never"
    minutes = int((datetime.now(timezone.utc) - ts).total_seconds() // 60)
    if minutes < 60:
        return f"{minutes} min ago"
    if minutes < 1440:
        return f"{minutes // 60} h ago"
    return f"{minutes // 1440} d ago"


PAGES = {
    "◈  Overview": "overview",
    "◎  Job matches": "matches",
    "↗  Skill trends": "trends",
    "◷  Forecast": "forecast",
    "✦  Market assistant": "ask",
    "⛨  Pipeline health": "health",
}

with st.sidebar:
    ui.brand()
    page = PAGES[st.radio("Navigate", list(PAGES), label_visibility="collapsed")]
    drift = safe(data.fetch_latest_drift)
    st.markdown("<br>", unsafe_allow_html=True)
    if drift is None:
        ui.html(ui.status_pill("idle", "No health checks yet"))
    elif drift[3] or drift[4]:
        ui.html(ui.status_pill("bad", "Drift detected"))
    else:
        ui.html(ui.status_pill("ok", "Pipeline healthy"))


# ------------------------------------------------------------------------------------------------- overview
if page == "overview":
    ui.page_header("Live market", "Job market at a glance", "What employers are hiring for right now, and where it is heading.")
    stats = safe(data.fetch_overview)
    trends = safe(data.fetch_trends) or []
    if stats:
        ranked = data.rank_trends(trends, n=8)
        top = ranked[0] if ranked else None
        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(ui.kpi("Postings tracked", f"{stats['total']:,}", f"+{stats['new_7d']:,} this week", "up"), unsafe_allow_html=True)
        c2.markdown(ui.kpi("Skills tracked", f"{stats['skills']:,}", f"across {stats['sources']} sources", glow=ui.VIOLET), unsafe_allow_html=True)
        if top:
            text, _ = ui.growth_text(top["growth_pct"])
            c3.markdown(ui.kpi("Fastest rising", top["skill"].title(), f"{text} vs last week", "up", glow=ui.GREEN), unsafe_allow_html=True)
        else:
            c3.markdown(ui.kpi("Fastest rising", "—"), unsafe_allow_html=True)
        c4.markdown(ui.kpi("Last refresh", ago(stats["last_ingested"]), "data ingestion", glow=ui.AMBER), unsafe_allow_html=True)
        st.markdown("<br>", unsafe_allow_html=True)

        left, right = st.columns([3, 2])
        with left:
            ui.section("Demand over the last 30 days")
            top_skills = [r["skill"] for r in sorted(ranked, key=lambda r: -r["count_7d"])[:5]]
            series = safe(data.fetch_demand_series, top_skills) or []
            if series:
                df = pd.DataFrame(series, columns=["date", "skill", "postings"])
                df["date"] = pd.to_datetime(df["date"])
                df["smoothed"] = df.sort_values("date").groupby("skill")["postings"].transform(
                    lambda s: s.rolling(5, min_periods=1).mean()
                )
                chart = (
                    alt.Chart(df)
                    .mark_line(strokeWidth=2.6, interpolate="monotone")
                    .encode(
                        x=alt.X("date:T", title=None, axis=alt.Axis(format="%d %b")),
                        y=alt.Y("smoothed:Q", title="Postings / day (5-day avg)"),
                        color=alt.Color("skill:N", title=None),
                        tooltip=["skill", alt.Tooltip("date:T", format="%d %b"), "postings"],
                    )
                    .properties(height=320)
                )
                st.altair_chart(chart, width="stretch")
            else:
                ui.empty_state("📈", "No demand history yet.")
        with right:
            ui.section("Top movers this week")
            if ranked:
                ui.html(ui.trend_rows(ranked[:6]))
            else:
                ui.empty_state("✦", "Run trend features to see movers.")
            sources = safe(data.fetch_source_breakdown) or []
            if sources:
                ui.section("Where postings come from")
                sdf = pd.DataFrame(sources, columns=["source", "postings"])
                donut = (
                    alt.Chart(sdf)
                    .mark_arc(innerRadius=58, cornerRadius=6, padAngle=0.02)
                    .encode(theta="postings:Q", color=alt.Color("source:N", title=None), tooltip=["source", "postings"])
                    .properties(height=220)
                )
                st.altair_chart(donut, width="stretch")

# -------------------------------------------------------------------------------------------------- matches
elif page == "matches":
    ui.page_header("Personal", "Jobs that fit you", "Tell us what you know. We rank every posting and show your skill gaps.")
    with st.container():
        c1, c2 = st.columns([3, 2])
        skills_text = c1.text_input("Your skills", placeholder="python, sql, react, docker")
        roles_text = c2.text_input("Target roles", placeholder="data engineer, backend developer")
        c3, c4, c5 = st.columns([2, 1, 2])
        location = c3.text_input("Location contains", placeholder="london, bangalore…")
        remote_only = c4.toggle("Remote only")
        min_score = c5.slider("Minimum match", 0, 100, 25, format="%d%%")
        with st.expander("Paste your resume for a sharper match (optional)"):
            about = st.text_area("Resume or summary", height=140, label_visibility="collapsed",
                                 placeholder="Paste your resume text here. Skills in it are picked up automatically.")
    st.caption("🔒 Your profile stays in this browser session. Nothing is saved.")

    profile = Profile.from_inputs(skills_text, about, roles_text, remote_only, location)
    if not profile.skills and not profile.about:
        ui.empty_state("◎", "Add your skills above to see your best-matching jobs.")
    else:
        candidates = safe(fetch_candidates)
        if candidates is not None:
            matches = rank_matches(profile, candidates, limit=20, min_score=min_score)
            strong = sum(1 for m in matches if m.score >= 70)
            k1, k2, k3 = st.columns(3)
            k1.markdown(ui.kpi("Matches", str(len(matches)), f"from {len(candidates):,} postings"), unsafe_allow_html=True)
            k2.markdown(ui.kpi("Strong fits (70%+)", str(strong), glow=ui.GREEN), unsafe_allow_html=True)
            best = f"{matches[0].score:.0f}%" if matches else "—"
            k3.markdown(ui.kpi("Best score", best, glow=ui.VIOLET), unsafe_allow_html=True)
            st.markdown("<br>", unsafe_allow_html=True)

            jobs_col, gap_col = st.columns([5, 2])
            with jobs_col:
                ui.section("Ranked for you")
                if not matches:
                    ui.empty_state("🔍", "No jobs above your minimum score. Lower it or add more skills.")
                for m in matches:
                    c = m.candidate
                    ui.html(ui.job_card(m.score, c.title, c.company, c.location, c.source, c.url, m.matched, m.missing))
            with gap_col:
                ui.section("Learn next")
                gap = skill_gap(matches, top_n=8)
                if gap:
                    gdf = pd.DataFrame(gap, columns=["skill", "jobs"])
                    bars = (
                        alt.Chart(gdf)
                        .mark_bar(cornerRadiusEnd=6, color=ui.VIOLET)
                        .encode(
                            x=alt.X("jobs:Q", title="Jobs asking for it", axis=alt.Axis(tickMinStep=1)),
                            y=alt.Y("skill:N", sort="-x", title=None),
                            tooltip=["skill", "jobs"],
                        )
                        .properties(height=alt.Step(32))
                    )
                    st.altair_chart(bars, width="stretch")
                    st.caption("Skills most often missing from your top matches.")
                else:
                    ui.empty_state("✓", "No gaps found in your top matches.")

    st.markdown("<br>", unsafe_allow_html=True)
    with st.expander("＋ Add a job you found elsewhere (LinkedIn, company sites…)"):
        with st.form("add_job", clear_on_submit=True):
            a, b = st.columns(2)
            j_title = a.text_input("Job title")
            j_company = b.text_input("Company")
            j_location = a.text_input("Location")
            j_url = b.text_input("Link to the posting")
            j_desc = st.text_area("Job description", height=160)
            if st.form_submit_button("Add job", width="stretch"):
                try:
                    add_manual_posting(get_conn(), j_title, j_company, j_location, j_desc, j_url)
                    st.success("Added. It is now included in your matches.")
                except ValueError as exc:
                    st.error(str(exc))
                except Exception as exc:  # noqa: BLE001
                    get_conn.clear()
                    st.error(f"Could not save the job ({type(exc).__name__}).")

# --------------------------------------------------------------------------------------------------- trends
elif page == "trends":
    ui.page_header("Momentum", "Skill trends", "Demand in the last 7 days compared with the 7 days before.")
    rows = safe(data.fetch_trends)
    if rows:
        ranked = data.rank_trends(rows, min_count=1, n=40)
        df = pd.DataFrame([r for r in ranked if r["growth_pct"] is not None])
        if not df.empty:
            df["direction"] = df["growth_pct"].apply(lambda g: "Rising" if g > 0 else "Falling" if g < 0 else "Flat")
            chart = (
                alt.Chart(df)
                .mark_bar(cornerRadius=5)
                .encode(
                    x=alt.X("growth_pct:Q", title="Change vs previous week (%)"),
                    y=alt.Y("skill:N", sort="-x", title=None),
                    color=alt.Color("direction:N", title=None,
                                    scale=alt.Scale(domain=["Rising", "Flat", "Falling"], range=[ui.GREEN, ui.MUTED, ui.RED])),
                    tooltip=["skill", "count_7d", "prev_count_7d", alt.Tooltip("growth_pct:Q", format=".1f")],
                )
                .properties(height=alt.Step(30))
            )
            st.altair_chart(chart, width="stretch")
        ui.section("All skills")
        ui.html(ui.trend_rows(ranked))
    elif rows is not None:
        ui.empty_state("↗", "No trend features yet. Run python -m analytics.trend_features")

# ------------------------------------------------------------------------------------------------- forecast
elif page == "forecast":
    ui.page_header("Outlook", "Demand forecast", "Recent history and the predicted next 7 days for any skill.")
    rows = safe(data.fetch_trends)
    if rows:
        skills = sorted(r[0] for r in rows)
        default = max(rows, key=lambda r: r[1])[0]
        skill = st.selectbox("Skill", skills, index=skills.index(default))
        history = safe(data.fetch_skill_history, skill) or []
        forecast = safe(data.fetch_forecast, skill) or []
        hist = pd.DataFrame(history, columns=["date", "postings"]).assign(kind="Actual")
        fc = pd.DataFrame([(d, p) for d, p, _ in forecast], columns=["date", "postings"]).assign(kind="Forecast")
        if not hist.empty and not fc.empty:  # connect the two lines
            fc = pd.concat([hist.tail(1).assign(kind="Forecast"), fc])
        df = pd.concat([hist, fc])
        if df.empty:
            ui.empty_state("◷", "No data for this skill.")
        else:
            df["date"] = pd.to_datetime(df["date"])
            base = alt.Chart(df).encode(
                x=alt.X("date:T", title=None, axis=alt.Axis(format="%d %b")),
                y=alt.Y("postings:Q", title="Postings per day"),
                color=alt.Color("kind:N", title=None, scale=alt.Scale(domain=["Actual", "Forecast"], range=[ui.CYAN, ui.VIOLET])),
                tooltip=["kind", alt.Tooltip("date:T", format="%d %b"), alt.Tooltip("postings:Q", format=".1f")],
            )
            area = base.transform_filter(alt.datum.kind == "Actual").mark_area(opacity=0.16, line=False)
            lines = base.mark_line(strokeWidth=2.2).encode(
                strokeDash=alt.StrokeDash("kind:N", scale=alt.Scale(domain=["Actual", "Forecast"], range=[[1, 0], [6, 4]]), legend=None)
            )
            st.altair_chart((area + lines).properties(height=380), width="stretch")
            if forecast:
                next_week = sum(p for _, p, _ in forecast)
                c1, c2, c3 = st.columns(3)
                c1.markdown(ui.kpi("Predicted next 7 days", f"{next_week:.0f}", "postings", glow=ui.VIOLET), unsafe_allow_html=True)
                last7 = sum(p for _, p in history[-7:])
                change = (next_week - last7) / last7 * 100 if last7 else 0.0
                c2.markdown(ui.kpi("vs last 7 days", f"{change:+.0f}%", tone="up" if change >= 0 else "down"), unsafe_allow_html=True)
                c3.markdown(ui.kpi("Model", forecast[0][2].replace("_", " ").title(), "chosen by backtest", glow=ui.AMBER), unsafe_allow_html=True)
            else:
                st.caption("No forecast yet: a skill needs 14+ days of history.")

# ------------------------------------------------------------------------------------------------------ ask
elif page == "ask":
    ui.page_header("AI", "Market assistant", "Ask anything about the postings. Answers cite the jobs they come from.")
    st.session_state.setdefault("chat", [])
    if not st.session_state.chat:
        ui.html('<div class="card" style="color:#8A96AD">Try: <i>“Which jobs want Kubernetes and Docker?”</i> · '
                '<i>“What do data engineer roles ask for?”</i></div>')
    for role, text in st.session_state.chat:
        with st.chat_message(role, avatar="✨" if role == "assistant" else None):
            st.markdown(text)
    question = st.chat_input("Ask about the job market…")
    if question:
        st.session_state.chat.append(("user", question))
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant", avatar="✨"), st.spinner("Searching postings…"):
            try:
                from rag.chat import answer

                reply = answer(question)
            except KeyError:
                reply = "No Groq key found. Add `GROQ_API_KEY=...` to your `.env` file, then restart the dashboard."
            except Exception as exc:  # noqa: BLE001
                reply = f"I couldn't answer that: **{type(exc).__name__}**: {str(exc)[:300]}"
            st.markdown(reply)
        st.session_state.chat.append(("assistant", reply))

# --------------------------------------------------------------------------------------------------- health
elif page == "health":
    ui.page_header("Operations", "Pipeline health", "Drift checks that decide when forecasts get retrained.")
    row = safe(data.fetch_latest_drift)
    if row is None:
        ui.empty_state("⛨", "No drift checks have run yet. Run python -m monitoring.drift_check")
    else:
        as_of, js, ratio, skill_drift, forecast_drift = row
        ui.html(ui.status_pill("bad" if (skill_drift or forecast_drift) else "ok", data.drift_summary(row)))
        st.markdown("<br>", unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        c1.markdown(ui.kpi("Skill-mix divergence", "n/a" if js is None else f"{js:.3f}", "alert above 0.15",
                           "down" if skill_drift else "muted"), unsafe_allow_html=True)
        c2.markdown(ui.kpi("Forecast error ratio", "n/a" if ratio is None else f"{ratio:.2f}×", "alert above 1.5×",
                           "down" if forecast_drift else "muted", glow=ui.VIOLET), unsafe_allow_html=True)
        c3.markdown(ui.kpi("Last check", str(as_of), glow=ui.AMBER), unsafe_allow_html=True)
