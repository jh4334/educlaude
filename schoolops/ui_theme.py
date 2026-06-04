"""Custom CSS for the Streamlit UI.

Implements the warm, editorial "administrative OS" look described in the
product spec. The CSS reduces the default Streamlit chrome and styles the
hero, task cards, badges, warnings, action panels, and download areas.
"""
from __future__ import annotations

from .config import DESIGN as D


def css() -> str:
    return f"""
<style>
/* ---- Base page ---- */
.stApp {{
    background: {D.page_bg};
    color: {D.text_primary};
}}
.block-container {{
    padding-top: 2.2rem;
    padding-bottom: 4rem;
    max-width: 1100px;
}}
/* Editorial serif headings */
h1, h2, h3, .schoolops-serif {{
    font-family: Georgia, 'Times New Roman', serif !important;
    color: {D.text_primary};
    letter-spacing: -0.01em;
}}
body, p, div, span, label {{
    font-family: Inter, system-ui, -apple-system, 'Malgun Gothic', sans-serif;
}}
p, li {{ line-height: 1.7; color: {D.text_secondary}; }}

/* ---- Hero ---- */
.schoolops-hero {{
    background: linear-gradient(180deg, {D.card_surface} 0%, {D.page_bg} 100%);
    border: 1px solid {D.border_warm};
    border-left: 5px solid {D.accent_primary};
    border-radius: 14px;
    padding: 1.6rem 1.8rem;
    margin-bottom: 1.4rem;
}}
.schoolops-hero h1 {{ margin: 0 0 .3rem 0; font-size: 1.9rem; }}
.schoolops-hero .superpower {{
    font-size: 1.05rem; color: {D.accent_primary};
    font-weight: 600; margin: .2rem 0 .5rem 0;
}}
.schoolops-hero .sub {{ color: {D.text_tertiary}; font-size: .92rem; }}

/* ---- Section titles ---- */
.schoolops-section-title {{
    font-family: Georgia, serif; font-size: 1.25rem; color: {D.text_primary};
    border-bottom: 2px solid {D.border_warm}; padding-bottom: .35rem;
    margin: 1.4rem 0 .9rem 0;
}}
.schoolops-oneliner {{ color: {D.text_tertiary}; font-size: .92rem; margin-top: -.4rem; }}

/* ---- Cards ---- */
.schoolops-card {{
    background: {D.card_surface}; border: 1px solid {D.border_warm};
    border-radius: 12px; padding: 1.1rem 1.3rem; margin-bottom: 1rem;
}}
.schoolops-task-card {{
    background: {D.card_surface};
    border: 1px solid {D.border_warm}; border-left: 5px solid {D.accent_secondary};
    border-radius: 12px; padding: 1.1rem 1.3rem 1rem 1.3rem; margin-bottom: 1rem;
    box-shadow: 0 1px 2px rgba(20,20,19,0.04);
}}
.schoolops-task-card.risk-high {{ border-left-color: {D.warning}; }}
.schoolops-task-card.risk-medium {{ border-left-color: {D.accent_primary}; }}
.schoolops-task-card.risk-low {{ border-left-color: {D.border_warm}; }}
.schoolops-task-card .title {{
    font-family: Georgia, serif; font-size: 1.15rem; color: {D.text_primary};
    margin-bottom: .15rem;
}}
.schoolops-task-card .meta {{ color: {D.text_tertiary}; font-size: .82rem; }}
.schoolops-kv {{ margin: .5rem 0; }}
.schoolops-kv .k {{ color: {D.text_tertiary}; font-size: .78rem; text-transform: uppercase; letter-spacing: .04em; }}
.schoolops-kv .v {{ color: {D.text_primary}; font-size: .96rem; }}

/* ---- Badges ---- */
.schoolops-badge {{
    display: inline-block; padding: .15rem .6rem; border-radius: 999px;
    font-size: .76rem; font-weight: 600; margin-right: .35rem; border: 1px solid transparent;
}}
.schoolops-badge-high {{ background: #f7e3df; color: {D.warning}; border-color: #e8c4bd; }}
.schoolops-badge-medium {{ background: #f4e6df; color: {D.accent_primary}; border-color: #e6cabd; }}
.schoolops-badge-low {{ background: {D.border_warm_soft}; color: {D.text_secondary}; border-color: {D.border_warm}; }}
.schoolops-badge-dday {{ background: {D.dark_section}; color: {D.card_surface}; font-family: monospace; }}
.schoolops-badge-cat {{ background: {D.card_surface}; color: {D.text_secondary}; border-color: {D.border_warm}; }}

/* ---- Warnings ---- */
.schoolops-warning {{
    background: #fbf1ef; border: 1px solid #eccfc8; border-left: 4px solid {D.warning};
    color: {D.warning}; border-radius: 10px; padding: .7rem 1rem; margin: .6rem 0;
    font-size: .9rem;
}}
.schoolops-privacy {{
    background: #fbf3ec; border: 1px dashed {D.accent_primary};
    color: {D.accent_primary}; border-radius: 10px; padding: .55rem .9rem;
    margin: .5rem 0; font-size: .86rem;
}}
.schoolops-banner {{
    background: {D.dark_section}; color: {D.card_surface};
    border-radius: 10px; padding: .7rem 1.1rem; margin-bottom: 1.1rem;
    font-size: .85rem; line-height: 1.6;
}}
.schoolops-banner b {{ color: {D.accent_secondary}; }}

/* ---- Action panel & downloads ---- */
.schoolops-action-panel {{
    background: {D.border_warm_soft}; border: 1px solid {D.border_warm};
    border-radius: 10px; padding: .8rem 1rem; margin-top: .6rem;
}}
.schoolops-action-panel .label {{
    font-size: .78rem; color: {D.text_tertiary}; text-transform: uppercase;
    letter-spacing: .05em; margin-bottom: .4rem;
}}
.schoolops-download {{
    background: {D.card_surface}; border: 1px solid {D.border_warm};
    border-radius: 10px; padding: .7rem 1rem; margin: .4rem 0;
}}

/* ---- Misc ---- */
.schoolops-muted {{ color: {D.text_tertiary}; font-size: .85rem; }}
.schoolops-file-path {{
    font-family: 'SFMono-Regular', Menlo, monospace; font-size: .8rem;
    background: {D.border_warm_soft}; color: {D.text_secondary};
    padding: .1rem .4rem; border-radius: 5px;
}}

/* Buttons: warm, calm, explicit */
.stButton > button {{
    background: {D.card_surface}; color: {D.text_primary};
    border: 1px solid {D.border_warm}; border-radius: 9px;
    font-weight: 600; padding: .45rem .9rem;
}}
.stButton > button:hover {{
    border-color: {D.accent_primary}; color: {D.accent_primary};
    background: {D.border_warm_soft};
}}
.stButton > button:focus {{ outline: 2px solid {D.focus_state}; }}

/* Primary action buttons */
div[data-testid="stButton"] button[kind="primary"],
.stButton > button[kind="primary"] {{
    background: {D.accent_primary}; color: {D.card_surface}; border: none;
}}
.stButton > button[kind="primary"]:hover {{ background: {D.accent_secondary}; color: #fff; }}

/* Metric cards */
div[data-testid="stMetric"] {{
    background: {D.card_surface}; border: 1px solid {D.border_warm};
    border-radius: 12px; padding: .9rem 1rem;
}}
div[data-testid="stMetricValue"] {{ color: {D.text_primary}; font-family: Georgia, serif; }}

/* Sidebar */
section[data-testid="stSidebar"] {{
    background: {D.dark_section};
}}
section[data-testid="stSidebar"] * {{ color: {D.card_surface}; }}
section[data-testid="stSidebar"] .schoolops-sidebar-brand {{
    font-family: Georgia, serif; font-size: 1.2rem; color: {D.accent_secondary};
}}

/* Hide Streamlit default chrome a touch */
#MainMenu {{ visibility: hidden; }}
footer {{ visibility: hidden; }}
</style>
"""
