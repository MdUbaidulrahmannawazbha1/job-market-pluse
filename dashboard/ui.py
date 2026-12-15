"""Visual layer: global CSS, reusable HTML components and the Altair chart theme."""
from __future__ import annotations

from html import escape

import altair as alt
import streamlit as st

CYAN, VIOLET, GREEN, RED, AMBER = "#22D3EE", "#8B5CF6", "#34D399", "#F87171", "#FBBF24"
MUTED, GRID = "#8A96AD", "rgba(148,163,184,0.12)"
PALETTE = [CYAN, VIOLET, GREEN, AMBER, "#F472B6", "#60A5FA", RED, "#A3E635"]

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');

html, body, [class*="css"], .stMarkdown, p, label, input, textarea { font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif; }
.stApp {
  background:
    radial-gradient(1200px 600px at 85% -10%, rgba(139,92,246,0.16), transparent 60%),
    radial-gradient(900px 500px at -10% 10%, rgba(34,211,238,0.10), transparent 55%),
    #070B14;
}
.block-container { padding-top: 2.2rem; max-width: 1320px; }
header[data-testid="stHeader"] { background: transparent; }
#MainMenu, footer, [data-testid="stDeployButton"] { visibility: hidden; }

/* sidebar */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0B1222 0%, #070B14 100%);
  border-right: 1px solid rgba(148,163,184,0.10);
}
section[data-testid="stSidebar"] [data-testid="stRadioOption"] {
  padding: 10px 14px; border-radius: 12px; margin-bottom: 4px; width: 100%;
  border: 1px solid transparent; transition: all .15s ease;
}
section[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover { background: rgba(34,211,238,0.06); }
section[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] {
  background: linear-gradient(90deg, rgba(34,211,238,0.16), rgba(139,92,246,0.10));
  border: 1px solid rgba(34,211,238,0.35);
}
section[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:first-child { display: none; }
section[data-testid="stSidebar"] [data-testid="stRadioOption"] p { font-size: 15px; font-weight: 500; }
section[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p { color: #F1F5FF; }

.brand { display:flex; align-items:center; gap:10px; margin: 4px 0 22px 2px; }
.brand-mark {
  width: 34px; height: 34px; border-radius: 10px;
  background: conic-gradient(from 200deg, #22D3EE, #8B5CF6, #22D3EE);
  box-shadow: 0 0 22px rgba(34,211,238,0.45);
}
.brand-name { font-family:'Space Grotesk', 'Inter', system-ui, 'Segoe UI', sans-serif; font-weight:700; font-size:20px; letter-spacing:.5px; color:#F1F5FF; }
.brand-sub { font-size:11px; color:#8A96AD; letter-spacing:2.5px; text-transform:uppercase; margin-top:-3px; }

/* page header */
.page-eyebrow { color:#22D3EE; font-size:12px; letter-spacing:3px; text-transform:uppercase; font-weight:600; }
.page-title {
  font-family:'Space Grotesk', 'Inter', system-ui, 'Segoe UI', sans-serif; font-size:38px; font-weight:700; line-height:1.15; margin:4px 0 6px;
  background: linear-gradient(90deg, #F1F5FF 30%, #A5B4FC 70%, #67E8F9);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}
.page-sub { color:#8A96AD; font-size:15px; margin-bottom:26px; }

/* glass cards */
.card {
  background: linear-gradient(180deg, rgba(20,29,51,0.72), rgba(12,18,34,0.72));
  border: 1px solid rgba(148,163,184,0.12); border-radius: 18px; padding: 20px 22px;
  box-shadow: 0 10px 30px rgba(0,0,0,0.25), inset 0 1px 0 rgba(255,255,255,0.03);
  backdrop-filter: blur(10px);
}
.kpi { position: relative; overflow: hidden; height: 132px; }
.kpi::after {
  content:""; position:absolute; inset:auto -30% -60% auto; width:160px; height:160px; border-radius:50%;
  background: radial-gradient(circle, var(--glow) 0%, transparent 70%); opacity:.35;
}
.kpi-label { color:#8A96AD; font-size:12px; letter-spacing:1.6px; text-transform:uppercase; font-weight:600; }
.kpi-value { font-family:'Space Grotesk', 'Inter', system-ui, 'Segoe UI', sans-serif; font-size:34px; font-weight:700; color:#F1F5FF; margin-top:6px; }
.kpi-delta { font-size:13px; margin-top:2px; font-weight:500; }
.section-title { font-family:'Space Grotesk', 'Inter', system-ui, 'Segoe UI', sans-serif; font-size:18px; font-weight:600; color:#E6EDF7; margin: 8px 0 12px; }

/* status pill */
.pill { display:inline-flex; align-items:center; gap:8px; padding:6px 14px; border-radius:999px; font-size:13px; font-weight:600; }
.pill .dot { width:8px; height:8px; border-radius:50%; box-shadow:0 0 10px currentColor; background: currentColor; }
.pill-ok { color:#34D399; background:rgba(52,211,153,0.10); border:1px solid rgba(52,211,153,0.35); }
.pill-bad { color:#F87171; background:rgba(248,113,113,0.10); border:1px solid rgba(248,113,113,0.35); }
.pill-idle { color:#8A96AD; background:rgba(148,163,184,0.08); border:1px solid rgba(148,163,184,0.25); }

/* skill rows */
.trend-row { display:flex; align-items:center; gap:14px; padding:11px 2px; border-bottom:1px solid rgba(148,163,184,0.08); }
.trend-rank { width:26px; color:#5B6780; font-family:'Space Grotesk', 'Inter', system-ui, 'Segoe UI', sans-serif; font-weight:600; }
.trend-skill { flex:1; font-weight:600; color:#E6EDF7; text-transform: capitalize; }
.trend-count { color:#8A96AD; font-size:13px; width:90px; text-align:right; }
.trend-growth { width:84px; text-align:right; font-family:'Space Grotesk', 'Inter', system-ui, 'Segoe UI', sans-serif; font-weight:700; }

/* job cards */
.job { display:flex; gap:20px; align-items:flex-start; margin-bottom:14px; transition: border-color .15s, transform .15s; }
.job:hover { border-color: rgba(34,211,238,0.40); transform: translateY(-1px); }
.ring {
  flex: 0 0 74px; height:74px; border-radius:50%; display:grid; place-items:center;
  background: conic-gradient(var(--c) calc(var(--p) * 1%), rgba(148,163,184,0.12) 0);
}
.ring-inner { width:60px; height:60px; border-radius:50%; background:#0C1222; display:grid; place-items:center;
  font-family:'Space Grotesk', 'Inter', system-ui, 'Segoe UI', sans-serif; font-weight:700; font-size:18px; color:#F1F5FF; }
.job-body { flex:1; min-width:0; }
.job-title { font-family:'Space Grotesk', 'Inter', system-ui, 'Segoe UI', sans-serif; font-size:18px; font-weight:600; color:#F1F5FF; }
.job-meta { color:#8A96AD; font-size:13px; margin:3px 0 10px; }
.badge { display:inline-block; padding:2px 10px; border-radius:6px; font-size:11px; font-weight:700; letter-spacing:1px;
  text-transform:uppercase; background:rgba(139,92,246,0.15); color:#C4B5FD; border:1px solid rgba(139,92,246,0.35); margin-left:8px; }
.chip { display:inline-block; padding:3px 11px; border-radius:999px; font-size:12px; font-weight:500; margin:0 6px 6px 0; }
.chip-have { background:rgba(52,211,153,0.12); color:#6EE7B7; border:1px solid rgba(52,211,153,0.30); }
.chip-miss { background:transparent; color:#FCA5A5; border:1px dashed rgba(248,113,113,0.45); }
.job-link { display:inline-block; margin-top:6px; padding:7px 16px; border-radius:10px; font-size:13px; font-weight:600;
  color:#070B14 !important; text-decoration:none !important; background: linear-gradient(90deg, #22D3EE, #8B5CF6); }
.empty { text-align:center; padding:48px 20px; color:#8A96AD; }
.empty-icon { font-size:40px; margin-bottom:8px; }

/* inputs */
.stTextInput input, .stTextArea textarea {
  background: rgba(12,18,34,0.85) !important; border-radius: 12px !important; border: 1px solid rgba(148,163,184,0.18) !important;
}
.stTextInput input:focus, .stTextArea textarea:focus { border-color: rgba(34,211,238,0.6) !important; box-shadow: 0 0 0 3px rgba(34,211,238,0.12) !important; }
.stButton button, .stFormSubmitButton button {
  border-radius: 12px; font-weight: 600; border: 1px solid rgba(34,211,238,0.4);
  background: linear-gradient(90deg, rgba(34,211,238,0.18), rgba(139,92,246,0.18));
}
[data-testid="stExpander"] { border-radius: 16px; border: 1px solid rgba(148,163,184,0.12); background: rgba(12,18,34,0.55); }
[data-testid="stChatMessage"] { background: rgba(14,21,38,0.7); border: 1px solid rgba(148,163,184,0.10); border-radius: 16px; }
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def brand() -> None:
    html(
        '<div class="brand"><div class="brand-mark"></div><div>'
        '<div class="brand-name">PULSE</div><div class="brand-sub">Job market intelligence</div></div></div>'
    )


def page_header(eyebrow: str, title: str, subtitle: str) -> None:
    html(
        f'<div class="page-eyebrow">{escape(eyebrow)}</div><div class="page-title">{escape(title)}</div>'
        f'<div class="page-sub">{escape(subtitle)}</div>'
    )


def kpi(label: str, value: str, delta: str = "", tone: str = "muted", glow: str = CYAN) -> str:
    color = {"up": GREEN, "down": RED, "muted": MUTED}.get(tone, MUTED)
    delta_html = f'<div class="kpi-delta" style="color:{color}">{escape(delta)}</div>' if delta else ""
    return (
        f'<div class="card kpi" style="--glow:{glow}"><div class="kpi-label">{escape(label)}</div>'
        f'<div class="kpi-value">{escape(value)}</div>{delta_html}</div>'
    )


def status_pill(state: str, text: str) -> str:
    return f'<span class="pill pill-{state}"><span class="dot"></span>{escape(text)}</span>'


def section(title: str) -> None:
    html(f'<div class="section-title">{escape(title)}</div>')


def empty_state(icon: str, message: str) -> None:
    html(f'<div class="card empty"><div class="empty-icon">{icon}</div>{escape(message)}</div>')


def growth_text(growth_pct: float | None) -> tuple[str, str]:
    if growth_pct is None:
        return "NEW", VIOLET
    if growth_pct > 0:
        return f"▲ {growth_pct:.0f}%", GREEN
    if growth_pct < 0:
        return f"▼ {abs(growth_pct):.0f}%", RED
    return "0%", MUTED


def trend_rows(ranked: list[dict]) -> str:
    rows = []
    for i, r in enumerate(ranked, 1):
        text, color = growth_text(r["growth_pct"])
        rows.append(
            f'<div class="trend-row"><div class="trend-rank">{i:02d}</div>'
            f'<div class="trend-skill">{escape(r["skill"])}</div>'
            f'<div class="trend-count">{r["count_7d"]} posts</div>'
            f'<div class="trend-growth" style="color:{color}">{text}</div></div>'
        )
    return '<div class="card">' + "".join(rows) + "</div>"


def score_color(score: float) -> str:
    return GREEN if score >= 70 else CYAN if score >= 45 else AMBER if score >= 25 else RED


def job_card(score: float, title: str, company: str, location: str, source: str, url: str,
             matched: tuple[str, ...], missing: tuple[str, ...]) -> str:
    have = "".join(f'<span class="chip chip-have">✓ {escape(s)}</span>' for s in matched)
    miss = "".join(f'<span class="chip chip-miss">+ {escape(s)}</span>' for s in missing)
    safe_url = url if url.startswith(("http://", "https://")) else ""
    link = f'<a class="job-link" href="{escape(safe_url)}" target="_blank" rel="noopener">View posting ↗</a>' if safe_url else ""
    return (
        f'<div class="card job"><div class="ring" style="--p:{max(0.0, min(100.0, score)):.0f};--c:{score_color(score)}">'
        f'<div class="ring-inner">{score:.0f}</div></div><div class="job-body">'
        f'<div class="job-title">{escape(title)}<span class="badge">{escape(source)}</span></div>'
        f'<div class="job-meta">{escape(company)} · {escape(location)}</div>'
        f'<div>{have}{miss}</div>{link}</div></div>'
    )


def _dark_theme() -> dict:
    return {
        "config": {
            "background": "transparent",
            "view": {"stroke": "transparent"},
            "font": "Inter, Segoe UI, system-ui, sans-serif",
            "axis": {"labelColor": MUTED, "titleColor": MUTED, "gridColor": GRID, "domainColor": GRID,
                     "tickColor": GRID, "labelFontSize": 12, "titleFontWeight": 500},
            "legend": {"labelColor": "#C7D2E4", "titleColor": MUTED, "orient": "bottom"},
            "range": {"category": PALETTE},
        }
    }


alt.themes.register("pulse_dark", _dark_theme)
alt.themes.enable("pulse_dark")
