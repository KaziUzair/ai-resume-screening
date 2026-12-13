"""
TalentIQ - AI-Based Resume Screening & Candidate Ranking System.

Interactive Streamlit dashboard: upload resumes, define job requirements,
match with NLP + scikit-learn, rank and shortlist candidates automatically.
"""

import re
from datetime import datetime
from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from config import (
    ALLOWED_EXTENSIONS,
    APP_NAME,
    APP_VERSION,
    MAX_FILE_SIZE_MB,
    SHORTLIST_THRESHOLD,
    UPLOAD_FOLDER,
)
from database import repository as repo
from modules.bulk_intake import extract_zip, results_from_csv
from modules.email_invite import (
    INVITE_THRESHOLD,
    build_interview_invite,
    build_mailto_link,
    send_interview_invite_email,
)
from modules.interview_prep import (
    chat_jd_copilot,
    generate_interview_questions,
    generate_jd_questions,
)
from modules.jd_parser import parse_job_description
from modules.job_matcher import JobProfile
from modules.report import build_excel_report
from modules.screening import rank_results, screen_resumes
from modules.skills import all_skill_names, extract_skills, find_skill_spans
from modules.talent_search import search_candidates

# --------------------------------------------------------------------------
# Page setup
# --------------------------------------------------------------------------

st.set_page_config(
    page_title=f"{APP_NAME} | Resume Screening",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

STYLE_PATH = Path(__file__).resolve().parent / "assets" / "style.css"
if STYLE_PATH.exists():
    st.markdown(f"<style>{STYLE_PATH.read_text(encoding='utf-8')}</style>",
                unsafe_allow_html=True)


@st.cache_resource(show_spinner=False)
def ensure_database():
    return repo.initialise_database()


db_ready, db_message = ensure_database()

PAGES = {
    "Dashboard": "📊  Dashboard",
    "Screen Resumes": "📄  Screen Resumes",
    "Job Descriptions": "💼  Job Descriptions",
    "Candidate Rankings": "🏆  Candidate Rankings",
    "Compare Candidates": "🔀  Compare Candidates",
    "Talent Search": "🔎  Talent Search",
    "HR Question Studio": "💬  HR Question Studio",
}

COMPONENT_LABELS = {
    "skills": "Skill match",
    "keywords": "Keyword match",
    "semantic": "Semantic similarity",
    "experience": "Experience fit",
    "education": "Education fit",
}

DEMO_JOB = {
    "title": "AI / ML Engineer",
    "company": "TalentIQ Demo",
    "description": (
        "We are hiring an AI/ML Engineer to build and deploy machine learning "
        "solutions. The candidate will work on data preprocessing, feature "
        "engineering, model training and evaluation using Python, Pandas, NumPy "
        "and Scikit-learn. Experience with NLP, Large Language Models, Flask or "
        "FastAPI, SQL databases and Streamlit dashboards is a plus. Strong "
        "problem solving, communication and teamwork skills are required."
    ),
    "required_skills": "Python, Machine Learning, NLP, Scikit-learn, Pandas, NumPy, SQL, Streamlit",
    "min_experience": 0.0,
    "education": "Bachelor's degree in Computer Science or related field",
}


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def esc(value):
    return escape(str(value if value is not None else ""))


def html(markup):
    st.markdown(markup, unsafe_allow_html=True)


def goto(page):
    st.session_state["goto"] = page
    st.rerun()


def fmt_years(value):
    if value is None:
        return "Not stated"
    return f"{float(value):g} yrs"


def recommendation_for(score):
    if score >= 75:
        return "Strong match"
    if score >= 60:
        return "Good match"
    if score >= 45:
        return "Potential"
    return "Not suitable"


def safe_filename(name):
    stem = Path(name).stem
    suffix = Path(name).suffix.lower()
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem)[:80] or "resume"
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    return f"{stem}_{stamp}{suffix}"


def store_upload(uploaded_file):
    if Path(uploaded_file.name).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported format. Upload a PDF or DOCX file.")

    data = uploaded_file.getbuffer()
    if len(data) > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise ValueError(f"File exceeds the {MAX_FILE_SIZE_MB} MB limit.")

    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    target = UPLOAD_FOLDER / safe_filename(uploaded_file.name)
    target.write_bytes(data)
    return target


def page_head(title, subtitle, eyebrow="TALENTIQ"):
    html(
        f'<div class="page-head fade-in">'
        f'<div class="eyebrow">{esc(eyebrow)}</div>'
        f"<h1>{esc(title)}</h1><p>{esc(subtitle)}</p></div>"
    )


def stat_card(icon, label, value, sub="", tone=""):
    html(
        f'<div class="stat-card fade-in">'
        f'<div class="stat-icon {tone}">{icon}</div><div>'
        f'<div class="stat-label">{esc(label)}</div>'
        f'<div class="stat-value">{esc(value)}</div>'
        f'<div class="stat-sub">{esc(sub)}</div>'
        f"</div></div>"
    )


def ring_html(score, size=86):
    score = max(0.0, min(100.0, float(score or 0)))
    small = size < 72
    label = "" if small else "<span>match</span>"
    ring_class = "ring small" if small else "ring"
    return (
        f'<div class="{ring_class}" style="--p:{score:.1f};--size:{size}px">'
        f'<div class="ring-inner"><b>{score:.0f}%</b>{label}</div></div>'
    )


def pills(items, css_class=""):
    if not items:
        return '<span class="pill muted">None</span>'
    return "".join(f'<span class="pill {css_class}">{esc(item)}</span>' for item in items)


def highlighted_resume(text, skills):
    """Resume text as HTML with matched skills highlighted."""
    text = text or "Resume text not available."
    spans = find_skill_spans(text, skills or [])

    if not spans:
        return f'<div class="resume-view">{esc(text)}</div>'

    parts = []
    cursor = 0
    for start, end, skill in spans:
        parts.append(esc(text[cursor:start]))
        parts.append(f'<mark title="{esc(skill)}">{esc(text[start:end])}</mark>')
        cursor = end
    parts.append(esc(text[cursor:]))

    return '<div class="resume-view">' + "".join(parts) + "</div>"


def candidate_insights(candidate):
    """Rule-based strengths and risks shown on the profile."""
    matched = candidate.get("matched_skills") or []
    missing = candidate.get("missing_skills") or []
    total = len(matched) + len(missing)
    insights = []

    if total:
        ratio = len(matched) / total
        if ratio >= 0.75:
            insights.append(("✅", f"Strong requirement coverage — {len(matched)} of "
                             f"{total} required skills matched."))
        elif ratio >= 0.4:
            insights.append(("⚖️", f"Partial requirement coverage — {len(matched)} of "
                             f"{total} required skills matched."))
        else:
            insights.append(("⚠️", f"Limited coverage — only {len(matched)} of "
                             f"{total} required skills matched."))

    if missing:
        listed = ", ".join(missing[:5])
        if len(missing) > 5:
            listed += "…"
        insights.append(("🔍", f"Skill gaps: {listed}."))

    required_years = float(candidate.get("experience_required") or 0)
    years = candidate.get("experience_years")
    if required_years:
        if years is not None and float(years) >= required_years:
            insights.append(("📈", f"{float(years):g} yrs experience meets the "
                             f"{required_years:g} yr requirement."))
        else:
            insights.append(("📉", f"Below the {required_years:g} yr experience "
                             f"requirement ({fmt_years(years)})."))

    if candidate.get("degree_required"):
        insights.append(("🎓", f"Degree: {candidate.get('candidate_degree') or 'not detected'}"
                         f" · required: {candidate['degree_required']}."))

    return insights


def search_candidate_view(item):
    """Map a talent-search hit to the profile view used by the dialog."""
    score = float(item.get("search_score") or 0)
    coverage = float(item.get("skill_coverage") or 0)
    semantic = float(item.get("semantic_similarity") or 0)

    return {
        **item,
        "match_score": score,
        "recommendation": recommendation_for(score),
        "component_scores": {"skills": coverage, "semantic": semantic},
        "score_breakdown": {
            "skills": {"score": coverage, "weight": 55},
            "semantic": {"score": semantic, "weight": 45},
        },
        "required_skills": item.get("query_skills") or [],
    }


_SKILL_NAMES = {name.lower() for name in all_skill_names()}


def display_name(candidate):
    """Prefer the parsed name; fall back to the filename when it is a skill."""
    name = (candidate.get("name") or "").strip()
    if name and name.lower() not in _SKILL_NAMES:
        return name

    stem = Path(candidate.get("filename") or "").stem
    stem = re.sub(r"^\d+[_\-\s]*", "", stem)
    stem = re.sub(r"[_\-\s]*(19|20)\d{6,8}$", "", stem)
    words = [
        word for word in re.split(r"[_\-\s]+", stem)
        if word and not word.isdigit()
        and word.lower() not in {"pdf", "docx", "resume", "cv", "final", "updated"}
    ]
    if words:
        return " ".join(words[:2]).title()

    return candidate.get("filename") or "Candidate"


def initials(name):
    parts = [part for part in re.split(r"\s+", str(name or "").strip()) if part]
    if not parts:
        return "?"
    letters = parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")
    return letters.upper()


def candidate_card_html(candidate):
    name = display_name(candidate)
    score = float(candidate.get("match_score") or 0)
    matched = candidate.get("matched_skills") or []
    missing = candidate.get("missing_skills") or []
    return (
        '<div class="cand-card fade-in">'
        '<div class="cand-top">'
        f'<div class="avatar">{esc(initials(name))}</div>'
        "<div>"
        f'<div class="cand-name">{esc(name)}</div>'
        f'<div class="cand-role">{esc(candidate.get("predicted_category") or "Unclassified")}'
        f' · {esc(fmt_years(candidate.get("experience_years")))}</div>'
        "</div>"
        f'<span class="rank-badge">#{candidate.get("rank", "—")}</span>'
        "</div>"
        '<div class="cand-score">'
        f'{ring_html(score, 58)}'
        f'<div class="cand-stats"><span><b>{len(matched)}</b> skill{"" if len(matched) == 1 else "s"} matched</span>'
        f'<span><b>{len(missing)}</b> missing</span></div>'
        "</div>"
        f'<div class="cand-skills">{pills(matched[:3])}</div>'
        "</div>"
    )


def empty_state(icon, title, text):
    html(
        f'<div class="empty fade-in"><div class="icon">{icon}</div>'
        f"<h3>{esc(title)}</h3><p>{esc(text)}</p></div>"
    )


def score_bars(component_scores, breakdown):
    rows = ""
    for key, label in COMPONENT_LABELS.items():
        if key not in component_scores:
            continue
        value = max(0.0, min(100.0, float(component_scores[key])))
        weight = (breakdown.get(key) or {}).get("weight", 0)
        rows += (
            '<div class="bar-row">'
            f'<div class="bar-top"><span>{esc(label)}</span><span>{value:.0f}%</span></div>'
            f'<div class="bar"><i style="width:{value:.1f}%"></i></div>'
            f'<div class="bar-w">weight {weight:g}%</div>'
            "</div>"
        )
    html(f'<div class="bars">{rows}</div>')


# --------------------------------------------------------------------------
# Data helpers
# --------------------------------------------------------------------------

def candidate_components(candidate):
    components = candidate.get("component_scores") or {}
    if components:
        return {key: float(value) for key, value in components.items()}

    breakdown = candidate.get("breakdown") or {}
    return {
        key: float(value["score"])
        for key, value in breakdown.items()
        if isinstance(value, dict) and value.get("score") is not None
    }


def candidate_breakdown(candidate):
    if candidate.get("score_breakdown"):
        return candidate["score_breakdown"]
    return candidate.get("breakdown") or {}


def results_frame(results):
    rows = []
    for item in results:
        rows.append(
            {
                "Rank": item.get("rank"),
                "Candidate": display_name(item),
                "Email": item.get("email") or "—",
                "Match %": float(item.get("match_score") or 0),
                "Verdict": item.get("recommendation")
                or recommendation_for(float(item.get("match_score") or 0)),
                "Shortlisted": bool(item.get("shortlisted")),
                "Skills": (
                    f"{len(item.get('matched_skills') or [])}/"
                    f"{len(item.get('matched_skills') or []) + len(item.get('missing_skills') or [])}"
                    if (item.get("matched_skills") or item.get("missing_skills"))
                    else "—"
                ),
            }
        )
    return pd.DataFrame(rows)


def export_frame(results):
    frame = results_frame(results)
    frame = frame.rename(columns={"Verdict": "Recommendation"})
    frame["Category"] = [item.get("predicted_category") or "" for item in results]
    frame["Experience"] = [fmt_years(item.get("experience_years")) for item in results]
    frame["Matched skills"] = [
        ", ".join(item.get("matched_skills") or []) for item in results
    ]
    frame["Missing skills"] = [
        ", ".join(item.get("missing_skills") or []) for item in results
    ]
    frame["Soft skills"] = [
        ", ".join(item.get("soft_skills") or []) for item in results
    ]
    frame["File"] = [item.get("filename") for item in results]
    return frame


def ranking_table(results):
    if not results:
        empty_state("🔍", "No candidates match these filters",
                    "Loosen the score threshold or clear the search to see more results.")
        return

    frame = results_frame(results)
    st.dataframe(
        frame,
        hide_index=True,
        width="stretch",
        column_config={
            "Rank": st.column_config.NumberColumn(width="small"),
            "Candidate": st.column_config.TextColumn(width="medium"),
            "Email": st.column_config.TextColumn(width="medium"),
            "Match %": st.column_config.ProgressColumn(
                "Match %", min_value=0, max_value=100, format="%.1f%%",
                width="medium",
            ),
            "Verdict": st.column_config.TextColumn(width="small"),
            "Shortlisted": st.column_config.CheckboxColumn("Shortlisted", width="small"),
            "Skills": st.column_config.TextColumn("Skills", width="small"),
        },
        height=min(560, 46 + 35 * len(frame)),
    )


def style_figure(fig, height=320, legend=False, title=None):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
        margin=dict(l=8, r=8, t=44 if title else 16, b=8),
        showlegend=legend,
        font=dict(family="Inter, Segoe UI, sans-serif", size=12, color="#93A3BC"),
        title=dict(text=title or "", font=dict(size=14, color="#E8EEF9")),
        legend=dict(orientation="h", y=-0.15, x=0.5, xanchor="center"),
    )
    return fig


def radar_figure(candidates):
    fig = go.Figure()
    colors = ["#22D3EE", "#8B5CF6", "#34D399", "#FBBF24", "#F472B6"]

    for index, candidate in enumerate(candidates):
        components = candidate_components(candidate)
        keys = [key for key in COMPONENT_LABELS if key in components]
        if len(keys) < 3:
            continue

        values = [components[key] for key in keys] + [components[keys[0]]]
        labels = [COMPONENT_LABELS[key] for key in keys] + [COMPONENT_LABELS[keys[0]]]

        fig.add_trace(
            go.Scatterpolar(
                r=values,
                theta=labels,
                fill="toself",
                name=display_name(candidate) or "Candidate",
                line=dict(color=colors[index % len(colors)], width=2),
                opacity=0.5,
            )
        )

    fig.update_layout(
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(range=[0, 100], showline=False, gridcolor="#223049",
                            tickfont=dict(size=9, color="#93A3BC")),
            angularaxis=dict(gridcolor="#223049",
                             tickfont=dict(size=10, color="#93A3BC")),
        ),
        height=380,
        margin=dict(l=40, r=40, t=20, b=30),
        paper_bgcolor="rgba(0,0,0,0)",
        showlegend=True,
        legend=dict(orientation="h", y=-0.1, x=0.5, xanchor="center"),
        font=dict(family="Inter, Segoe UI, sans-serif", size=11, color="#93A3BC"),
    )
    return fig


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------

if "goto" in st.session_state:
    st.session_state["nav"] = st.session_state.pop("goto")

st.session_state.setdefault("nav", "Dashboard")
st.session_state.setdefault("results", [])
st.session_state.setdefault("screened_job_id", None)

status_html = (
    '<div class="status-pill"><span class="dot"></span>MySQL connected</div>'
    if db_ready
    else '<div class="status-pill off"><span class="dot"></span>MySQL offline</div>'
)
html(
    '<div class="topbar-head">'
    '<div class="brand">'
    '<div class="brand-mark">T</div>'
    '<div><div class="brand-name">TalentIQ</div>'
    '<div class="brand-sub">AI RECRUITMENT SUITE</div></div></div>'
    + status_html
    + "</div>"
)
if not db_ready:
    st.caption(db_message)

threshold = int(SHORTLIST_THRESHOLD)

page = st.radio(
    "Navigation",
    list(PAGES.keys()),
    format_func=lambda key: PAGES[key],
    key="nav",
    label_visibility="collapsed",
    horizontal=True,
)
html('<div class="topbar-rule"></div>')

stats = repo.dashboard_stats() if db_ready else {
    "jobs": 0, "candidates": 0, "screenings": 0, "shortlisted": 0, "avg_score": 0.0
}


# --------------------------------------------------------------------------
# Candidate detail (shared)
# --------------------------------------------------------------------------

def render_candidate_detail(candidate, allow_shortlist=False):
    name = display_name(candidate)
    score = float(candidate.get("match_score") or 0)
    components = candidate_components(candidate)
    breakdown = candidate_breakdown(candidate)

    with st.container(border=True):
        head_left, head_right = st.columns([3, 1])
        with head_left:
            st.markdown(f"#### {name}")
            st.caption(
                f"{candidate.get('email') or 'No email'} · "
                f"{candidate.get('phone') or 'No phone'} · "
                f"{candidate.get('filename') or ''}"
            )
            meta = (
                f"**Predicted category:** {candidate.get('predicted_category') or '—'}  \n"
                f"**Experience:** {fmt_years(candidate.get('experience_years'))}  \n"
                f"**Degree:** {candidate.get('candidate_degree') or '—'}"
            )
            st.markdown(meta)
        with head_right:
            html(ring_html(score, 108))
            st.caption(
                f"{candidate.get('recommendation') or recommendation_for(score)} · "
                f"{'Shortlisted' if candidate.get('shortlisted') else 'Not shortlisted'}"
            )
            if allow_shortlist and candidate.get("screening_id"):
                is_short = bool(candidate.get("shortlisted"))
                if st.button(
                    "Remove from shortlist" if is_short else "Shortlist candidate",
                    type="primary" if not is_short else "secondary",
                    key=f"toggle_{candidate['screening_id']}",
                    width="stretch",
                ):
                    if repo.set_shortlisted(candidate["screening_id"], not is_short):
                        st.toast("Shortlist updated")
                        st.rerun()

        # Interview Invitation Box for Candidates > 60%
        if score > INVITE_THRESHOLD:
            cand_email = (candidate.get("email") or "").strip()
            cand_id = str(
                candidate.get("screening_id")
                or cand_email
                or candidate.get("filename")
                or name
            )
            sent_flag_key = f"invite_sent_{cand_id}"

            st.success(
                f"✅ Qualified for Interview ({score:.1f}% > {INVITE_THRESHOLD:.0f}% threshold)"
            )
            with st.expander(
                "✉️ Send Interview Invitation",
                expanded=not st.session_state.get(sent_flag_key, False),
            ):
                inv_cols = st.columns(3)
                with inv_cols[0]:
                    recipient_email = st.text_input(
                        "Candidate Email",
                        value=cand_email,
                        key=f"inv_email_{cand_id}",
                        placeholder="candidate@email.com",
                    )
                with inv_cols[1]:
                    interview_date = st.text_input(
                        "Proposed Date / Window",
                        value="Next Tuesday or Wednesday, 11:00 AM",
                        key=f"inv_date_{cand_id}",
                    )
                with inv_cols[2]:
                    interview_mode = st.selectbox(
                        "Interview Mode",
                        ["Google Meet / Video Call", "In-Person Office Round", "Phone Screen"],
                        key=f"inv_mode_{cand_id}",
                    )

                invite_candidate = {**candidate, "name": name, "final_score": score}
                subj, body = build_interview_invite(
                    invite_candidate,
                    job_title=candidate.get("job_title") or "",
                    interview_date=interview_date,
                    interview_mode=interview_mode,
                )
                edited_subj = st.text_input("Subject", value=subj, key=f"inv_subj_{cand_id}")
                edited_body = st.text_area(
                    "Email Message", value=body, height=170, key=f"inv_body_{cand_id}"
                )

                btn_cols = st.columns([1, 1])
                with btn_cols[0]:
                    if st.button(
                        "📨 Send Invitation Now",
                        type="primary",
                        key=f"inv_send_{cand_id}",
                        width="stretch",
                    ):
                        ok, info_msg = send_interview_invite_email(
                            recipient_email, edited_subj, edited_body
                        )
                        if ok:
                            st.session_state[sent_flag_key] = True
                            st.success(info_msg)
                        else:
                            st.warning(info_msg)
                with btn_cols[1]:
                    mailto_url = build_mailto_link(recipient_email, edited_subj, edited_body)
                    st.link_button("🌐 Open in Default Mail App", mailto_url, width="stretch")

        insights = candidate_insights(candidate)
        if insights:
            rows = "".join(
                f'<div class="insight"><span class="i">{icon}</span>'
                f"<span>{esc(text)}</span></div>"
                for icon, text in insights
            )
            html(f'<div class="insights">{rows}</div>')

        detail_tab, skills_tab, interview_tab, resume_tab = st.tabs(
            ["Score breakdown", "Skills", "Interview prep", "Resume"]
        )

        with detail_tab:
            bar_col, radar_col = st.columns([1.15, 1])
            with bar_col:
                score_bars(components, breakdown)
                if candidate.get("required_skills"):
                    st.caption(
                        "Required: " + ", ".join(candidate["required_skills"])
                    )
            with radar_col:
                if len([key for key in COMPONENT_LABELS if key in components]) >= 3:
                    st.plotly_chart(radar_figure([candidate]), width="stretch",
                                    key=f"radar_{name}_{score}")
                else:
                    st.info("Not enough components for a radar view.")

        with skills_tab:
            st.markdown("**Matched skills**")
            html(pills(candidate.get("matched_skills")))
            st.write("")
            st.markdown("**Missing skills**")
            html(pills(candidate.get("missing_skills"), "miss"))
            st.write("")
            st.markdown("**Technical skills detected**")
            html(pills(candidate.get("technical_skills")))
            st.write("")
            st.markdown("**Soft skills detected**")
            html(pills(candidate.get("soft_skills"), "soft"))

        with interview_tab:
            st.caption("Tailored questions generated from skill gaps and resume projects.")
            questions = candidate.get("interview_questions") or generate_interview_questions(
                candidate, job_title=candidate.get("job_title") or ""
            )
            for idx, item in enumerate(questions, start=1):
                with st.container(border=True):
                    st.markdown(f"**Q{idx}. [{item['type']}] — {item['topic']}**")
                    st.write(item["question"])

        with resume_tab:
            st.caption("Matched required skills are highlighted in green.")
            html(
                highlighted_resume(
                    candidate.get("resume_text"),
                    candidate.get("matched_skills"),
                )
            )


@st.dialog("Candidate profile", width="large")
def show_candidate_dialog(candidate, allow_shortlist=False):
    render_candidate_detail(candidate, allow_shortlist)


def render_cards(candidates, key_prefix, allow_shortlist=False):
    """Card grid of candidates with a profile dialog per card."""
    for start in range(0, len(candidates), 3):
        row = candidates[start:start + 3]
        columns = st.columns(3)

        for offset, (column, candidate) in enumerate(zip(columns, row)):
            with column:
                html(candidate_card_html(candidate))
                identity = (
                    candidate.get("screening_id")
                    or candidate.get("email")
                    or f"{start + offset}"
                )
                if st.button("View profile", key=f"{key_prefix}_card_{identity}",
                             width="stretch"):
                    show_candidate_dialog(candidate, allow_shortlist)

        st.write("")


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

def render_dashboard():
    html(
        '<div class="hero fade-in">'
        '<span class="chip">● <b>AI screening active</b></span>'
        '<h1>Hire smarter with <span>ranked intelligence.</span></h1>'
        "<p>Upload resumes, match them against job requirements with NLP and "
        "scikit-learn, then shortlist the strongest candidates in seconds.</p>"
        '<div><span class="chip">Python</span><span class="chip">scikit-learn</span>'
        '<span class="chip">spaCy</span><span class="chip">Streamlit</span>'
        '<span class="chip">MySQL</span></div></div>'
    )

    cards = st.columns(4)
    with cards[0]:
        stat_card("💼", "Job profiles", stats["jobs"], "Open roles")
    with cards[1]:
        stat_card("📄", "Resumes screened", stats["screenings"],
                  f"{stats['candidates']} candidates stored", "sky")
    with cards[2]:
        stat_card("✅", "Shortlisted", stats["shortlisted"],
                  f"Threshold {threshold}%", "green")
    with cards[3]:
        stat_card("🎯", "Average match", f"{stats['avg_score']:.1f}%",
                  "Across all screenings", "amber")

    rankings = repo.get_all_rankings() if db_ready else []

    if not rankings:
        st.write("")
        with st.container(border=True):
            st.markdown("#### No screening results yet")
            st.caption(
                "Create a job profile, upload resumes, and TalentIQ will rank "
                "every candidate against the requirements."
            )
            if st.button("＋ Create a job profile", type="primary"):
                goto("Job Descriptions")
            html(
                '<div class="steps">'
                '<div class="step"><span class="n">1</span><b>Add a job</b>'
                "<span>Paste the description and required skills.</span></div>"
                '<div class="step"><span class="n">2</span><b>Upload resumes</b>'
                "<span>PDF or DOCX files, analysed automatically.</span></div>"
                '<div class="step"><span class="n">3</span><b>Review the shortlist</b>'
                "<span>Ranked scores with matched and missing skills.</span></div>"
                "</div>"
            )
        return

    st.write("")
    chart_left, chart_right = st.columns(2)

    with chart_left:
        with st.container(border=True):
            scores = [float(row["match_score"]) for row in rankings]
            fig = go.Figure(
                go.Histogram(x=scores, nbinsx=10, marker_color="#8B5CF6")
            )
            fig.update_traces(marker_line_width=1, marker_line_color="#0E1626")
            fig.update_xaxes(title="Match score (%)", showgrid=False,
                             range=[0, 100])
            fig.update_yaxes(title="Candidates", showgrid=True,
                             gridcolor="#1E2A40", zeroline=False)
            st.plotly_chart(
                style_figure(fig, height=290, title="Match score distribution"),
                width="stretch",
            )

    with chart_right:
        with st.container(border=True):
            missing_counts = {}
            for row in rankings:
                for skill in row.get("missing_skills") or []:
                    missing_counts[skill] = missing_counts.get(skill, 0) + 1

            if missing_counts:
                gap = pd.DataFrame(
                    sorted(missing_counts.items(), key=lambda item: item[1],
                           reverse=True)[:8],
                    columns=["Skill", "Candidates"],
                )
                fig = px.bar(
                    gap.sort_values("Candidates"), x="Candidates", y="Skill",
                    orientation="h", text="Candidates",
                )
                fig.update_traces(marker_color="#22D3EE", textposition="outside")
                fig.update_xaxes(showgrid=True, gridcolor="#1E2A40",
                                 zeroline=False, dtick=1)
                fig.update_yaxes(showgrid=False, title=None)
                st.plotly_chart(
                    style_figure(fig, height=290, title="Top skill gaps"),
                    width="stretch",
                )
            else:
                st.markdown("#### Top skill gaps")
                st.caption("No missing skills recorded across current screenings.")

    top = sorted(rankings, key=lambda row: float(row["match_score"]), reverse=True)[:3]
    st.write("")
    st.markdown('<div class="section-title">Top candidates</div>'
                '<div class="section-sub">Highest match scores across all open roles</div>',
                unsafe_allow_html=True)

    columns = st.columns(len(top))
    medals = ["🥇", "🥈", "🥉"]
    for index, (column, candidate) in enumerate(zip(columns, top)):
        score = float(candidate.get("match_score") or 0)
        with column:
            html(
                '<div class="podium fade-in">'
                '<div class="top">'
                f'<span class="badge-rank">{medals[index]} Rank {index + 1}</span>'
                f"{ring_html(score, 62)}</div>"
                f'<div class="name">{esc(display_name(candidate))}</div>'
                f'<div class="role">{esc(candidate.get("job_title") or "—")} · '
                f'{esc(fmt_years(candidate.get("experience_years")))}</div>'
                f"<div>{pills((candidate.get('matched_skills') or [])[:3])}</div>"
                "</div>"
            )

    st.write("")
    st.markdown('<div class="section-title">Recent screenings</div>'
                '<div class="section-sub">Latest candidates scored by the engine</div>',
                unsafe_allow_html=True)
    recent = rankings[:12]
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Candidate": display_name(row),
                    "Job": row.get("job_title"),
                    "Match %": float(row["match_score"]),
                    "Shortlisted": bool(row["shortlisted"]),
                    "Screened": str(row.get("created_at") or ""),
                }
                for row in recent
            ]
        ),
        hide_index=True,
        width="stretch",
        column_config={
            "Match %": st.column_config.ProgressColumn(
                "Match %", min_value=0, max_value=100, format="%.1f%%"
            ),
            "Shortlisted": st.column_config.CheckboxColumn("Shortlisted"),
        },
    )

    if st.button("View full rankings →", key="dash_rankings"):
        goto("Candidate Rankings")


# --------------------------------------------------------------------------
# Screening
# --------------------------------------------------------------------------

def filter_candidates(results, search, status, min_score, sort_key):
    filtered = []
    for item in results:
        score = float(item.get("match_score") or 0)
        if score < min_score:
            continue
        if status == "Shortlisted" and not item.get("shortlisted"):
            continue
        if status == "Not shortlisted" and item.get("shortlisted"):
            continue
        haystack = " ".join(
            str(part)
            for part in [
                item.get("name"),
                item.get("email"),
                item.get("predicted_category"),
                " ".join(item.get("technical_skills") or []),
                " ".join(item.get("soft_skills") or []),
                item.get("filename"),
            ]
            if part
        ).lower()
        if search and search.lower() not in haystack:
            continue
        filtered.append(item)

    if sort_key == "Experience":
        filtered.sort(key=lambda item: item.get("experience_years") or 0, reverse=True)
    elif sort_key == "Name":
        filtered.sort(key=lambda item: (item.get("name") or "").lower())
    else:
        filtered.sort(key=lambda item: float(item.get("match_score") or 0), reverse=True)

    return filtered


def results_controls(results, key_prefix):
    filter_cols = st.columns([2, 1.2, 1.2])
    with filter_cols[0]:
        search = st.text_input(
            "Search", placeholder="Search name, email or skill…",
            key=f"{key_prefix}_search", label_visibility="collapsed",
        )
    with filter_cols[1]:
        status = st.selectbox(
            "Status", ["All", "Shortlisted", "Not shortlisted"],
            key=f"{key_prefix}_status", label_visibility="collapsed",
        )
    with filter_cols[2]:
        sort_key = st.selectbox(
            "Sort", ["Match score", "Experience", "Name"],
            key=f"{key_prefix}_sort", label_visibility="collapsed",
        )

    min_score = st.slider(
        "Minimum match score", 0, 100, 0, step=5, key=f"{key_prefix}_score"
    )

    filtered = filter_candidates(results, search, status, min_score, sort_key)

    view_cols = st.columns([3, 1])
    with view_cols[0]:
        st.caption(f"Showing {len(filtered)} of {len(results)}")
    with view_cols[1]:
        view = st.segmented_control(
            "View", ["Table", "Cards"], default="Table",
            key=f"{key_prefix}_view", label_visibility="collapsed",
        ) or "Table"

    return filtered, view


def render_screening():
    page_head("Screen resumes", "Upload PDF or DOCX resumes and rank them against a "
              "job profile.", "SCREENING WORKSPACE")

    jobs = repo.list_jobs() if db_ready else []
    if not jobs:
        with st.container(border=True):
            empty_state("💼", "No job profile yet",
                        "Create a job description first — resumes are matched against "
                        "its skills, experience and education requirements.")
            if st.button("Create a job profile", type="primary"):
                goto("Job Descriptions")
        return

    labels = {
        f"{job['title']} · {job['company'] or 'No company'}": job for job in jobs
    }
    selected_label = st.selectbox("Job profile", list(labels.keys()),
                                  key="screen_job")
    selected = labels[selected_label]
    profile = JobProfile.from_row(selected)

    if not profile.required_skills and not profile.description.strip():
        st.warning(
            "This job profile has no skills or description yet. Add requirements "
            "in **Job Descriptions** for meaningful match scores."
        )

    with st.container(border=True):
        left, right = st.columns([1.4, 1])
        with left:
            html(f'<div class="section-title">{esc(profile.title)}</div>')
            html(
                f'<div class="section-sub">{esc(profile.company or "No company")} · '
                f'{len(profile.required_skills)} skills · '
                f'min {esc(fmt_years(profile.min_experience))} · '
                f'{esc(profile.education or "no degree requirement")}</div>'
            )
            html(f'<div>{pills(profile.required_skills[:12])}</div>')
            if profile.description:
                with st.expander("View full job description"):
                    st.write(profile.description)
        with right:
            uploaded_files = st.file_uploader(
                "Upload resumes", type=["pdf", "docx", "zip", "csv"],
                accept_multiple_files=True,
                help=f"PDF/DOCX up to {MAX_FILE_SIZE_MB} MB each · a ZIP of resumes "
                     "· or a CSV of candidates (name, email, skills, experience, "
                     "education, summary)",
            )
            use_classifier = st.toggle("Use ML category classifier", value=True)
            run = st.button("⚡  Analyse & rank candidates", type="primary",
                            disabled=not uploaded_files, width="stretch")

    if run and uploaded_files:
        paths, store_errors, csv_results = [], [], []
        for uploaded in uploaded_files:
            suffix = Path(uploaded.name).suffix.lower()
            try:
                if suffix == ".zip":
                    extracted, zip_errors = extract_zip(
                        uploaded, UPLOAD_FOLDER, MAX_FILE_SIZE_MB * 1024 * 1024
                    )
                    paths.extend(extracted)
                    store_errors.extend(zip_errors)
                elif suffix == ".csv":
                    rows, csv_errors = results_from_csv(
                        uploaded, profile, shortlist_threshold=threshold
                    )
                    csv_results.extend(rows)
                    store_errors.extend(csv_errors)
                else:
                    paths.append(store_upload(uploaded))
            except ValueError as error:
                store_errors.append({"filename": uploaded.name, "error": str(error)})

        screen_errors = []
        results = []
        if paths:
            progress = st.progress(0.0, text="Screening resumes…")

            def update_progress(fraction, index, total):
                progress.progress(min(1.0, fraction),
                                  text=f"Screening resumes… {index}/{total}")

            results, screen_errors = screen_resumes(
                paths, profile, shortlist_threshold=threshold,
                classify=use_classifier, progress_callback=update_progress,
            )
            progress.empty()

        results = rank_results(results + csv_results, shortlist_threshold=threshold)

        saved = 0
        if results and db_ready:
            for result in results:
                if repo.save_screening_result(profile.job_id, result):
                    saved += 1

        st.session_state.results = results
        st.session_state.screened_job_id = profile.job_id

        errors = store_errors + screen_errors
        if errors:
            st.warning(f"{len(errors)} file(s) could not be processed.")
            with st.expander("Show details"):
                for error in errors:
                    st.error(f"{error['filename']}: {error['error']}")

        if results:
            st.toast(f"Analysed {len(results)} resumes for {profile.title}")
            if saved:
                st.caption(f"{saved} result(s) saved to MySQL.")

    results = st.session_state.results
    if not results:
        return

    st.write("")
    result_job = next(
        (job for job in jobs if job["job_id"] == st.session_state.screened_job_id), None
    )
    active_job_title = (result_job or selected).get("title") or profile.title
    if result_job:
        html('<div class="section-title">Screening results · '
             f'{esc(result_job["title"])}</div>'
             f'<div class="section-sub">Threshold {threshold}% · '
             f'{len(results)} resumes analysed</div>')

    # Bulk Auto-Invite for Candidates > 60%
    qualified = [
        c for c in results
        if float(c.get("match_score") or 0) > INVITE_THRESHOLD and c.get("email")
    ]
    if qualified:
        if st.button(
            f"📨 Auto-Send Interview Invites to All {len(qualified)} Qualified Candidates (>{INVITE_THRESHOLD:.0f}%)",
            type="primary",
            key="bulk_invite_btn",
        ):
            sent_count = 0
            invite_errors = []
            for cand in qualified:
                invite_cand = {**cand, "name": display_name(cand), "final_score": cand.get("match_score")}
                s, b = build_interview_invite(invite_cand, job_title=active_job_title)
                ok, msg = send_interview_invite_email(cand["email"], s, b)
                if ok:
                    sent_count += 1
                else:
                    invite_errors.append(f"{display_name(cand)}: {msg}")
            if sent_count:
                st.success(f"Sent {sent_count} interview invitation(s)!")
            for err in invite_errors[:3]:
                st.warning(err)

    summary = st.columns(4)
    scores = [float(item["match_score"]) for item in results]
    with summary[0]:
        stat_card("📄", "Analysed", len(results), "Resumes processed")
    with summary[1]:
        stat_card("✅", "Shortlisted",
                  sum(1 for item in results if item["shortlisted"]),
                  f"At or above {threshold}%", "green")
    with summary[2]:
        stat_card("📈", "Average score", f"{sum(scores) / len(scores):.1f}%",
                  "Across this batch", "sky")
    with summary[3]:
        stat_card("🏅", "Top score", f"{max(scores):.1f}%",
                  "Best candidate", "amber")

    st.write("")
    top = sorted(results, key=lambda item: float(item["match_score"]), reverse=True)[:3]
    columns = st.columns(len(top))
    medals = ["🥇", "🥈", "🥉"]
    for index, (column, candidate) in enumerate(zip(columns, top)):
        with column:
            html(
                '<div class="podium fade-in"><div class="top">'
                f'<span class="badge-rank">{medals[index]} Rank {index + 1}</span>'
                f'{ring_html(float(candidate["match_score"]), 62)}</div>'
                f'<div class="name">{esc(display_name(candidate))}</div>'
                f'<div class="role">{esc(candidate.get("predicted_category") or "Unclassified")}'
                f' · {esc(fmt_years(candidate.get("experience_years")))}</div>'
                f'<div>{pills((candidate.get("matched_skills") or [])[:3])}</div></div>'
            )

    st.write("")
    filtered, view = results_controls(results, "screen")
    if view == "Cards":
        render_cards(filtered, "screen")
    else:
        ranking_table(filtered)

    st.download_button(
        "⬇️  Export results as CSV",
        data=export_frame(filtered).to_csv(index=False).encode("utf-8"),
        file_name="talentiq_screening_results.csv",
        mime="text/csv",
    )
    st.download_button(
        "📊  Export shortlist report (.xlsx)",
        data=build_excel_report(result_job or selected, filtered, threshold),
        file_name=f"talentiq_report_{profile.job_id}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    if filtered and view == "Table":
        st.write("")
        browser_col, compare_col = st.columns([1.6, 1])

        with browser_col:
            st.markdown('<div class="section-title">Candidate profile</div>',
                        unsafe_allow_html=True)
            options = {
                f"#{item.get('rank', '—')} · {item.get('name') or item.get('filename')}"
                f" · {float(item['match_score']):.1f}%": item
                for item in filtered
            }
            picked = st.selectbox("Inspect candidate", list(options.keys()),
                                  key="screen_detail")
            render_candidate_detail({**options[picked], "job_title": active_job_title})

        with compare_col:
            st.markdown('<div class="section-title">Compare candidates</div>'
                        '<div class="section-sub">Overlay up to three score profiles</div>',
                        unsafe_allow_html=True)
            names = {
                f"{item.get('name') or item.get('filename')} · "
                f"{float(item['match_score']):.0f}%": item
                for item in filtered
            }
            chosen = st.multiselect("Select candidates", list(names.keys())[:15],
                                    max_selections=3, label_visibility="collapsed")
            if len(chosen) >= 2:
                st.plotly_chart(
                    radar_figure([names[name] for name in chosen]),
                    width="stretch",
                )
            else:
                st.info("Select two or three candidates to compare their score profiles.")


# --------------------------------------------------------------------------
# Jobs
# --------------------------------------------------------------------------

def render_jobs():
    page_head("Job descriptions", "Define the skills, experience and education "
              "every resume is scored against.", "REQUIREMENTS")

    if st.button("✨ Load example AI/ML job"):
        for key in ("job_title", "job_company", "job_description", "job_skills",
                    "job_experience", "job_education"):
            st.session_state.pop(key, None)
        st.session_state["job_title"] = DEMO_JOB["title"]
        st.session_state["job_company"] = DEMO_JOB["company"]
        st.session_state["job_description"] = DEMO_JOB["description"]
        st.session_state["job_skills"] = DEMO_JOB["required_skills"]
        st.session_state["job_experience"] = DEMO_JOB["min_experience"]
        st.session_state["job_education"] = DEMO_JOB["education"]
        st.rerun()

    with st.container(border=True):
        st.markdown("#### Autofill from a job description")
        st.caption("Paste a posting and TalentIQ fills the title, skills, minimum "
                   "experience and education for you.")
        jd_text = st.text_area(
            "Job description to parse", key="jd_autofill_text", height=110,
            label_visibility="collapsed",
            placeholder="Paste the full job description here…",
        )
        if st.button("✨ Autofill fields", disabled=not jd_text.strip()):
            parsed = parse_job_description(jd_text)
            filled = []
            if parsed["title"]:
                st.session_state["job_title"] = parsed["title"]
                filled.append("title")
            if parsed["company"]:
                st.session_state["job_company"] = parsed["company"]
                filled.append("company")
            st.session_state["job_description"] = parsed["description"]
            if parsed["required_skills"]:
                st.session_state["job_skills"] = ", ".join(parsed["required_skills"])
                filled.append(f"{len(parsed['required_skills'])} skills")
            if parsed["min_experience"]:
                st.session_state["job_experience"] = parsed["min_experience"]
                filled.append("experience")
            if parsed["education"]:
                st.session_state["job_education"] = parsed["education"]
                filled.append("education")
            if filled:
                st.toast("Detected: " + ", ".join(filled))
            else:
                st.toast("Nothing detected — fill the fields manually.")
            st.rerun()

    form_col, list_col = st.columns([1.15, 1])

    with form_col:
        with st.container(border=True):
            st.markdown("#### New job profile")
            st.caption("Required skills are auto-detected from the description "
                       "when left blank.")

            with st.form("job_form"):
                title = st.text_input("Job title *", key="job_title",
                                      placeholder="e.g. Data Scientist")
                company = st.text_input("Company", key="job_company",
                                        placeholder="e.g. Acme Labs")
                description = st.text_area(
                    "Job description *", height=190, key="job_description",
                    placeholder="Paste the responsibilities and requirements…",
                )
                required_skills = st.text_input(
                    "Required skills", key="job_skills",
                    placeholder="Python, SQL, Machine Learning",
                )
                row = st.columns(2)
                with row[0]:
                    experience = st.number_input(
                        "Min. experience (years)", min_value=0.0, max_value=40.0,
                        step=1.0, key="job_experience",
                    )
                with row[1]:
                    education = st.text_input(
                        "Education", key="job_education",
                        placeholder="Bachelor's in CS",
                    )
                submitted = st.form_submit_button(
                    "Save job profile", type="primary", width="stretch"
                )

        if submitted:
            if not title.strip() or not description.strip():
                st.error("Job title and description are required.")
            else:
                skills_value = required_skills.strip()
                auto = ""
                if not skills_value:
                    inferred = extract_skills(description)["technical"]
                    skills_value = ", ".join(inferred[:15])
                    auto = skills_value

                job_id = repo.add_job(
                    title=title.strip(),
                    company=company.strip(),
                    description=description.strip(),
                    required_skills=skills_value,
                    min_experience=experience,
                    education=education.strip(),
                )

                if job_id:
                    st.toast("Job profile saved")
                    if auto:
                        st.caption("Auto-detected skills: " + (auto or "none found"))
                    st.rerun()
                else:
                    st.error("Could not save the job. Check the MySQL connection.")

    with list_col:
        jobs = repo.list_jobs() if db_ready else []
        st.markdown(f'<div class="section-title">Saved profiles '
                    f'<span class="pill muted">{len(jobs)}</span></div>'
                    '<div class="section-sub">Available for screening against new resumes</div>',
                    unsafe_allow_html=True)

        if not jobs:
            empty_state("🗂️", "No job profiles yet",
                        "Add your first role with the form on the left.")
        else:
            for job in jobs:
                html(
                    f'<div class="job-card fade-in">'
                    f'<h4>{esc(job["title"])}</h4>'
                    f'<div class="job-meta">{esc(job["company"] or "No company")} · '
                    f'{len(job["required_skills"])} skills · '
                    f'min {esc(fmt_years(job["min_experience"]))}</div>'
                    f"<div>{pills(job['required_skills'][:6])}</div></div>"
                )

            st.write("")
            with st.expander("Delete a job profile"):
                delete_labels = {
                    f"{job['title']} · {job['company'] or 'No company'}": job["job_id"]
                    for job in jobs
                }
                target = st.selectbox("Job", list(delete_labels.keys()),
                                      key="delete_job_target")
                st.caption("Deleting a job also removes its screening results.")
                if st.button("Delete permanently", key="delete_job_button"):
                    if repo.delete_job(delete_labels[target]):
                        st.toast("Job profile deleted")
                        st.rerun()
                    else:
                        st.error("Could not delete the job.")


# --------------------------------------------------------------------------
# Rankings
# --------------------------------------------------------------------------

def render_rankings():
    page_head("Candidate rankings", "Every screened candidate, ranked by match score "
              "with an automatic shortlist.", "TALENT PIPELINE")

    jobs = repo.list_jobs() if db_ready else []
    if not jobs:
        with st.container(border=True):
            empty_state("🏆", "Nothing ranked yet",
                        "Create a job profile and screen resumes to build a ranked "
                        "shortlist here.")
            if st.button("Get started", type="primary"):
                goto("Job Descriptions")
        return

    labels = {f"{job['title']} · {job['company'] or 'No company'}": job for job in jobs}
    selector_col, spacer = st.columns([1.4, 1])
    with selector_col:
        chosen_label = st.selectbox("Job profile", list(labels.keys()),
                                    key="ranking_job")
    job = labels[chosen_label]
    rankings = repo.get_rankings(job["job_id"])

    if not rankings:
        with st.container(border=True):
            empty_state("📭", "No candidates for this role",
                        "Screen resumes against this job profile to populate the "
                        "ranking.")
            if st.button("Screen resumes", type="primary"):
                st.session_state["screen_job"] = chosen_label
                goto("Screen Resumes")
        return

    shortlisted = sum(1 for row in rankings if row["shortlisted"])
    average = sum(float(row["match_score"]) for row in rankings) / len(rankings)

    summary = st.columns(4)
    with summary[0]:
        stat_card("📄", "Screened", len(rankings), "Candidates ranked")
    with summary[1]:
        stat_card("✅", "Shortlisted", shortlisted,
                  f"Threshold {threshold}%", "green")
    with summary[2]:
        stat_card("📈", "Average match", f"{average:.1f}%", "For this role", "sky")
    with summary[3]:
        stat_card("🏅", "Top score", f"{float(rankings[0]['match_score']):.1f}%",
                  display_name(rankings[0]), "amber")

    st.write("")
    filtered, view = results_controls(rankings, "rank")

    if filtered:
        st.download_button(
            "⬇️  Export rankings as CSV",
            data=export_frame(filtered).to_csv(index=False).encode("utf-8"),
            file_name=f"talentiq_rankings_{job['job_id']}.csv",
            mime="text/csv",
        )
        st.download_button(
            "📊  Export shortlist report (.xlsx)",
            data=build_excel_report(job, filtered, threshold),
            file_name=f"talentiq_report_{job['job_id']}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    if view == "Cards":
        render_cards(filtered, "rank", allow_shortlist=True)
        return

    ranking_table(filtered)

    if not filtered:
        return

    st.write("")
    st.markdown('<div class="section-title">Candidate profile</div>',
                unsafe_allow_html=True)
    options = {
        f"#{row.get('rank', '—')} · {row.get('name') or row.get('filename')}"
        f" · {float(row['match_score']):.1f}%": row
        for row in filtered
    }
    picked = st.selectbox("Inspect candidate", list(options.keys()),
                          key="ranking_detail")
    render_candidate_detail(
        {**options[picked], "job_title": job.get("title") or ""}, allow_shortlist=True
    )


# --------------------------------------------------------------------------
# Talent search
# --------------------------------------------------------------------------

def render_talent_search():
    page_head(
        "Talent search",
        "Query your whole candidate pool in plain language — skill overlap "
        "combined with TF-IDF relevance.",
        "CANDIDATE POOL",
    )

    candidates = repo.list_candidates(500) if db_ready else []
    if not candidates:
        with st.container(border=True):
            empty_state("🔎", "No candidates to search yet",
                        "Screen a few resumes first — every stored candidate becomes "
                        "searchable here.")
        return

    with st.container(border=True):
        query = st.text_input(
            "Search the talent pool",
            key="talent_query",
            placeholder="e.g. python nlp with flask and data visualization",
            label_visibility="collapsed",
        )
        st.caption(
            "Try: “python machine learning” · “nlp transformers” · “sql dashboards” "
            "· “flask rest api”"
        )

    if not query.strip():
        html(
            '<div class="search-hint">Type a query to rank all '
            f"{len(candidates)} stored candidates by relevance.</div>"
        )
        return

    filter_cols = st.columns([2, 1])
    with filter_cols[0]:
        min_score = st.slider("Minimum relevance", 0, 100, 0, step=5,
                              key="talent_min")
    with filter_cols[1]:
        limit = st.selectbox("Max results", [12, 24, 50], key="talent_limit")

    results = search_candidates(query, candidates, limit=limit,
                                min_score=min_score)

    if not results:
        empty_state("🤷", "No candidates matched",
                    "Try broader terms or lower the relevance threshold.")
        return

    st.caption(
        f"{len(results)} candidate(s) matched · ranked by skill overlap and "
        "TF-IDF relevance"
    )
    render_cards([search_candidate_view(item) for item in results], "talent")


# --------------------------------------------------------------------------
# Compare candidates
# --------------------------------------------------------------------------

def render_compare():
    page_head(
        "Compare candidates",
        "Put two to four candidates side by side — scores, requirement coverage "
        "and gaps.",
        "SHORTLIST DECISIONS",
    )

    jobs = repo.list_jobs() if db_ready else []
    if not jobs:
        with st.container(border=True):
            empty_state("🔀", "Nothing to compare yet",
                        "Create a job profile and screen resumes first.")
            if st.button("Create a job profile", type="primary"):
                goto("Job Descriptions")
        return

    labels = {
        f"{job['title']} · {job['company'] or 'No company'}": job for job in jobs
    }
    selected_label = st.selectbox("Job profile", list(labels.keys()),
                                  key="compare_job")
    job = labels[selected_label]
    rankings = repo.get_rankings(job["job_id"])

    if not rankings:
        with st.container(border=True):
            empty_state("📭", "No candidates for this role",
                        "Screen resumes against this job profile to compare them.")
            if st.button("Screen resumes", type="primary"):
                st.session_state["screen_job"] = selected_label
                goto("Screen Resumes")
        return

    options = {
        f"{display_name(row)} · {float(row['match_score']):.1f}%": row
        for row in rankings
    }
    default_labels = list(options.keys())[:min(3, len(options))]
    chosen = st.multiselect(
        "Candidates to compare", list(options.keys()), default=default_labels,
        max_selections=4, key="compare_pick",
    )
    picked = [options[label] for label in chosen]

    if len(picked) < 2:
        st.info("Select at least two candidates to compare them.")
        return

    table = pd.DataFrame([
        {
            "Candidate": display_name(row),
            "Match %": float(row["match_score"]),
            "Verdict": row.get("recommendation") or "",
            "Experience": fmt_years(row.get("experience_years")),
            "Skills matched": len(row.get("matched_skills") or []),
            "Missing skills": len(row.get("missing_skills") or []),
            "Shortlisted": "Yes" if row.get("shortlisted") else "No",
        }
        for row in picked
    ])
    st.dataframe(
        table, hide_index=True, width="stretch",
        column_config={
            "Match %": st.column_config.ProgressColumn(
                "Match %", min_value=0, max_value=100, format="%.1f%%"
            )
        },
    )

    radar_col, coverage_col = st.columns([1.05, 1])
    with radar_col:
        with st.container(border=True):
            st.plotly_chart(radar_figure(picked), width="stretch")

    with coverage_col:
        with st.container(border=True):
            st.markdown('<div class="section-title">Requirement coverage</div>'
                        '<div class="section-sub">Who matches each required skill</div>',
                        unsafe_allow_html=True)
            required = job.get("required_skills") or []
            if not required:
                st.caption("This job has no required skills recorded.")
            else:
                matrix = pd.DataFrame({
                    "Requirement": required,
                    **{
                        display_name(row): [
                            "✅" if any(
                                skill.lower() == req.lower()
                                for skill in (row.get("matched_skills") or [])
                            ) else "—"
                            for req in required
                        ]
                        for row in picked
                    },
                })
                st.dataframe(matrix, hide_index=True, width="stretch", height=330)


# --------------------------------------------------------------------------
# HR Question Studio (Paste JD + Generate Questions & Chat)
# --------------------------------------------------------------------------

def render_hr_question_studio():
    page_head(
        "HR question studio",
        "Paste any job description to auto-generate tailored interview questions "
        "and chat with the HR Copilot to customize your interview guide.",
        "INTERVIEW ASSISTANT",
    )

    jobs = repo.list_jobs() if db_ready else []

    left_col, right_col = st.columns([1.15, 1])

    with left_col:
        with st.container(border=True):
            st.markdown("#### 1. Paste Job Description")
            if jobs:
                job_choices = {"-- Paste custom JD below --": None}
                for j in jobs:
                    job_choices[f"{j['title']} · {j['company'] or 'No company'}"] = j
                picked_job_label = st.selectbox(
                    "Or load from saved jobs",
                    list(job_choices.keys()),
                    key="hq_saved_job",
                )
                if job_choices[picked_job_label] and st.button("Load JD text", key="hq_load_btn"):
                    st.session_state["hq_jd_input"] = job_choices[picked_job_label]["description"]
                    st.rerun()

            jd_input = st.text_area(
                "Job Description",
                height=220,
                key="hq_jd_input",
                placeholder="Paste the full job description here (role, responsibilities, required skills)...",
                label_visibility="collapsed",
            )

            opt_cols = st.columns(3)
            with opt_cols[0]:
                round_type = st.selectbox(
                    "Interview Round",
                    ["All Rounds", "Technical", "Behavioral & HR"],
                    key="hq_round",
                )
            with opt_cols[1]:
                difficulty = st.selectbox(
                    "Seniority Level",
                    ["Junior / Fresher", "Mid-Level", "Senior"],
                    index=1,
                    key="hq_level",
                )
            with opt_cols[2]:
                num_q = st.slider("Questions", 3, 10, 5, key="hq_count")

            if st.button(
                "✨ Generate Interview Questions",
                type="primary",
                disabled=not jd_input.strip(),
                width="stretch",
            ):
                with st.spinner("Analyzing JD & crafting interview questions..."):
                    output = generate_jd_questions(
                        jd_input.strip(),
                        round_type=round_type,
                        difficulty=difficulty,
                        count=num_q,
                    )
                    st.session_state["hq_generated"] = output
                    st.session_state["hq_chat"] = []

        if "hq_generated" in st.session_state and st.session_state["hq_generated"]:
            gen = st.session_state["hq_generated"]
            parsed = gen.get("parsed") or {}
            with st.container(border=True):
                if parsed.get("required_skills"):
                    st.caption("Detected key skills from JD:")
                    html(pills(parsed["required_skills"][:10]))
                    st.write("")
                st.markdown(gen["markdown"])
                st.download_button(
                    "⬇️ Download Interview Guide (.md)",
                    data=gen["markdown"].encode("utf-8"),
                    file_name="talentiq_interview_guide.md",
                    mime="text/markdown",
                )

    with right_col:
        with st.container(border=True):
            st.markdown("#### 2. 💬 HR Copilot Chat")
            st.caption("Ask follow-up prompts to refine questions, add coding tasks, or build a scoring rubric.")

            st.session_state.setdefault("hq_chat", [])

            if not jd_input.strip():
                st.info("Paste a job description on the left to start chatting with the HR Copilot.")
            else:
                q_btns = st.columns(2)
                starter = None
                with q_btns[0]:
                    if st.button("🧠 Add 3 Behavioral Qs", width="stretch", key="hq_b1"):
                        starter = "Give me 3 behavioral questions with STAR evaluation criteria."
                with q_btns[1]:
                    if st.button("💻 Add Practical Task", width="stretch", key="hq_b2"):
                        starter = "Create 1 practical take-home or live coding task for this JD."

                for msg in st.session_state["hq_chat"]:
                    with st.chat_message(msg["role"]):
                        st.markdown(msg["content"])

                user_prompt = st.chat_input("Ask HR Copilot (e.g., 'Focus more on FastAPI & SQL')...")
                active = starter or user_prompt

                if active:
                    st.session_state["hq_chat"].append({"role": "user", "content": active})
                    with st.spinner("Thinking..."):
                        reply = chat_jd_copilot(
                            jd_input.strip(),
                            active,
                            chat_history=st.session_state["hq_chat"][:-1],
                        )
                    st.session_state["hq_chat"].append({"role": "assistant", "content": reply})
                    st.rerun()


# --------------------------------------------------------------------------
# Router
# --------------------------------------------------------------------------

if not db_ready:
    st.warning(f"MySQL is not connected — data cannot be saved. {db_message}")

if page == "Dashboard":
    render_dashboard()
elif page == "Screen Resumes":
    render_screening()
elif page == "Job Descriptions":
    render_jobs()
elif page == "Candidate Rankings":
    render_rankings()
elif page == "Compare Candidates":
    render_compare()
elif page == "Talent Search":
    render_talent_search()
elif page == "HR Question Studio":
    render_hr_question_studio()

html(
    '<div class="footer">TalentIQ · AI resume screening & candidate ranking · '
    f"v{APP_VERSION} · Python · scikit-learn · spaCy · Streamlit · MySQL</div>"
)