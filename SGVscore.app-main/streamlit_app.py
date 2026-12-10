from __future__ import annotations

import base64
import io
import json
import os
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

import importlib
import scanner_engine as se
try:
    importlib.reload(se)
except Exception:
    pass

APP_TITLE = "SOVEX PRO | Pre-Breakout Contraction & SGVscore Scanner"


@st.cache_data
def get_background_b64(image_path: str) -> Optional[str]:
    resolved_path = image_path
    if not os.path.exists(resolved_path):
        resolved_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), image_path)
    if not os.path.exists(resolved_path):
        return None
    try:
        with open(resolved_path, "rb") as f:
            return base64.b64encode(f.read()).decode()
    except Exception:
        return None


def set_background(image_path: str = "assets/bg.jpg", is_dark: bool = True) -> None:
    encoded = get_background_b64(image_path)
    if not encoded:
        return
    overlay = "rgba(11, 14, 20, 0.40)" if is_dark else "rgba(248, 250, 252, 0.88)"
    st.markdown(
        f"""
        <style>
        .stApp {{
            background-image: linear-gradient({overlay}, {overlay}), url("data:image/jpeg;base64,{encoded}");
            background-size: cover;
            background-position: center;
            background-attachment: fixed;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


PRESETS = {
    "5-Star Model Book Setups (From Study Guides)": [
        {"ticker": "MAZDOCK", "company_name": "Mazagon Dock Shipbuilders", "industry": "Defense / Shipbuilding"},
        {"ticker": "TRENT", "company_name": "Trent Ltd", "industry": "Retail"},
        {"ticker": "ZENTEC", "company_name": "Zen Technologies", "industry": "Aerospace & Defense"},
        {"ticker": "TITAGARH", "company_name": "Titagarh Rail Systems", "industry": "Railways / Capital Goods"},
        {"ticker": "COCHINSHIP", "company_name": "Cochin Shipyard", "industry": "Defense / Shipbuilding"},
        {"ticker": "DIXON", "company_name": "Dixon Technologies", "industry": "Electronics Mfg"},
        {"ticker": "BHEL", "company_name": "Bharat Heavy Electricals", "industry": "Power & Infra"},
        {"ticker": "RVNL", "company_name": "Rail Vikas Nigam", "industry": "Railways / Infra"},
        {"ticker": "KALYANKJIL", "company_name": "Kalyan Jewellers", "industry": "Gems & Jewellery"},
        {"ticker": "ANDHRASUG", "company_name": "Andhra Sugars", "industry": "Sugar / Chemicals"},
        {"ticker": "IRFC", "company_name": "Indian Railway Finance", "industry": "Financials / Rail"},
        {"ticker": "HAL", "company_name": "Hindustan Aeronautics", "industry": "Defense"},
        {"ticker": "BEL", "company_name": "Bharat Electronics", "industry": "Defense / Electronics"},
        {"ticker": "NBCC", "company_name": "NBCC India", "industry": "Construction"},
        {"ticker": "DELTACORP", "company_name": "Delta Corp", "industry": "Hospitality & Gaming"},
        {"ticker": "GNFC", "company_name": "Gujarat Narmada Valley", "industry": "Fertilizers"},
        {"ticker": "MOTILALOFS", "company_name": "Motilal Oswal Financial", "industry": "Financial Services"},
        {"ticker": "SUZLON", "company_name": "Suzlon Energy", "industry": "Green Energy"},
        {"ticker": "APTECHT", "company_name": "Aptech Limited", "industry": "Education & Training"},
        {"ticker": "SHAKTIPUMP", "company_name": "Shakti Pumps", "industry": "Pumps & Solar"},
    ],
    "US Market Momentum Leaders": [
        {"ticker": "NVDA", "company_name": "NVIDIA Corp", "industry": "Semiconductors"},
        {"ticker": "AMD", "company_name": "Advanced Micro Devices", "industry": "Semiconductors"},
        {"ticker": "PLTR", "company_name": "Palantir Technologies", "industry": "AI & Software"},
        {"ticker": "AAPL", "company_name": "Apple Inc", "industry": "Consumer Tech"},
        {"ticker": "MSFT", "company_name": "Microsoft Corp", "industry": "Cloud & Software"},
        {"ticker": "META", "company_name": "Meta Platforms", "industry": "Internet Platforms"},
        {"ticker": "TSLA", "company_name": "Tesla Inc", "industry": "EV / Clean Tech"},
        {"ticker": "AVGO", "company_name": "Broadcom Inc", "industry": "Semiconductors"},
        {"ticker": "AMZN", "company_name": "Amazon.com Inc", "industry": "E-Commerce / Cloud"},
        {"ticker": "GOOGL", "company_name": "Alphabet Inc", "industry": "Internet Services"},
    ],
    "Indian Nifty 50 Momentum Core": [
        {"ticker": "RELIANCE", "company_name": "Reliance Industries", "industry": "Conglomerate"},
        {"ticker": "TCS", "company_name": "Tata Consultancy Services", "industry": "IT Services"},
        {"ticker": "INFY", "company_name": "Infosys", "industry": "IT Services"},
        {"ticker": "ICICIBANK", "company_name": "ICICI Bank", "industry": "Banking"},
        {"ticker": "HDFCBANK", "company_name": "HDFC Bank", "industry": "Banking"},
        {"ticker": "BHARTIARTL", "company_name": "Bharti Airtel", "industry": "Telecom"},
        {"ticker": "ITC", "company_name": "ITC Limited", "industry": "FMCG"},
        {"ticker": "LT", "company_name": "Larsen & Toubro", "industry": "Infrastructure"},
        {"ticker": "TATAMOTORS", "company_name": "Tata Motors", "industry": "Automobiles"},
        {"ticker": "SUNPHARMA", "company_name": "Sun Pharma", "industry": "Pharmaceuticals"},
    ]
}


MANUAL_REVIEW_OPTIONS = {
    "d3": [
        "Shakeout + strong recovery (most bullish)",
        "Clean range, no undercut",
        "Undercut without strong recovery",
        "Distribution / failed recovery",
    ],
    "d4": [
        "Gap held as support / constructive",
        "No gap present - neutral",
        "Gap failed / overhead supply",
    ],
    "e": [
        "Average / Stage 2 Sideways (Default 60%)",
        "Strong Growth & Stage 2 Sector (+100%)",
        "Weak / Avoid Fundamentals (0%)",
    ],
}

MANUAL_REVIEW_LABELS = {
    "d3": "D3 Shakeout / Undercut",
    "d4": "D4 Gap Fill Behaviour",
    "e": "Section E: Fundamental & Sector",
}


def manual_review_key(candidate: se.StockCandidate) -> str:
    return candidate.resolved_symbol or candidate.input_ticker


def refresh_manual_scores(candidates: List[se.StockCandidate]) -> None:
    overrides_by_ticker = st.session_state.get("manual_overrides", {})
    for candidate in candidates:
        if candidate.df.empty or candidate.pattern is None:
            continue
        overrides = overrides_by_ticker.get(manual_review_key(candidate), {})
        if not isinstance(overrides, dict):
            overrides = {}
        candidate.sections, candidate.metrics = se.calculate_sgv_sections(
            candidate.df,
            candidate.pattern,
            candidate.benchmark_df,
            overrides,
        )


def sync_manual_override(review_key: str, code: str, widget_key: str) -> None:
    overrides_by_ticker = st.session_state.setdefault("manual_overrides", {})
    ticker_overrides = overrides_by_ticker.setdefault(review_key, {})
    ticker_overrides[code] = st.session_state[widget_key]


def inject_custom_css(theme: str) -> None:
    is_dark = (theme == "Dark")
    css = f"""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap');
        
        :root {{
            --sovex-bg: {"#0b0e14" if is_dark else "#f8fafc"};
            --sovex-surface: {"#181d2a" if is_dark else "#ffffff"};
            --sovex-border: {"rgba(249, 115, 22, 0.40)" if is_dark else "#cbd5e1"};
            --sovex-text: {"#e2e8f0" if is_dark else "#0f172a"};
            --sovex-muted: {"#94a3b8" if is_dark else "#475569"};
            --sovex-accent: #f97316;
            --sovex-glow: rgba(249, 115, 22, 0.18);
            --sovex-prime-bg: {"rgba(34, 197, 94, 0.12)" if is_dark else "#dcfce7"};
            --sovex-prime-text: {"#4ade80" if is_dark else "#15803d"};
            --sovex-prime-border: {"rgba(34, 197, 94, 0.28)" if is_dark else "#86efac"};
            --sovex-dev-bg: {"rgba(59, 130, 246, 0.12)" if is_dark else "#dbeafe"};
            --sovex-dev-text: {"#60a5fa" if is_dark else "#1d4ed8"};
            --sovex-dev-border: {"rgba(59, 130, 246, 0.28)" if is_dark else "#93c5fd"};
            --sovex-avoid-bg: {"rgba(239, 68, 68, 0.12)" if is_dark else "#fee2e2"};
            --sovex-avoid-text: {"#f87171" if is_dark else "#b91c1c"};
            --sovex-avoid-border: {"rgba(239, 68, 68, 0.28)" if is_dark else "#fca5a5"};
        }}

        html, body, [class*="css"], .stApp {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
            color: var(--sovex-text);
        }}

        /* --- Space optimization: kill default padding for a compact, no-scroll layout --- */
        .block-container {{
            padding-top: 0.5rem !important;
            padding-bottom: 0.6rem !important;
            padding-left: 0.9rem !important;
            padding-right: 0.9rem !important;
            max-width: 100% !important;
        }}
        [data-testid="stVerticalBlock"] {{ gap: 0.45rem !important; }}
        [data-testid="stHorizontalBlock"] {{ gap: 0.55rem !important; }}
        .card-panel {{ padding: 10px !important; margin-bottom: 6px !important; }}
        [data-testid="stExpander"] summary {{ padding: 6px 10px !important; }}
        hr {{ margin: 0.4rem 0 !important; }}
        [data-testid="stMetric"] {{ padding: 4px 0 !important; }}

        /* Orange glow on every panel, matching the reference terminal look */
        .card-panel, [data-testid="stExpander"], [data-testid="stVerticalBlockBorderWrapper"] {{
            border: 1.2px solid var(--sovex-border) !important;
            box-shadow: 0 0 10px var(--sovex-glow) !important;
            border-radius: 8px !important;
        }}
        button[data-baseweb="tab"][aria-selected="true"] {{
            color: var(--sovex-accent) !important;
            border-bottom: 2px solid var(--sovex-accent) !important;
        }}
        [data-testid="stDataFrame"] * {{
            color: var(--sovex-accent) !important;
        }}

        /* Tabular figures for numbers to prevent jitter */
        [data-testid="stMetricValue"], [data-testid="stDataFrame"], .stMarkdown table {{
            font-variant-numeric: tabular-nums;
        }}

        header {{
            background-color: {"#131722" if is_dark else "#ffffff"} !important;
            border-bottom: 1px solid var(--sovex-border);
        }}
        [data-testid="stSidebar"] {{
            background-color: {"#131722" if is_dark else "#ffffff"} !important;
            border-right: 1px solid var(--sovex-border);
        }}
        [data-testid="stSidebar"] * {{
            color: var(--sovex-text) !important;
        }}

        .prime-badge {{
            background-color: var(--sovex-prime-bg);
            color: var(--sovex-prime-text);
            border: 1px solid var(--sovex-prime-border);
            border-radius: 6px;
            padding: 3px 10px;
            font-weight: 700;
            font-size: 11px;
            letter-spacing: 0.5px;
        }}
        .dev-badge {{
            background-color: var(--sovex-dev-bg);
            color: var(--sovex-dev-text);
            border: 1px solid var(--sovex-dev-border);
            border-radius: 6px;
            padding: 3px 10px;
            font-weight: 700;
            font-size: 11px;
            letter-spacing: 0.5px;
        }}
        .avoid-badge {{
            background-color: var(--sovex-avoid-bg);
            color: var(--sovex-avoid-text);
            border: 1px solid var(--sovex-avoid-border);
            border-radius: 6px;
            padding: 3px 10px;
            font-weight: 700;
            font-size: 11px;
            letter-spacing: 0.5px;
        }}
        .card-panel {{
            background-color: var(--sovex-surface);
            border: 1px solid var(--sovex-border);
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 12px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.08);
        }}

        .kpi-tile {{
            background-color: #f97316 !important;
            border: 1.5px solid #ea580c !important;
            border-radius: 8px;
            padding: 8px 12px;
            text-align: right;
            box-shadow: 0 0 10px rgba(249, 115, 22, 0.35);
        }}
        .kpi-label {{
            font-size: 11px !important;
            font-weight: 800 !important;
            color: #000000 !important;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 2px;
        }}
        .kpi-value {{
            font-size: 22px !important;
            font-weight: 900 !important;
            font-variant-numeric: tabular-nums;
            color: #000000 !important;
        }}
        .kpi-tile .prime-badge {{
            background-color: #15803d !important;
            color: #000000 !important;
            border: 1px solid #166534 !important;
            font-weight: 800 !important;
        }}
        .kpi-tile .dev-badge {{
            background-color: #fed7aa !important;
            color: #000000 !important;
            border: 1px solid #fdba74 !important;
            font-weight: 800 !important;
        }}
        .kpi-tile .avoid-badge {{
            background-color: #fecaca !important;
            color: #000000 !important;
            border: 1px solid #f87171 !important;
            font-weight: 800 !important;
        }}

        /* Top Action Buttons (Light/Dark Theme, Watchlist, Full CSV) */
        div.stButton > button,
        div.stDownloadButton > button {{
            background-color: #f97316 !important;
            border: 1.5px solid #ea580c !important;
            border-radius: 6px !important;
            box-shadow: 0 0 8px rgba(249, 115, 22, 0.25) !important;
            transition: all 0.15s ease-in-out !important;
        }}
        div.stButton > button *,
        div.stDownloadButton > button * {{
            color: #000000 !important;
            font-weight: 800 !important;
        }}
        div.stButton > button:hover,
        div.stDownloadButton > button:hover {{
            background-color: #ea580c !important;
            border-color: #c2410c !important;
            box-shadow: 0 0 12px rgba(249, 115, 22, 0.45) !important;
        }}
        div.stButton > button:hover *,
        div.stDownloadButton > button:hover * {{
            color: #000000 !important;
        }}
        div.stButton > button:disabled,
        div.stDownloadButton > button:disabled {{
            background-color: #fb923c !important;
            border-color: #ea580c !important;
            opacity: 0.65 !important;
        }}
        div.stButton > button:disabled * {{
            color: #000000 !important;
        }}

        /* Scoped Pin Button: exactly 48px height, matching tile header card */
        div[data-testid="stColumn"]:has(.pin-marker-unpinned),
        div[data-testid="stColumn"]:has(.pin-marker-pinned) {{
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
        }}
        div[data-testid="stColumn"]:has(.pin-marker-unpinned) div.stButton,
        div[data-testid="stColumn"]:has(.pin-marker-pinned) div.stButton {{
            width: 100% !important;
            margin: 0 !important;
            padding: 0 !important;
        }}
        div[data-testid="stColumn"]:has(.pin-marker-unpinned) div.stButton > button {{
            height: 48px !important;
            min-height: 48px !important;
            max-height: 48px !important;
            background-color: {"#111622" if is_dark else "#f8fafc"} !important;
            border: 1.5px solid {"#2a354c" if is_dark else "#cbd5e1"} !important;
            border-radius: 8px !important;
            box-shadow: {"none" if is_dark else "0 1px 2px rgba(0,0,0,0.05)"} !important;
            padding: 0 4px !important;
            margin: 0 !important;
            transition: all 0.15s ease-in-out !important;
        }}
        div[data-testid="stColumn"]:has(.pin-marker-unpinned) div.stButton > button * {{
            color: {"#94a3b8" if is_dark else "#475569"} !important;
            font-weight: 700 !important;
            font-size: 13px !important;
        }}
        div[data-testid="stColumn"]:has(.pin-marker-unpinned) div.stButton > button:hover {{
            background-color: {"#182030" if is_dark else "#f1f5f9"} !important;
            border-color: #f97316 !important;
            box-shadow: 0 0 8px rgba(249, 115, 22, 0.25) !important;
        }}
        div[data-testid="stColumn"]:has(.pin-marker-unpinned) div.stButton > button:hover * {{
            color: #f97316 !important;
        }}

        div[data-testid="stColumn"]:has(.pin-marker-pinned) div.stButton > button {{
            height: 48px !important;
            min-height: 48px !important;
            max-height: 48px !important;
            background: linear-gradient(135deg, #f97316, #ea580c) !important;
            border: 1.5px solid #ea580c !important;
            border-radius: 8px !important;
            box-shadow: 0 0 10px rgba(249, 115, 22, 0.45) !important;
            padding: 0 4px !important;
            margin: 0 !important;
            transition: all 0.15s ease-in-out !important;
        }}
        div[data-testid="stColumn"]:has(.pin-marker-pinned) div.stButton > button * {{
            color: #000000 !important;
            font-weight: 800 !important;
            font-size: 13px !important;
        }}
        div[data-testid="stColumn"]:has(.pin-marker-pinned) div.stButton > button:hover {{
            background: linear-gradient(135deg, #ea580c, #c2410c) !important;
            border-color: #9a3412 !important;
            box-shadow: 0 0 14px rgba(249, 115, 22, 0.6) !important;
        }}
        div[data-testid="stColumn"]:has(.pin-marker-pinned) div.stButton > button:hover * {{
            color: #000000 !important;
        }}

        /* Sidebar Scan primary button */
        div[data-testid="stSidebar"] button[kind="primary"],
        div[data-testid="stSidebar"] button[data-testid="baseButton-primary"] {{
            background: linear-gradient(135deg, #f97316, #ea580c) !important;
            border: 1.5px solid #f97316 !important;
        }}
        div[data-testid="stSidebar"] button[kind="primary"] *,
        div[data-testid="stSidebar"] button[data-testid="baseButton-primary"] * {{
            color: #ffffff !important;
            font-weight: 800 !important;
        }}

        /* Setup Quality Filter: Separated boxes, orange with black text, Prime Only in deep green */
        div[role="radiogroup"][data-orientation="horizontal"],
        div[role="radiogroup"][aria-orientation="horizontal"],
        div[data-testid="stRadioGroup"][aria-label="Setup Quality Filter"],
        div[role="radiogroup"][aria-label="Setup Quality Filter"],
        div:has(#quality-filter-anchor) + div [data-testid="stRadioGroup"],
        .quality-filter-container div[role="radiogroup"] {{
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: wrap !important;
            gap: 10px !important;
            align-items: center !important;
            margin-top: 4px !important;
        }}

        div[role="radiogroup"][data-orientation="horizontal"] > label,
        div[role="radiogroup"][aria-orientation="horizontal"] > label,
        div[data-testid="stRadioGroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"],
        div[role="radiogroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"],
        div[role="radiogroup"][aria-label="Setup Quality Filter"] label,
        div:has(#quality-filter-anchor) + div [data-testid="stRadioOption"],
        .quality-filter-container div[role="radiogroup"] > label {{
            background-color: #f97316 !important;
            border: 1.5px solid #ea580c !important;
            border-radius: 8px !important;
            padding: 6px 14px !important;
            margin: 0 !important;
            cursor: pointer !important;
            box-shadow: 0 0 8px rgba(249, 115, 22, 0.25) !important;
            transition: all 0.15s ease-in-out !important;
        }}

        div[role="radiogroup"][data-orientation="horizontal"] > label:hover,
        div[role="radiogroup"][aria-orientation="horizontal"] > label:hover,
        div[data-testid="stRadioGroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"]:hover,
        div[role="radiogroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"]:hover,
        div:has(#quality-filter-anchor) + div [data-testid="stRadioOption"]:hover,
        .quality-filter-container div[role="radiogroup"] > label:hover {{
            background-color: #ea580c !important;
            box-shadow: 0 0 12px rgba(249, 115, 22, 0.45) !important;
        }}

        /* Hide the circular radio input mark completely */
        div[role="radiogroup"][data-orientation="horizontal"] > label > div > div > div:first-child,
        div[role="radiogroup"][data-orientation="horizontal"] svg,
        div[role="radiogroup"][aria-orientation="horizontal"] > label > div > div > div:first-child,
        div[data-testid="stRadioGroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"] > div > div > div:first-child,
        div[role="radiogroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"] > div > div > div:first-child,
        div:has(#quality-filter-anchor) + div [data-testid="stRadioOption"] > div > div > div:first-child,
        .quality-filter-container div[role="radiogroup"] > label > div:first-of-type {{
            display: none !important;
        }}

        /* Text inside option boxes */
        div[role="radiogroup"][data-orientation="horizontal"] > label *,
        div[role="radiogroup"][aria-orientation="horizontal"] > label *,
        div[data-testid="stRadioGroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"] *,
        div[role="radiogroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"] *,
        div:has(#quality-filter-anchor) + div [data-testid="stRadioOption"] *,
        .quality-filter-container div[role="radiogroup"] > label * {{
            color: #000000 !important;
            font-weight: 800 !important;
            font-size: 13px !important;
        }}

        /* Selected state: thick black outline / ring */
        div[role="radiogroup"][data-orientation="horizontal"] > label[data-selected="true"],
        div[role="radiogroup"][data-orientation="horizontal"] > label:has(input:checked),
        div[data-testid="stRadioGroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"][data-selected="true"],
        div:has(#quality-filter-anchor) + div [data-testid="stRadioOption"][data-selected="true"],
        .quality-filter-container div[role="radiogroup"] > label:has(input:checked) {{
            outline: 2.5px solid #000000 !important;
            outline-offset: 1px !important;
            box-shadow: 0 0 12px rgba(0, 0, 0, 0.5) !important;
        }}

        /* ⭐ Prime Only (≥80) option: 2nd child in radiogroup */
        div[role="radiogroup"][data-orientation="horizontal"] > label:nth-child(2),
        div[role="radiogroup"][aria-orientation="horizontal"] > label:nth-child(2),
        div[data-testid="stRadioGroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"]:nth-child(2),
        div[role="radiogroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"]:nth-child(2),
        div:has(#quality-filter-anchor) + div [data-testid="stRadioOption"]:nth-child(2),
        .quality-filter-container div[role="radiogroup"] > label:nth-child(2) {{
            background-color: #15803d !important;
            border: 1.5px solid #166534 !important;
            box-shadow: 0 0 8px rgba(21, 128, 61, 0.35) !important;
        }}

        div[role="radiogroup"][data-orientation="horizontal"] > label:nth-child(2):hover,
        div[data-testid="stRadioGroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"]:nth-child(2):hover,
        div:has(#quality-filter-anchor) + div [data-testid="stRadioOption"]:nth-child(2):hover,
        .quality-filter-container div[role="radiogroup"] > label:nth-child(2):hover {{
            background-color: #166534 !important;
            box-shadow: 0 0 12px rgba(21, 128, 61, 0.55) !important;
        }}

        div[role="radiogroup"][data-orientation="horizontal"] > label:nth-child(2) *,
        div[data-testid="stRadioGroup"][aria-label="Setup Quality Filter"] [data-testid="stRadioOption"]:nth-child(2) *,
        div:has(#quality-filter-anchor) + div [data-testid="stRadioOption"]:nth-child(2) *,
        .quality-filter-container div[role="radiogroup"] > label:nth-child(2) * {{
            color: #000000 !important;
            font-weight: 800 !important;
        }}

        /* Sector & Industry Rotation Rollup: Bar in orange with black letters */
        div:not([data-testid="stSidebar"]) [data-testid="stExpander"] {{
            border: 1.5px solid #ea580c !important;
            border-radius: 8px !important;
            overflow: hidden !important;
            box-shadow: 0 0 10px rgba(249, 115, 22, 0.25) !important;
        }}

        div:not([data-testid="stSidebar"]) [data-testid="stExpander"] summary {{
            background-color: #f97316 !important;
            border-radius: 6px !important;
            padding: 8px 14px !important;
        }}

        div:not([data-testid="stSidebar"]) [data-testid="stExpander"] summary:hover {{
            background-color: #ea580c !important;
        }}

        div:not([data-testid="stSidebar"]) [data-testid="stExpander"] summary * {{
            color: #000000 !important;
            font-weight: 800 !important;
            font-size: 14px !important;
            fill: #000000 !important;
        }}

        div:not([data-testid="stSidebar"]) [data-testid="stExpander"] summary svg {{
            fill: #000000 !important;
            color: #000000 !important;
        }}

        /* Candidates Interactive Table: Glowing orange border, theme-adaptive background */
        .candidates-table-container,
        .st-key-candidate_selector_table {{
            background-color: {"#0b0e14" if is_dark else "#ffffff"} !important;
            border: 2px solid #f97316 !important;
            border-top: 3.5px solid #f97316 !important;
            border-bottom: 3.5px solid #f97316 !important;
            border-radius: 8px !important;
            box-shadow: {"0 0 16px rgba(249, 115, 22, 0.35)" if is_dark else "0 2px 10px rgba(0,0,0,0.06)"} !important;
            overflow: hidden !important;
            margin-top: 6px !important;
            margin-bottom: 6px !important;
        }}
        .candidates-table-container [data-testid="stDataFrame"],
        .st-key-candidate_selector_table [data-testid="stDataFrame"],
        .st-key-candidate_selector_table [data-testid="stDataFrame"] > div {{
            background-color: {"#0b0e14" if is_dark else "#ffffff"} !important;
            border-top: 2px solid #f97316 !important;
            border-bottom: 2px solid #f97316 !important;
        }}

        /* View Mode Toggle: Sleek Segmented Switch */
        div[data-testid="stRadioGroup"][aria-label="View Mode"],
        div[role="radiogroup"][aria-label="View Mode"] {{
            background: {"#131722" if is_dark else "#f1f5f9"} !important;
            border: 1.5px solid {"rgba(249, 115, 22, 0.4)" if is_dark else "#cbd5e1"} !important;
            border-radius: 8px !important;
            padding: 3px 6px !important;
            gap: 6px !important;
            display: inline-flex !important;
        }}
        div[data-testid="stRadioGroup"][aria-label="View Mode"] [data-testid="stRadioOption"],
        div[role="radiogroup"][aria-label="View Mode"] [data-testid="stRadioOption"] {{
            background: transparent !important;
            border: none !important;
            border-radius: 6px !important;
            padding: 5px 12px !important;
        }}
        div[data-testid="stRadioGroup"][aria-label="View Mode"] [data-testid="stRadioOption"][data-selected="true"],
        div[role="radiogroup"][aria-label="View Mode"] [data-testid="stRadioOption"][data-selected="true"] {{
            background: #f97316 !important;
        }}
        div[data-testid="stRadioGroup"][aria-label="View Mode"] [data-testid="stRadioOption"][data-selected="true"] *,
        div[role="radiogroup"][aria-label="View Mode"] [data-testid="stRadioOption"][data-selected="true"] * {{
            color: #000000 !important;
            font-weight: 800 !important;
        }}
        div[data-testid="stRadioGroup"][aria-label="View Mode"] [data-testid="stRadioOption"]:not([data-selected="true"]) *,
        div[role="radiogroup"][aria-label="View Mode"] [data-testid="stRadioOption"]:not([data-selected="true"]) * {{
            color: {"#e2e8f0" if is_dark else "#1e293b"} !important;
            font-weight: 700 !important;
        }}

        [data-testid="stMetricValue"] {{
            color: var(--sovex-text) !important;
            font-weight: 700 !important;
        }}
        [data-testid="stMetricLabel"] {{
            color: var(--sovex-muted) !important;
            font-weight: 500 !important;
        }}

        /* View Mode Radio Dot Hide */
        div[data-testid="stRadioGroup"][aria-label="View Mode"] svg,
        div[role="radiogroup"][aria-label="View Mode"] svg,
        div[data-testid="stRadioGroup"][aria-label="View Mode"] [data-testid="stRadioOption"] > div > div > div:first-child,
        div[role="radiogroup"][aria-label="View Mode"] [data-testid="stRadioOption"] > div > div > div:first-child {{
            display: none !important;
        }}

        /* Back to Grid button styling */
        .st-key-back_to_grid_btn button {{
            background-color: {"#131722" if is_dark else "#f8fafc"} !important;
            border: 1.5px solid #f97316 !important;
            margin-bottom: 8px !important;
        }}
        .st-key-back_to_grid_btn button * {{
            color: #f97316 !important;
            font-weight: 800 !important;
        }}
        .st-key-back_to_grid_btn button:hover {{
            background-color: #f97316 !important;
        }}
        .st-key-back_to_grid_btn button:hover * {{
            color: #000000 !important;
        }}

        /* Overextension & Ready Badges */
        .extended-badge {{
            background-color: {"rgba(245, 158, 11, 0.18)" if is_dark else "#fef3c7"} !important;
            color: {"#fbbf24" if is_dark else "#b45309"} !important;
            border: 1px solid {"rgba(245, 158, 11, 0.45)" if is_dark else "#fcd34d"} !important;
            border-radius: 6px !important;
            padding: 2px 8px !important;
            font-weight: 800 !important;
            font-size: 10px !important;
            letter-spacing: 0.3px !important;
        }}
        .ready-badge {{
            background-color: {"rgba(6, 182, 212, 0.18)" if is_dark else "#cffafe"} !important;
            color: {"#22d3ee" if is_dark else "#0e7490"} !important;
            border: 1px solid {"rgba(6, 182, 212, 0.45)" if is_dark else "#67e8f9"} !important;
            border-radius: 6px !important;
            padding: 2px 8px !important;
            font-weight: 800 !important;
            font-size: 10px !important;
            letter-spacing: 0.3px !important;
        }}

        /* Grid Density Radio Selector */
        div[data-testid="stRadioGroup"][aria-label="Grid Density"],
        div[role="radiogroup"][aria-label="Grid Density"] {{
            background: {"#131722" if is_dark else "#f1f5f9"} !important;
            border: 1.5px solid {"rgba(249, 115, 22, 0.4)" if is_dark else "#cbd5e1"} !important;
            border-radius: 8px !important;
            padding: 2px 4px !important;
            gap: 4px !important;
            display: inline-flex !important;
        }}
        div[data-testid="stRadioGroup"][aria-label="Grid Density"] svg,
        div[role="radiogroup"][aria-label="Grid Density"] svg,
        div[data-testid="stRadioGroup"][aria-label="Grid Density"] [data-testid="stRadioOption"] > div > div > div:first-child,
        div[role="radiogroup"][aria-label="Grid Density"] [data-testid="stRadioOption"] > div > div > div:first-child {{
            display: none !important;
        }}
        div[data-testid="stRadioGroup"][aria-label="Grid Density"] [data-testid="stRadioOption"][data-selected="true"] {{
            background: #f97316 !important;
            border-radius: 6px !important;
        }}
        div[data-testid="stRadioGroup"][aria-label="Grid Density"] [data-testid="stRadioOption"][data-selected="true"] * {{
            color: #000000 !important;
            font-weight: 800 !important;
        }}
        div[data-testid="stRadioGroup"][aria-label="Grid Density"] [data-testid="stRadioOption"]:not([data-selected="true"]) * {{
            color: {"#e2e8f0" if is_dark else "#1e293b"} !important;
            font-weight: 700 !important;
        }}

        /* High-Contrast Light Mode Enhancements */
        {"body, .stMarkdown, .stMarkdown p, [data-testid='stCaptionContainer'] p, .stCaption { color: #0f172a !important; } [data-testid='stMetricLabel'] * { color: #334155 !important; font-weight: 600 !important; } [data-testid='stMetricValue'] * { color: #0f172a !important; font-weight: 800 !important; } [data-testid='stExpander'] { background-color: #ffffff !important; color: #0f172a !important; }" if not is_dark else ""}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)


def create_candlestick_chart(
    candidate: se.StockCandidate,
    is_weekly: bool,
    theme: str,
    height: int = 480,
    compact: bool = False,
) -> go.Figure:
    df = candidate.weekly_df if is_weekly else candidate.df
    if df is None or df.empty:
        df = candidate.df
    p = candidate.pattern
    plot_df = df.tail(90 if compact and not is_weekly else (50 if compact and is_weekly else (120 if not is_weekly else 70)))

    is_dark = (theme == "Dark")
    bg_color = "#0b0e14" if is_dark else "#ffffff"
    grid_color = "#182030" if is_dark else "#e2e8f0"
    text_color = "#94a3b8" if is_dark else "#0f172a"

    # Theme-adaptive high contrast indicator colors
    ema10_color = "#3b82f6" if is_dark else "#1d4ed8"
    ema21_color = "#a855f7" if is_dark else "#7e22ce"
    sma50_color = "#f59e0b" if is_dark else "#b45309"
    sma200_color = "#94a3b8" if is_dark else "#1e293b"
    p1_color = "#22c55e" if is_dark else "#15803d"
    p2_color = "#06b6d4" if is_dark else "#0e7490"
    sl_color = "#ef4444" if is_dark else "#b91c1c"
    volma_color = "#38bdf8" if is_dark else "#0369a1"

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=[0.75, 0.25],
    )

    fig.add_trace(
        go.Candlestick(
            x=plot_df.index,
            open=plot_df["Open"],
            high=plot_df["High"],
            low=plot_df["Low"],
            close=plot_df["Close"],
            increasing_line_color="#22c55e" if is_dark else "#16a34a",
            decreasing_line_color="#ef4444" if is_dark else "#dc2626",
            increasing_fillcolor="#22c55e" if is_dark else "#16a34a",
            decreasing_fillcolor="#ef4444" if is_dark else "#dc2626",
            name="Price",
        ),
        row=1,
        col=1,
    )

    if "EMA10" in plot_df.columns:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["EMA10"], mode="lines", line=dict(color=ema10_color, width=1.8), name="10 EMA"), row=1, col=1)
    if "EMA21" in plot_df.columns:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["EMA21"], mode="lines", line=dict(color=ema21_color, width=1.8), name="21 EMA"), row=1, col=1)
    if "SMA50" in plot_df.columns:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["SMA50"], mode="lines", line=dict(color=sma50_color, width=1.8), name="50 SMA"), row=1, col=1)
    if "SMA200" in plot_df.columns and not is_weekly:
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["SMA200"], mode="lines", line=dict(color=sma200_color, width=1.8, dash="longdash" if not is_dark else "dot"), name="200 SMA"), row=1, col=1)

    # Anchored VWAP from Impulse Pole High
    show_avwap = st.session_state.get("show_avwap", True)
    anchor_date = getattr(p, "pole_end_date", None) or getattr(p, "base_start_date", None) if p else None
    if show_avwap and anchor_date is not None:
        try:
            full_df = candidate.df if (candidate.df is not None and not candidate.df.empty) else plot_df
            avwap_series = se.compute_anchored_vwap(full_df, anchor_date)
            if not avwap_series.empty:
                common_idx = plot_df.index.intersection(avwap_series.index)
                if len(common_idx) >= 1:
                    avwap_plot = avwap_series.loc[common_idx].dropna()
                    if not avwap_plot.empty:
                        avwap_color = "#facc15" if is_dark else "#ca8a04"  # Bright Gold / Yellow
                        fig.add_trace(
                            go.Scatter(
                                x=avwap_plot.index,
                                y=avwap_plot.values,
                                mode="lines",
                                line=dict(color=avwap_color, width=2.0, dash="dash"),
                                name="AVWAP (Pole High)",
                                hovertemplate="AVWAP: %{y:,.2f}<extra></extra>",
                            ),
                            row=1,
                            col=1,
                        )
                        # Add a small anchor marker at the pole peak
                        fig.add_trace(
                            go.Scatter(
                                x=[avwap_plot.index[0]],
                                y=[avwap_plot.values[0]],
                                mode="markers",
                                marker=dict(symbol="triangle-down", size=7 if compact else 9, color=avwap_color),
                                name="AVWAP Anchor",
                                showlegend=False,
                                hoverinfo="skip",
                            ),
                            row=1,
                            col=1,
                        )
        except Exception:
            pass

    if p and p.pivot_price > 0:
        x0 = pd.Timestamp(p.base_start_date)
        x1 = pd.Timestamp(p.base_end_date)
        
        # Base rectangle
        if x0 in plot_df.index or x0 >= plot_df.index[0]:
            base_line_col = "#3b82f6" if is_dark else "#1d4ed8"
            base_fill_col = "rgba(59, 130, 246, 0.10)" if is_dark else "rgba(29, 78, 216, 0.08)"
            fig.add_shape(
                type="rect",
                x0=x0,
                x1=x1,
                y0=p.base_low,
                y1=p.base_high,
                line=dict(color=base_line_col, width=1.8, dash="dash"),
                fillcolor=base_fill_col,
                layer="below",
                row=1,
                col=1,
            )

        # Handle Box overlay for Cup & Handle pattern
        if p.pattern_type == "Cup & Handle" and p.handle_start_date:
            hx0 = pd.Timestamp(p.handle_start_date)
            if hx0 in plot_df.index or hx0 >= plot_df.index[0]:
                h_line_col = "#06b6d4" if is_dark else "#0891b2"
                h_fill_col = "rgba(6, 182, 212, 0.14)" if is_dark else "rgba(8, 145, 178, 0.10)"
                fig.add_shape(
                    type="rect",
                    x0=hx0,
                    x1=x1,
                    y0=p.stop_loss,
                    y1=p.pivot_price,
                    line=dict(color=h_line_col, width=1.8, dash="dot"),
                    fillcolor=h_fill_col,
                    layer="below",
                    row=1,
                    col=1,
                )

        # Multi-stage VCP Contraction Wave Overlays (T1, T2, T3)
        if getattr(p, "vcp_wave_data", None):
            vcp_colors = [
                ("rgba(59, 130, 246, 0.14)" if is_dark else "rgba(29, 78, 216, 0.10)", "#3b82f6" if is_dark else "#1d4ed8"),
                ("rgba(168, 85, 247, 0.14)" if is_dark else "rgba(126, 34, 206, 0.10)", "#a855f7" if is_dark else "#7e22ce"),
                ("rgba(6, 182, 212, 0.16)" if is_dark else "rgba(14, 116, 144, 0.12)", "#06b6d4" if is_dark else "#0e7490"),
            ]
            for idx, wave in enumerate(p.vcp_wave_data):
                wx0 = pd.Timestamp(wave["start"])
                wx1 = pd.Timestamp(wave["end"])
                if wx1 >= plot_df.index[0]:
                    fill_col, line_col = vcp_colors[min(idx, len(vcp_colors) - 1)]
                    fig.add_shape(
                        type="rect",
                        x0=wx0,
                        x1=wx1,
                        y0=wave["low"],
                        y1=wave["high"],
                        line=dict(color=line_col, width=1.5, dash="dashdot"),
                        fillcolor=fill_col,
                        layer="below",
                        row=1,
                        col=1,
                    )
                    fig.add_annotation(
                        x=wx1,
                        y=wave["high"],
                        text=f"{wave['label']} (-{wave['depth']:.1f}%)",
                        showarrow=False,
                        yshift=8 if compact else 12,
                        font=dict(size=8 if compact else 10, color=line_col, family="Inter, sans-serif"),
                        row=1,
                        col=1,
                    )

        # Pivot 1: Breakout Line
        fig.add_shape(
            type="line",
            x0=plot_df.index[max(0, len(plot_df) - 40)],
            x1=plot_df.index[-1],
            y0=p.pivot_price,
            y1=p.pivot_price,
            line=dict(color=p1_color, width=2.2, dash="dash"),
            row=1,
            col=1,
        )

        p1_bg = "#14532d" if is_dark else "#dcfce7"
        p1_fg = "#86efac" if is_dark else "#14532d"
        fig.add_annotation(
            x=plot_df.index[-1],
            y=p.pivot_price,
            text=f"P1: {p.pivot_price:,.1f}" if compact else f"PIVOT 1: {p.pivot_price:,.2f}",
            showarrow=True,
            arrowhead=2,
            arrowsize=1,
            arrowwidth=1.5 if compact else 1.8,
            arrowcolor=p1_color,
            ax=36 if compact else 48,
            ay=0,
            bgcolor=p1_bg,
            font=dict(color=p1_fg, size=8 if compact else 10, family="monospace"),
            row=1,
            col=1,
        )

        # Pivot 2: 5-Day Avg Close Anticipation Line
        if getattr(p, "pivot_2_price", 0) > 0:
            fig.add_shape(
                type="line",
                x0=plot_df.index[max(0, len(plot_df) - 20)],
                x1=plot_df.index[-1],
                y0=p.pivot_2_price,
                y1=p.pivot_2_price,
                line=dict(color=p2_color, width=2.0, dash="dot"),
                row=1,
                col=1,
            )

            p2_bg = "#0e3a47" if is_dark else "#cffafe"
            p2_fg = "#67e8f9" if is_dark else "#083344"
            fig.add_annotation(
                x=plot_df.index[-1],
                y=p.pivot_2_price,
                text=f"P2: {p.pivot_2_price:,.1f}" if compact else f"PIVOT 2 (5D): {p.pivot_2_price:,.2f}",
                showarrow=True,
                arrowhead=2,
                arrowsize=1,
                arrowwidth=1.5 if compact else 1.8,
                arrowcolor=p2_color,
                ax=40 if compact else 56,
                ay=-12 if compact else -16,
                bgcolor=p2_bg,
                font=dict(color=p2_fg, size=8 if compact else 10, family="monospace"),
                row=1,
                col=1,
            )

        # Stop Loss Line
        fig.add_shape(
            type="line",
            x0=x0,
            x1=plot_df.index[-1],
            y0=p.stop_loss,
            y1=p.stop_loss,
            line=dict(color=sl_color, width=1.8, dash="dot"),
            row=1,
            col=1,
        )

    colors = ["#22c55e" if c >= o else "#ef4444" for c, o in zip(plot_df["Close"], plot_df["Open"])] if is_dark else ["#16a34a" if c >= o else "#dc2626" for c, o in zip(plot_df["Close"], plot_df["Open"])]
    fig.add_trace(
        go.Bar(
            x=plot_df.index,
            y=plot_df["Volume"],
            marker_color=colors,
            opacity=0.85,
            name="Volume",
        ),
        row=2,
        col=1,
    )
    if "VolMA20" in plot_df.columns:
        fig.add_trace(
            go.Scatter(
                x=plot_df.index,
                y=plot_df["VolMA20"],
                mode="lines",
                line=dict(color=volma_color, width=1.5),
                name="Vol MA 20",
            ),
            row=2,
            col=1,
        )

    fig.update_layout(
        height=height,
        margin=dict(l=8, r=50 if compact else 70, t=10 if compact else 25, b=10),
        plot_bgcolor=bg_color,
        paper_bgcolor=bg_color,
        font=dict(color=text_color, size=9 if compact else 11),
        xaxis_rangeslider_visible=False,
        showlegend=not compact,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0) if not compact else None,
        hovermode="x unified",
    )
    fig.update_xaxes(showgrid=True, gridcolor=grid_color, gridwidth=1, tickfont=dict(color=text_color, size=9 if compact else 10))
    fig.update_yaxes(showgrid=True, gridcolor=grid_color, gridwidth=1, tickfont=dict(color=text_color, size=9 if compact else 10))
    return fig


def _badge_dot(score: float) -> str:
    if score >= 80:
        return "🟢"
    elif score >= 65:
        return "🟠"
    else:
        return "⚪"


def _badge_class(score: float) -> str:
    return "prime-badge" if score >= 80 else ("dev-badge" if score >= 65 else "avoid-badge")


def clean_html(raw_html: str) -> str:
    """Strip leading/trailing whitespace from each line and discard blank lines.
    This guarantees that CommonMark Markdown never misinterprets indented HTML as code blocks."""
    lines = [line.strip() for line in raw_html.strip().splitlines() if line.strip()]
    return "".join(lines)


def _cand_extension(cand: Any) -> float:
    if hasattr(cand, "extension_21_pct"):
        try:
            return float(cand.extension_21_pct)
        except Exception:
            pass
    if hasattr(cand, "df") and cand.df is not None and not cand.df.empty and "EMA21" in cand.df.columns:
        try:
            c = float(cand.df["Close"].iloc[-1])
            ema = float(cand.df["EMA21"].iloc[-1])
            if ema > 0:
                return float((c - ema) / ema * 100.0)
        except Exception:
            pass
    return 0.0


def _cand_is_extended(cand: Any) -> bool:
    if hasattr(cand, "is_extended"):
        try:
            return bool(cand.is_extended)
        except Exception:
            pass
    return _cand_extension(cand) > 8.0


def _cand_setup_label(cand: Any) -> str:
    if _cand_is_extended(cand):
        return "EXTENDED — Wait for Pullback"
    if hasattr(cand, "setup_label"):
        try:
            return str(cand.setup_label)
        except Exception:
            pass
    score = getattr(cand, "final_score", 0.0)
    if score >= 80:
        return "PRIME SETUP"
    if score >= 65:
        return "DEVELOPING"
    return "AVOID / WAIT"


def render_grid_tile(cand: se.StockCandidate, theme: str, is_weekly: bool, idx: int = 0, cols_per_row: int = 2) -> None:
    """Minimal header + compact chart + facts + SGV breakdown + deep dive for one stock inside the screener grid."""
    p = cand.pattern
    m = cand.metrics or {}
    tightness = m.get("tightness", 0.0)
    pattern_name = getattr(p, "pattern_type", None) or "Consolidation"
    contractions_info = getattr(p, "contractions_info", None)
    desc_extra = f" ({contractions_info})" if contractions_info else ""
    pivot_dist = f"{p.distance_to_pivot_pct:+.1f}% to pivot" if p else ""
    base_shape = getattr(p, "base_shape", "") or "Orderly U-Shape"
    ready_type = getattr(p, "ready_setup_type", "")

    currency_symbol = "₹" if cand.exchange in ["NSE", "BSE"] else "$"
    chg_color = "#22c55e" if cand.change_pct >= 0 else "#ef4444"
    dot = _badge_dot(cand.final_score)
    badge_cls = _badge_class(cand.final_score)

    is_dark = (theme == "Dark")
    card_bg = "#0d111a" if is_dark else "#ffffff"
    card_border = "#1e2638" if is_dark else "#cbd5e1"
    card_title_color = "#ffffff" if is_dark else "#0f172a"
    card_sub_color = "#94a3b8" if is_dark else "#475569"
    badge_bg_subtle = "#182030" if is_dark else "#e2e8f0"
    badge_text_subtle = "#94a3b8" if is_dark else "#334155"
    pivot_dist_color = "#38bdf8" if is_dark else "#0284c7"
    strip1_bg = "#111622" if is_dark else "#f1f5f9"
    strip1_border = "#1e2638" if is_dark else "#cbd5e1"
    strip1_text = "#cbd5e1" if is_dark else "#0f172a"
    strip2_bg = "linear-gradient(90deg, #091322, #0d1a2d)" if is_dark else "linear-gradient(90deg, #f0fdf4, #e0f2fe)"
    strip2_border = "#1e3a5f" if is_dark else "#bae6fd"
    strip2_text = "#cbd5e1" if is_dark else "#0f172a"
    rr_color = "#38bdf8" if is_dark else "#0284c7"
    alloc_color = "#38bdf8" if is_dark else "#0284c7"
    qty_color = "#4ade80" if is_dark else "#16a34a"
    risk_color = "#f87171" if is_dark else "#dc2626"

    # Focus List state
    focus_list = st.session_state.setdefault("focus_list", set())
    is_pinned = cand.input_ticker in focus_list

    # Safe status / Warning Badges
    cand_ext = _cand_extension(cand)
    cand_is_ext = _cand_is_extended(cand)
    cand_label = _cand_setup_label(cand)

    # Permanent SGV score badge (Always visible)
    score_badge_html = f'<span class="{badge_cls}" style="font-size:10px; font-weight:800; padding:2px 7px; border-radius:5px; letter-spacing:0.3px;">{dot} SGV {cand.final_score:.1f}</span>'

    # Secondary status badge (Extended warning or Ready setup type)
    status_badge_html = ""
    if cand_is_ext:
        status_badge_html = f'<span class="extended-badge">⚠️ EXTENDED (+{cand_ext:.1f}%)</span>'
    elif p and getattr(p, "is_ready_now", False) and ready_type:
        ready_icon = "🌊" if "10 EMA" in ready_type else "🎯"
        status_badge_html = f'<span class="ready-badge">{ready_icon} {ready_type}</span>'
    elif cand_label and cand_label not in ["PRIME SETUP", "DEVELOPING", "AVOID / WAIT"]:
        status_badge_html = f'<span style="font-size:9.5px; color:{card_sub_color}; opacity:0.85;">{cand_label}</span>'

    # Base shape color
    shape_color = "#ef4444" if "Violent" in base_shape else ("#4ade80" if is_dark else "#16a34a")
    shape_html = f'<span style="color:{shape_color}; font-weight:700;">{base_shape}</span>'

    # Trade Execution & Position Sizing Setup (Pivot 2 Entry, 4% SL, 1:3 RR, dynamically computed risk & alloc caps)
    capital = float(st.session_state.get("default_capital", 140000.0))
    risk_pct = float(st.session_state.get("default_risk_pct", 1.0))
    max_risk_cash = capital * (risk_pct / 100.0)
    max_alloc_cap = float(st.session_state.get("max_alloc_per_stock", 40000.0))

    p2_val = getattr(p, "pivot_2_price", 0.0) if p else 0.0
    if p2_val > 0:
        entry_price = p2_val
        entry_label = "Pivot 2"
    else:
        entry_price = float(cand.current_price) if cand.current_price > 0 else 1.0
        entry_label = "CMP"

    # User's exact mathematical rules: 4% SL below Entry, 1:3 RR (+12%) Target
    stop_loss_price = entry_price * 0.96
    per_share_risk = max(0.01, entry_price * 0.04)
    target_3r_price = entry_price * 1.12

    # Position sizing: Risk strictly capped at max_risk_cash (₹1400), Allocation capped at max_alloc_cap (₹40,000)
    qty_by_risk = int(max_risk_cash / per_share_risk) if per_share_risk > 0 else 0
    qty_by_cap = int(max_alloc_cap / entry_price) if entry_price > 0 else 0
    suggested_qty = max(1, min(qty_by_risk, qty_by_cap))
    suggested_alloc = suggested_qty * entry_price
    actual_risk_cash = suggested_qty * per_share_risk
    actual_risk_pct = (actual_risk_cash / capital) * 100.0 if capital > 0 else 0.0

    # Header Card with Pin action: unified 48px height
    hdr_c1, hdr_c2 = st.columns([8.2, 1.8])
    with hdr_c1:
        card_html = clean_html(f"""
            <div style="background-color: {card_bg}; border: 1.5px solid {card_border}; border-radius: 8px; padding: 6px 10px; height: 48px; box-sizing: border-box; display: flex; flex-direction: column; justify-content: space-between; margin-bottom: 2px; box-shadow: {'0 0 10px rgba(0,0,0,0.2)' if is_dark else '0 1px 3px rgba(0,0,0,0.06)'};">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <div style="display:flex; align-items:center; gap:5px; overflow:hidden; white-space:nowrap;">
                        <span style="font-size: 14.5px; font-weight: 800; color: {card_title_color}; letter-spacing: 0.5px;">{dot} {cand.input_ticker}</span>
                        <span style="font-size: 9.5px; font-weight: 700; color: {badge_text_subtle}; background: {badge_bg_subtle}; padding: 1px 5px; border-radius: 4px;">{cand.exchange}</span>
                        {score_badge_html}
                        {status_badge_html}
                    </div>
                    <div style="text-align: right; white-space:nowrap;">
                        <span style="font-size: 14.5px; font-weight: 900; color: {card_title_color};">{currency_symbol}{cand.current_price:,.2f}</span>
                        <span style="font-size: 11px; font-weight: 700; color: {chg_color}; margin-left: 2px; font-variant-numeric: tabular-nums;">({cand.change_pct:+.2f}%)</span>
                    </div>
                </div>
                <div style="display:flex; justify-content:space-between; align-items:center; font-size: 10.5px; color: {card_sub_color}; font-weight: 500;">
                    <div style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">
                        {pattern_name}{desc_extra} &middot; {shape_html} &middot; <span style="color: #f97316; font-weight: 700;">Tight {tightness:.1f}%</span>
                        {f' &middot; <span style="color: {pivot_dist_color}; font-weight: 600;">{pivot_dist}</span>' if pivot_dist else ''}
                    </div>
                    <div style="white-space:nowrap; margin-left:6px; font-size: 10px; opacity: 0.9;">
                        <span>P2: <b>{currency_symbol}{entry_price:,.2f}</b></span>
                    </div>
                </div>
            </div>
        """)
        st.markdown(card_html, unsafe_allow_html=True)
    with hdr_c2:
        pin_label = "★ Pinned" if is_pinned else "☆ Pin"
        marker_cls = "pin-marker-pinned" if is_pinned else "pin-marker-unpinned"
        st.markdown(f'<div class="{marker_cls}" style="display:none;"></div>', unsafe_allow_html=True)
        if st.button(pin_label, key=f"pin_{cand.input_ticker}_{idx}", use_container_width=True):
            if is_pinned:
                focus_list.remove(cand.input_ticker)
            else:
                focus_list.add(cand.input_ticker)
            st.rerun()

    chart_height = 285 if cols_per_row == 2 else (255 if cols_per_row == 3 else 230)
    fig = create_candlestick_chart(cand, is_weekly=is_weekly, theme=theme, height=chart_height, compact=True)
    st.plotly_chart(
        fig,
        use_container_width=True,
        config={"displayModeBar": False},
        key=f"grid_chart_{cand.input_ticker}_{idx}",
    )

    # AVWAP Status Tag
    avwap_status_html = ""
    is_above_avwap = getattr(p, "is_above_avwap", None)
    avwap_val = getattr(p, "avwap_price", 0.0)
    if is_above_avwap is True:
        avwap_status_html = '<span style="color:#4ade80; font-weight:700;" title="Institutional Absorption Confirmed: Price is above Anchored VWAP from pole swing high">⚓ Above AVWAP</span>'
    elif is_above_avwap is False and avwap_val > 0:
        diff_pct = getattr(p, "avwap_diff_pct", 0.0)
        avwap_status_html = f'<span style="color:#f59e0b; font-weight:600;" title="Price is below Anchored VWAP from pole swing high">⚓ Below AVWAP ({diff_pct:+.1f}%)</span>'

    # Strip 1: Trade Levels (Entry / Stop Loss / Target / Risk-Reward)
    p1_info = f"<span><b>P1:</b> {currency_symbol}{p.pivot_price:,.2f}</span>" if (p and p.pivot_price > 0) else ""
    strips_html = clean_html(f"""
        <div style="display:flex; justify-content:space-between; font-size:11px; font-weight:600; color:{strip1_text}; background:{strip1_bg}; padding:5px 10px; border-radius:6px; margin:2px 0 3px 0; border:1px solid {strip1_border};">
            <span><b>Entry ({entry_label}):</b> {currency_symbol}{entry_price:,.2f}</span>
            {p1_info}
            <span><b>Stop (-4.0%):</b> {currency_symbol}{stop_loss_price:,.2f}</span>
            <span><b>Target (3R/+12%):</b> {currency_symbol}{target_3r_price:,.2f}</span>
            <span style="color:{rr_color};"><b>R:R:</b> 1 : 3.0</span>
        </div>
        <div style="display:flex; justify-content:space-between; align-items:center; font-size:11px; font-weight:600; color:{strip2_text}; background:{strip2_bg}; padding:5px 10px; border-radius:6px; margin:2px 0 6px 0; border:1px solid {strip2_border};">
            <span>💼 <b>Alloc:</b> <span style="color:{alloc_color}; font-weight:700;">{currency_symbol}{suggested_alloc:,.0f}</span> <span style="font-size:9.5px; opacity:0.8;">(≤{currency_symbol}{max_alloc_cap:,.0f})</span></span>
            <span>📦 <b>Qty:</b> <span style="color:{qty_color}; font-weight:700;">{suggested_qty:,} shares</span></span>
            <span>🛡️ <b>Risk:</b> <span style="color:{risk_color}; font-weight:700;">{currency_symbol}{actual_risk_cash:,.0f}</span> <span style="font-size:9.5px; opacity:0.8;">({actual_risk_pct:.1f}%)</span></span>
            {f'<span>{avwap_status_html}</span>' if avwap_status_html else ''}
        </div>
    """)
    st.markdown(strips_html, unsafe_allow_html=True)

    with st.expander("📊 SGV breakdown & blueprint", expanded=False):
        for sec in cand.sections:
            pct = (sec.raw / sec.max_points * 100.0) if sec.max_points else 0.0
            wpts = sec.weighted
            bar_col1, bar_col2 = st.columns([7, 3])
            with bar_col1:
                st.progress(min(max(pct / 100.0, 0.0), 1.0), text=sec.name)
            with bar_col2:
                st.caption(f"{wpts:.1f} pts ({int(sec.weight * 100)}%)")

    if st.button(f"🔍 Deep dive into {cand.input_ticker} →", key=f"deepdive_{cand.input_ticker}_{idx}", use_container_width=True):
        st.session_state["selected_ticker"] = cand.input_ticker
        st.session_state["view_mode"] = "single"
        st.rerun()

    st.markdown('<div style="height: 12px;"></div>', unsafe_allow_html=True)


def render_grid_view(filtered_results: List[se.StockCandidate], theme: str, is_weekly: bool) -> None:
    """Scroll-through screener grid: every filtered candidate, ranked by SGV score, side-by-side.
    Renders in batches of BATCH_SIZE with a 'Load more' button for high performance."""
    BATCH_SIZE = 12

    ranked = sorted(
        [r for r in filtered_results if not r.df.empty],
        key=lambda r: r.final_score,
        reverse=True,
    )

    if not ranked:
        st.warning("No candidates match current filter.")
        return

    if "grid_visible_count" not in st.session_state:
        st.session_state["grid_visible_count"] = BATCH_SIZE

    visible_count = min(st.session_state["grid_visible_count"], len(ranked))
    visible = ranked[:visible_count]

    # Grid Control Bar: Pin Top 7, Clear Pins, and Grid Density Switcher (2 / 3 / 4 Columns)
    ctrl_col1, ctrl_col2, ctrl_col3 = st.columns([5, 4, 3])
    with ctrl_col1:
        st.markdown(f"##### 🧩 Showing {visible_count} of {len(ranked)}, ranked by SGV score")
    with ctrl_col2:
        pin_c1, pin_c2 = st.columns(2)
        with pin_c1:
            if st.button("📌 Pin Top 7 Setups", key="pin_top_7_btn", use_container_width=True):
                focus_set = st.session_state.setdefault("focus_list", set())
                for r in ranked[:7]:
                    focus_set.add(r.input_ticker)
                st.rerun()
        with pin_c2:
            focus_set = st.session_state.setdefault("focus_list", set())
            if focus_set:
                if st.button(f"🗑️ Clear Pins ({len(focus_set)})", key="clear_pins_btn", use_container_width=True):
                    st.session_state["focus_list"] = set()
                    st.rerun()
    with ctrl_col3:
        cols_options = [2, 3, 4]
        current_cols = st.session_state.get("grid_cols", 2)
        cols_idx = cols_options.index(current_cols) if current_cols in cols_options else 0
        selected_density = st.radio(
            "Grid Density",
            cols_options,
            index=cols_idx,
            format_func=lambda x: f"{x} Cards / Row",
            horizontal=True,
            key="grid_cols_radio",
        )
        if selected_density != st.session_state.get("grid_cols", 2):
            st.session_state["grid_cols"] = selected_density
            st.rerun()

    st.caption("Legend: 🔵 10 EMA | 🟣 21 EMA | 🟠 50 SMA | 🟢 Dashed Breakout Pivot (P1) | 🔷 P2 Anticipation | 🔴 Dotted Stop Loss")

    cols_per_row = st.session_state.get("grid_cols", 2)
    for i in range(0, len(visible), cols_per_row):
        row_cands = visible[i:i + cols_per_row]
        cols = st.columns(cols_per_row)
        for c_idx, (col, cand) in enumerate(zip(cols, row_cands)):
            with col:
                render_grid_tile(cand, theme, is_weekly, idx=i + c_idx, cols_per_row=cols_per_row)

    if visible_count < len(ranked):
        remaining = len(ranked) - visible_count
        load_num = min(BATCH_SIZE, remaining)
        if st.button(f"⬇ Load {load_num} more ({remaining} remaining)", key="load_more_grid_btn", use_container_width=True):
            st.session_state["grid_visible_count"] += BATCH_SIZE
            st.rerun()


HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".scan_history.json")


def _is_cloud_hosted() -> bool:
    """Detect shared cloud hosting (e.g. Streamlit Community Cloud) so user scan history stays private per session."""
    return (
        os.path.exists("/mount/src")
        or os.environ.get("STREAMLIT_SHARING_MODE") is not None
        or os.environ.get("HOME", "").startswith("/home/appuser")
    )


def load_scan_history_from_disk() -> List[Dict[str, Any]]:
    """Loads up to the last 2 saved scan histories from disk (local mode only)."""
    if _is_cloud_hosted():
        return []
    try:
        if os.path.exists(HISTORY_FILE):
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data[-2:]
    except Exception:
        pass
    return []


def save_scan_history_to_disk(history: List[Dict[str, Any]]) -> None:
    """Persists up to the last 2 scan histories (summary rows) to disk (local mode only)."""
    if _is_cloud_hosted():
        return
    try:
        serializable = []
        for h in history[-2:]:
            entry = {k: v for k, v in h.items() if k != "results"}
            serializable.append(entry)
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(serializable, f, indent=2)
    except Exception:
        pass


def create_history_record(source_name: str, results: List[Any]) -> Dict[str, Any]:
    """Builds a structured scan record capturing the sheet name, timestamp, and stock metrics."""
    now_str = datetime.now().strftime("%d %b %Y, %I:%M %p")
    summary_rows = []
    for r in results:
        p = r.pattern
        summary_rows.append({
            "Ticker": r.input_ticker,
            "Company": r.company_name or r.input_ticker,
            "SGV Score": round(float(r.final_score), 1),
            "Setup": _cand_setup_label(r),
            "Price": float(r.current_price),
            "Change %": f"{r.change_pct:+.2f}%",
            "Exchange": r.exchange,
            "Pattern": getattr(p, "pattern_type", "Consolidation") if p else "Consolidation",
            "Pivot 2": getattr(p, "pivot_2_price", 0.0) if p else 0.0,
            "Ready": "🎯 Ready" if (p and getattr(p, "is_ready_now", False)) else "⏳ Coiling",
        })

    summary_rows.sort(key=lambda x: x["SGV Score"], reverse=True)

    prime_count = sum(1 for r in results if r.final_score >= 80)
    dev_count = sum(1 for r in results if 65 <= r.final_score < 80)
    top_stock = summary_rows[0]["Ticker"] if summary_rows else "N/A"
    top_score = summary_rows[0]["SGV Score"] if summary_rows else 0.0

    return {
        "id": datetime.now().strftime("%Y%m%d_%H%M%S"),
        "timestamp": now_str,
        "source_name": source_name,
        "total_scanned": len(results),
        "prime_count": prime_count,
        "developing_count": dev_count,
        "top_stock": top_stock,
        "top_score": top_score,
        "summary_rows": summary_rows,
        "results": results,
    }


def render_history_center() -> None:
    """Renders the interactive Scan History Center displaying the last 2 sheets scanned with stock names and SGVscores."""
    history = st.session_state.get("scan_history", [])

    st.markdown(
        clean_html("""
        <div style="background: linear-gradient(135deg, rgba(249, 115, 22, 0.12), rgba(234, 88, 12, 0.05)); border: 1.5px solid rgba(249, 115, 22, 0.4); border-radius: 10px; padding: 12px 18px; margin-bottom: 14px;">
            <div style="display: flex; justify-content: space-between; align-items: center;">
                <div style="display: flex; align-items: center; gap: 10px;">
                    <span style="font-size: 22px;">🕒</span>
                    <div>
                        <span style="font-size: 16px; font-weight: 800; color: #f97316;">Scan History Center &mdash; Last 2 Scanned Sheets</span><br>
                        <span style="font-size: 11.5px; color: var(--sovex-muted); font-weight: 500;">Access, compare, and reload your previous stock scans with their respective stock names and SGVscores</span>
                    </div>
                </div>
            </div>
        </div>
        """),
        unsafe_allow_html=True,
    )

    if not history:
        st.info("ℹ️ No scan history recorded yet. Run a scan on any CSV sheet, preset basket, or pasted tickers to automatically preserve history.")
        return

    sheet_latest = history[-1]
    sheet_prev = history[-2] if len(history) >= 2 else None

    tab_titles = [f"📄 Sheet 1 (Latest: {sheet_latest.get('source_name', 'Scan 1')[:22]})"]
    if sheet_prev:
        tab_titles.append(f"📄 Sheet 2 (Previous: {sheet_prev.get('source_name', 'Scan 2')[:22]})")
        tab_titles.append("⚖️ Compare Both Sheets")

    tabs = st.tabs(tab_titles)

    def _render_sheet_tab(sheet_data: Dict[str, Any], tab_ctx: Any, sheet_num: int) -> None:
        with tab_ctx:
            # Metrics Bar
            m1, m2, m3, m4, m5 = st.columns(5)
            with m1:
                st.metric("📁 Source Sheet", sheet_data.get("source_name", "N/A")[:20])
            with m2:
                st.metric("🕒 Scan Time", sheet_data.get("timestamp", "N/A"))
            with m3:
                st.metric("📊 Total Stocks", f"{sheet_data.get('total_scanned', 0)}")
            with m4:
                st.metric("⭐ Prime (≥80)", f"{sheet_data.get('prime_count', 0)}")
            with m5:
                st.metric("🏆 Top Scorer", f"{sheet_data.get('top_stock', 'N/A')} ({sheet_data.get('top_score', 0):.1f})")

            # Actions
            btn_col1, btn_col2, _ = st.columns([2.5, 2.5, 5])
            with btn_col1:
                if sheet_data.get("results"):
                    if st.button(f"🔄 Load Sheet {sheet_num} into Live View", key=f"load_hist_btn_{sheet_num}", use_container_width=True, type="primary"):
                        st.session_state["scan_results"] = sheet_data["results"]
                        if sheet_data["results"]:
                            st.session_state["selected_ticker"] = sheet_data["results"][0].input_ticker
                        st.session_state["show_history_view"] = False
                        st.success(f"Loaded Sheet {sheet_num} into live dashboard!")
                        st.rerun()
            with btn_col2:
                df_exp = pd.DataFrame(sheet_data.get("summary_rows", []))
                csv_bytes = df_exp.to_csv(index=False)
                st.download_button(
                    label=f"📥 Download Sheet {sheet_num} CSV",
                    data=csv_bytes,
                    file_name=f"sovex_history_sheet_{sheet_num}.csv",
                    mime="text/csv",
                    key=f"dl_hist_btn_{sheet_num}",
                    use_container_width=True,
                )

            # Table
            st.markdown(f"##### 📋 Respected Stock Names & SGVscores ({len(sheet_data.get('summary_rows', []))} stocks)")
            s_q = st.text_input(f"🔍 Search Sheet {sheet_num} by Ticker or Company", key=f"search_hist_input_{sheet_num}").strip().lower()

            raw_rows = sheet_data.get("summary_rows", [])
            display_rows = raw_rows
            if s_q:
                display_rows = [r for r in raw_rows if s_q in r.get("Ticker", "").lower() or s_q in r.get("Company", "").lower()]

            if display_rows:
                df_table = pd.DataFrame(display_rows)
                st.dataframe(
                    df_table,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "Ticker": st.column_config.TextColumn("Stock Ticker", help="Stock / Scrip Symbol"),
                        "Company": st.column_config.TextColumn("Company Name"),
                        "SGV Score": st.column_config.NumberColumn("SGV Score", format="%.1f", help="SGVscore (0 to 100)"),
                        "Setup": st.column_config.TextColumn("Setup Rating"),
                        "Price": st.column_config.NumberColumn("CMP", format="₹%.2f"),
                        "Change %": st.column_config.TextColumn("Day Change"),
                        "Pattern": st.column_config.TextColumn("Pattern"),
                        "Pivot 2": st.column_config.NumberColumn("Pivot 2 Level", format="₹%.2f"),
                        "Ready": st.column_config.TextColumn("Trigger Status"),
                    },
                )
            else:
                st.caption("No matching stocks found.")

    _render_sheet_tab(sheet_latest, tabs[0], 1)

    if sheet_prev and len(tabs) >= 3:
        _render_sheet_tab(sheet_prev, tabs[1], 2)

        with tabs[2]:
            st.markdown("##### ⚖️ Side-by-Side Comparison of Last 2 Sheets")
            c1, c2 = st.columns(2)
            with c1:
                st.markdown(f"**Sheet 1 (Latest):** `{sheet_latest.get('source_name', 'N/A')}` &bull; {sheet_latest.get('total_scanned', 0)} stocks")
            with c2:
                st.markdown(f"**Sheet 2 (Previous):** `{sheet_prev.get('source_name', 'N/A')}` &bull; {sheet_prev.get('total_scanned', 0)} stocks")

            dict_1 = {r["Ticker"]: r for r in sheet_latest.get("summary_rows", [])}
            dict_2 = {r["Ticker"]: r for r in sheet_prev.get("summary_rows", [])}

            common_tickers = sorted(list(set(dict_1.keys()) & set(dict_2.keys())))
            if common_tickers:
                st.markdown(f"###### 🔗 {len(common_tickers)} Common Stock(s) Found in Both Sheets")
                comp_rows = []
                for t in common_tickers:
                    r1 = dict_1[t]
                    r2 = dict_2[t]
                    s1 = float(r1["SGV Score"])
                    s2 = float(r2["SGV Score"])
                    diff = s1 - s2
                    diff_str = f"+{diff:.1f}" if diff > 0 else (f"{diff:.1f}" if diff < 0 else "0.0")
                    comp_rows.append({
                        "Ticker": t,
                        "Company": r1.get("Company", t),
                        "Sheet 1 SGV (Latest)": s1,
                        "Sheet 2 SGV (Previous)": s2,
                        "Score Change (Δ)": diff_str,
                        "Latest Price": r1.get("Price", 0.0),
                        "Latest Setup": r1.get("Setup", "N/A"),
                    })
                st.dataframe(pd.DataFrame(comp_rows), use_container_width=True, hide_index=True)
            else:
                st.info("The two sheets scanned different stock universes. You can browse and export each sheet under its respective tab above!")


def main() -> None:
    st.set_page_config(
        page_title="SOVEX PRO | Pre-Breakout Contraction Scanner",
        page_icon="⚡",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    if "theme" not in st.session_state:
        st.session_state["theme"] = "Dark"
    if "scan_results" not in st.session_state:
        st.session_state["scan_results"] = []
    if "selected_ticker" not in st.session_state:
        st.session_state["selected_ticker"] = ""
    if "manual_overrides" not in st.session_state:
        st.session_state["manual_overrides"] = {}
    if "scan_history" not in st.session_state:
        st.session_state["scan_history"] = load_scan_history_from_disk()
    if "show_history_view" not in st.session_state:
        st.session_state["show_history_view"] = False

    st.session_state.setdefault("default_capital", 140000.0)
    st.session_state.setdefault("default_risk_pct", 1.0)
    st.session_state.setdefault("max_alloc_per_stock", 40000.0)
    st.session_state.setdefault("show_avwap", True)

    refresh_manual_scores(st.session_state["scan_results"])

    inject_custom_css(st.session_state["theme"])
    set_background("assets/bg.jpg", is_dark=(st.session_state["theme"] == "Dark"))

    # Top Brand and Contact Header
    st.markdown(
        clean_html("""
        <div style="text-align:right; color:var(--sovex-muted); font-size:11px; padding:2px 0 4px 0;">
            ✉️ sovanghosh2468@gmail.com &nbsp;&nbsp; 𝕏 @MrSGV8519 &nbsp;&nbsp; 📷 sovex.capital
        </div>
        """),
        unsafe_allow_html=True,
    )
    top_c1, top_c2, top_c3, top_c4, top_c5 = st.columns([3.6, 1.8, 1.3, 1.5, 1.8])
    with top_c1:
        st.markdown(
            clean_html("""
            <div style="display: flex; align-items: center; gap: 10px;">
                <div style="background: linear-gradient(135deg, #f97316, #ea580c); color: white; width: 34px; height: 34px; border-radius: 8px; display: flex; align-items: center; justify-content: center; font-weight: 900; font-size: 18px; box-shadow: 0 0 10px rgba(249, 115, 22, 0.5);">⚡</div>
                <div>
                    <span style="font-size: 20px; font-weight: 800; letter-spacing: -0.5px;">SOVEX <span style="color: #f97316;">PRO</span></span>
                    <span style="background: rgba(249, 115, 22, 0.15); color: #fb923c; font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 4px; margin-left: 6px; border: 1px solid rgba(249, 115, 22, 0.3);">V2.5</span><br>
                    <span style="font-size: 11px; color: var(--sovex-muted); font-weight: 500;">Institutional SGVscore Base Contraction & VCP Scanner</span>
                </div>
            </div>
            """),
            unsafe_allow_html=True,
        )
    with top_c2:
        market_mode = st.selectbox(
            "Market Routing",
            ["Auto (NSE / BSE / US)", "NSE only", "BSE only", "US only"],
            index=0,
        )
    with top_c3:
        theme_label = "☀️ Light Theme" if st.session_state["theme"] == "Dark" else "🌙 Dark Theme"
        if st.button(theme_label, use_container_width=True):
            st.session_state["theme"] = "Light" if st.session_state["theme"] == "Dark" else "Dark"
            st.rerun()
    with top_c4:
        hist_count = len(st.session_state.get("scan_history", []))
        is_hist_active = st.session_state.get("show_history_view", False)
        hist_label = f"🕒 History ({hist_count}/2)" if hist_count > 0 else "🕒 History"
        if st.button(hist_label, key="top_history_toggle_btn", use_container_width=True, type="primary" if is_hist_active else "secondary"):
            st.session_state["show_history_view"] = not is_hist_active
            st.rerun()
    with top_c5:
        if st.session_state["scan_results"]:
            exp_col1, exp_col2 = st.columns(2)
            with exp_col1:
                focus_set = st.session_state.get("focus_list", set())
                prime_ticks = []
                for r in st.session_state["scan_results"]:
                    if (focus_set and r.input_ticker in focus_set) or (not focus_set and r.final_score >= 65 and r.resolved_symbol):
                        exch_prefix = "NSE:" if r.exchange == "NSE" else ("BSE:" if r.exchange == "BSE" else "")
                        prime_ticks.append(f"{exch_prefix}{r.input_ticker}")
                tv_text = ", ".join(prime_ticks)
                wl_label = f"⭐ Focus ({len(focus_set)})" if focus_set else "📋 Watchlist"
                st.download_button(
                    wl_label,
                    data=tv_text,
                    file_name="sovex_focus_watchlist.txt" if focus_set else "sovex_watchlist.txt",
                    mime="text/plain",
                    use_container_width=True,
                )
            with exp_col2:
                export_rows = []
                cap_val = float(st.session_state.get("default_capital", 140000.0))
                risk_p = float(st.session_state.get("default_risk_pct", 1.0))
                target_risk = cap_val * (risk_p / 100.0)
                alloc_cap = float(st.session_state.get("max_alloc_per_stock", 40000.0))

                for r in st.session_state["scan_results"]:
                    p_curr = r.pattern
                    p2_p = getattr(p_curr, "pivot_2_price", 0.0) if p_curr else 0.0
                    entry_ref = p2_p if p2_p > 0 else (float(r.current_price) if r.current_price > 0 else 1.0)
                    sl_ref = entry_ref * 0.96
                    ps_risk = max(0.01, entry_ref * 0.04)
                    q_by_r = int(target_risk / ps_risk) if ps_risk > 0 else 0
                    q_by_c = int(alloc_cap / entry_ref) if entry_ref > 0 else 0
                    s_qty = max(1, min(q_by_r, q_by_c))
                    s_alloc = s_qty * entry_ref

                    export_rows.append({
                        "Ticker": r.input_ticker,
                        "Resolved": r.resolved_symbol,
                        "Company": r.company_name,
                        "Industry": r.industry,
                        "CMP": r.current_price,
                        "SGV Score": round(r.final_score, 1),
                        "Setup Label": _cand_setup_label(r),
                        "Extended": _cand_is_extended(r),
                        "Ext 21%": round(_cand_extension(r), 1),
                        "Base Shape": getattr(p_curr, "base_shape", "N/A") if p_curr else "N/A",
                        "Ready": getattr(p_curr, "is_ready_now", False) if p_curr else False,
                        "Ready Type": getattr(p_curr, "ready_setup_type", "N/A") if p_curr else "N/A",
                        "Pattern": getattr(p_curr, "pattern_type", "N/A") if p_curr else "N/A",
                        "Pivot 1": getattr(p_curr, "pivot_price", 0.0) if p_curr else 0.0,
                        "Pivot 2": getattr(p_curr, "pivot_2_price", 0.0) if p_curr else 0.0,
                        "Stop Loss": getattr(p_curr, "stop_loss", 0.0) if p_curr else 0.0,
                        "Target (3R)": getattr(p_curr, "target_3r", 0.0) if p_curr else 0.0,
                        "AVWAP": getattr(p_curr, "avwap_price", 0.0) if p_curr else 0.0,
                        "Above AVWAP": getattr(p_curr, "is_above_avwap", False) if p_curr else False,
                        "Suggested Qty": s_qty,
                        "Suggested Alloc": round(s_alloc, 0),
                        "Risk Amount": round(s_qty * ps_risk, 0),
                        "Tightness %": r.metrics.get("tightness", 0.0) if r.metrics else 0.0,
                        "Surfing": getattr(p_curr, "surfing_status", "N/A") if p_curr else "N/A",
                    })
                export_csv = pd.DataFrame(export_rows).to_csv(index=False)
                st.download_button(
                    "📊 Full CSV",
                    data=export_csv,
                    file_name="sovex_full_scored_analysis.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
        else:
            st.button("📋 Watchlist", disabled=True, use_container_width=True)

    st.markdown("---")

    with st.sidebar:
        st.subheader("📂 Stock Universe Input")
        source_mode = st.radio(
            "Scan Source",
            ["Upload Sheet", "Preset Basket", "Pasted Tickers"],
            index=0,
            horizontal=False,
        )
        input_tab1, input_tab2, input_tab3 = st.tabs(["📁 Upload Sheet", "⚡ Presets", "✏️ Paste"])

        stock_items_to_scan: List[Dict[str, str]] = []
        input_source = "no source selected"

        with input_tab1:
            uploaded_file = st.file_uploader("Upload CSV or Excel sheet", type=["csv", "xlsx", "xls"])
            if uploaded_file is not None:
                try:
                    records = se.parse_uploaded_sheet(uploaded_file, uploaded_file.name, market_mode=market_mode)
                    st.success(f"Loaded {len(records)} stocks from sheet!")
                    if source_mode == "Upload Sheet":
                        stock_items_to_scan = records
                        input_source = f"uploaded file: {uploaded_file.name}"
                    if records:
                        with st.expander("Preview first 5 rows", expanded=False):
                            preview_cols = [c for c in ["ticker", "company_name", "industry", "current_price", "volume"] if any(r.get(c) for r in records[:5])]
                            preview_df = pd.DataFrame(records[:5])[preview_cols] if preview_cols else pd.DataFrame(records[:5])
                            st.dataframe(preview_df, hide_index=True)
                except Exception as e:
                    st.error(f"Error reading file: {e}")

        with input_tab2:
            preset_choice = st.selectbox("Select Preset Basket", list(PRESETS.keys()))
            if source_mode == "Preset Basket":
                stock_items_to_scan = PRESETS[preset_choice]
                input_source = f"preset: {preset_choice}"
            st.caption(f"Contains {len(PRESETS[preset_choice])} curated momentum tickers.")

        with input_tab3:
            pasted_text = st.text_area("Paste tickers or company names (comma/newline separated)", value="MAZDOCK, TRENT, ZENTEC, TITAGARH, AMD, AAPL, NVDA")
            if pasted_text and source_mode == "Pasted Tickers":
                p_ticks = [t.strip() for t in pasted_text.replace("\n", ",").split(",") if t.strip()]
                stock_items_to_scan = [{"ticker": t, "raw_query": t} for t in p_ticks]
                input_source = "pasted ticker list"

        st.markdown("---")
        if stock_items_to_scan:
            st.caption(f"Ready to scan {len(stock_items_to_scan)} tickers from {input_source}.")

        if st.button("🚀 Run SGV Pre-Breakout Scan", type="primary", use_container_width=True):
            if not stock_items_to_scan:
                st.warning("No tickers found to scan.")
            else:
                prog_bar = st.progress(0.0)
                status_text = st.empty()

                def update_progress(done: int, total: int):
                    prog_bar.progress(done / total)
                    status_text.caption(f"Analyzing {done} of {total} stocks...")

                with st.spinner("Detecting impulse poles, base contractions and calculating SGVscores..."):
                    results = se.scan_stock_batch(
                        stock_items_to_scan,
                        market_mode=market_mode,
                        max_workers=8,
                        progress_callback=update_progress,
                    )
                    st.session_state["scan_results"] = results
                    if results:
                        st.session_state["selected_ticker"] = results[0].input_ticker

                    # Record into scan history (maintain last 2 sheets)
                    history_entry = create_history_record(input_source, results)
                    if "scan_history" not in st.session_state:
                        st.session_state["scan_history"] = []
                    st.session_state["scan_history"].append(history_entry)
                    if len(st.session_state["scan_history"]) > 2:
                        st.session_state["scan_history"] = st.session_state["scan_history"][-2:]
                    save_scan_history_to_disk(st.session_state["scan_history"])
                prog_bar.empty()
                status_text.empty()
                st.rerun()

        # Quick Recent Scans preview in Sidebar
        cur_history = st.session_state.get("scan_history", [])
        if cur_history:
            st.markdown("---")
            with st.expander(f"🕒 Recent Scans ({len(cur_history)}/2)", expanded=False):
                for i, h in enumerate(reversed(cur_history), 1):
                    sheet_label = "Latest" if i == 1 else "Previous"
                    st.markdown(f"**Sheet {sheet_label}:** {h.get('source_name', 'Scan')[:20]}")
                    st.caption(f"📅 {h.get('timestamp', '')} • {h.get('total_scanned', 0)} stocks • Top: {h.get('top_stock', '')} ({h.get('top_score', 0):.1f})")
                if st.button("Open Scan History Center", key="sidebar_open_hist_btn", use_container_width=True):
                    st.session_state["show_history_view"] = True
                    st.rerun()

        st.markdown("---")
        st.subheader("🛡️ Trade & Risk Status")
        cur_cap = float(st.session_state.get("default_capital", 140000.0))
        cur_risk_p = float(st.session_state.get("default_risk_pct", 1.0))
        cur_alloc = float(st.session_state.get("max_alloc_per_stock", 40000.0))
        cur_risk_amt = cur_cap * (cur_risk_p / 100.0)
        cur_avwap = bool(st.session_state.get("show_avwap", True))

        st.markdown(
            clean_html(f"""
            <div style="background: rgba(249, 115, 22, 0.08); border: 1.2px solid rgba(249, 115, 22, 0.35); border-radius: 8px; padding: 10px 12px; font-size: 12px; line-height: 1.6;">
                <div>💼 <b>Trading Capital:</b> ₹{cur_cap:,.0f}</div>
                <div>🛡️ <b>Max Risk:</b> ₹{cur_risk_amt:,.0f} ({cur_risk_p:.2f}%)</div>
                <div>📦 <b>Max Alloc/Stock:</b> ₹{cur_alloc:,.0f}</div>
                <div>⚓ <b>Anchored VWAP:</b> {'🟡 Active' if cur_avwap else '⚪ Off'}</div>
                <div style="margin-top: 6px; font-size: 10.5px; opacity: 0.75;">⚙️ <i>Configure in the orange assistant bar on the main panel</i></div>
            </div>
            """),
            unsafe_allow_html=True,
        )

    # Render Scan History Center if toggled
    if st.session_state.get("show_history_view", False):
        render_history_center()
        st.markdown("---")

    results = st.session_state.get("scan_results", [])
    if not results:
        st.info("👋 Welcome to **Sovex Pro**. Select a preset or upload your 100+ stock CSV sheet on the left sidebar and click **Run SGV Pre-Breakout Scan**.")
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("#### 1. Vertical Move (The Pole)\nDetects strong buying force (+20% to +80%+) with High Volume Episodes (HVQ).")
        with c2:
            st.markdown("#### 2. Shallow Contraction Base\nVerifies controlled pullback surfing the **10 EMA & 21 EMA** with drying volume.")
        with c3:
            st.markdown("#### 3. Pre-Breakout Tightness\nFinds multi-bar narrow range coiling right near the upper breakout pivot.")
        return

    failed_results = [r for r in results if r.errors]
    if failed_results:
        failed_names = ", ".join(r.input_ticker for r in failed_results[:12])
        more_count = len(failed_results) - 12
        suffix = f" and {more_count} more" if more_count > 0 else ""
        with st.expander(f"⚠️ {len(failed_results)} ticker(s) had data or scan issues", expanded=False):
            st.warning(f"Could not fully analyze: {failed_names}{suffix}")
            error_rows = []
            for result in failed_results:
                error_rows.append({
                    "Ticker": result.input_ticker,
                    "Resolved": result.resolved_symbol or "N/A",
                    "Issue": " | ".join(result.errors),
                })
            st.dataframe(pd.DataFrame(error_rows), hide_index=True, use_container_width=True)

    focus_set = st.session_state.setdefault("focus_list", set())
    f1, f2 = st.columns([6, 4])
    with f1:
        st.markdown('<div id="quality-filter-anchor"></div>', unsafe_allow_html=True)
        score_filter = st.radio(
            "Setup Quality Filter",
            ["All Candidates", "⭐ Prime Only (≥80)", "📈 Developing (≥65)", "🎯 Actionable Pivot (Ready)"],
            horizontal=True,
        )
    with f2:
        search_query = st.text_input("🔍 Filter by Ticker / Company / Industry", value="").strip().lower()
        sub_c1, sub_c2 = st.columns(2)
        with sub_c1:
            only_focus = st.checkbox(f"⭐ Focus List Only ({len(focus_set)})", value=False, key="focus_only_cb")
        with sub_c2:
            hide_extended = st.checkbox("🚫 Hide Overextended (>8%)", value=False, key="hide_extended_cb")

    # Quick Risk Parameters & AVWAP Assistant Bar
    cur_sym = "₹" if results and results[0].exchange in ["NSE", "BSE"] else "$"

    def _sync_risk_capital():
        if "ra_capital" in st.session_state:
            st.session_state["default_capital"] = float(st.session_state["ra_capital"])

    def _sync_risk_pct():
        if "ra_risk_pct" in st.session_state:
            st.session_state["default_risk_pct"] = float(st.session_state["ra_risk_pct"])

    def _sync_alloc_cap():
        if "ra_alloc_cap" in st.session_state:
            st.session_state["max_alloc_per_stock"] = float(st.session_state["ra_alloc_cap"])

    def _sync_avwap_toggle():
        if "ra_avwap" in st.session_state:
            st.session_state["show_avwap"] = bool(st.session_state["ra_avwap"])

    cap_val = float(st.session_state.get("default_capital", 140000.0))
    risk_val = float(st.session_state.get("default_risk_pct", 1.0))
    alloc_val = float(st.session_state.get("max_alloc_per_stock", 40000.0))
    risk_cash = cap_val * (risk_val / 100.0)
    avwap_active = bool(st.session_state.get("show_avwap", True))
    avwap_str = "🟡 Active" if avwap_active else "⚪ Off"

    exp_title = (
        f"🛡️ Risk & Execution Assistant: Capital {cur_sym}{cap_val:,.0f} · "
        f"Risk {risk_val:.2f}% ({cur_sym}{risk_cash:,.0f}/trade) · "
        f"Max Alloc: {cur_sym}{alloc_val:,.0f} · AVWAP: {avwap_str}"
    )

    with st.expander(exp_title, expanded=False):
        q_c1, q_c2, q_c3, q_c4 = st.columns(4)
        with q_c1:
            st.number_input(
                "Total Trading Capital",
                min_value=1000.0,
                value=cap_val,
                step=5000.0,
                format="%.0f",
                key="ra_capital",
                on_change=_sync_risk_capital,
                help="Total portfolio capital used to compute per-trade position size and risk allocation across all tiles.",
            )
        with q_c2:
            st.slider(
                "Max Risk Per Trade (%)",
                min_value=0.25,
                max_value=5.0,
                value=risk_val,
                step=0.25,
                format="%.2f%%",
                key="ra_risk_pct",
                on_change=_sync_risk_pct,
                help=f"Percentage of total capital risked on each setup. Current cash risk: {cur_sym}{risk_cash:,.0f}.",
            )
        with q_c3:
            st.number_input(
                "Max Allocation Per Stock",
                min_value=1000.0,
                value=alloc_val,
                step=5000.0,
                format="%.0f",
                key="ra_alloc_cap",
                on_change=_sync_alloc_cap,
                help="Strict ceiling on capital deployed into any single stock (e.g. ₹40,000).",
            )
        with q_c4:
            st.toggle(
                "Show Anchored VWAP (Pole High)",
                value=avwap_active,
                key="ra_avwap",
                on_change=_sync_avwap_toggle,
                help="Plot Anchored VWAP starting from impulse pole swing high to verify institutional absorption.",
            )

    # Sector / Industry Rollup View
    if results:
        st.markdown('<div id="sector-rollup-anchor"></div>', unsafe_allow_html=True)
        with st.expander("🏭 Sector & Industry Rotation Rollup", expanded=False):
            ind_map: Dict[str, List[float]] = {}
            for r in results:
                ind = r.industry.strip() if r.industry else "Unclassified"
                ind_map.setdefault(ind, []).append(r.final_score)
            
            rollup_rows = []
            for ind, sc_list in ind_map.items():
                rollup_rows.append({
                    "Industry / Sector": ind,
                    "Count": len(sc_list),
                    "Avg SGV Score": round(float(np.mean(sc_list)), 1),
                    "Max Score": round(float(np.max(sc_list)), 1),
                    "Prime (≥80)": sum(1 for s in sc_list if s >= 80),
                    "Developing (≥65)": sum(1 for s in sc_list if s >= 65),
                })
            rollup_df = pd.DataFrame(rollup_rows).sort_values("Avg SGV Score", ascending=False)
            st.dataframe(rollup_df, hide_index=True, use_container_width=True)

    filtered_results = []
    for r in results:
        if r.df.empty:
            continue
        p = r.pattern
        if only_focus and r.input_ticker not in focus_set:
            continue
        if hide_extended and _cand_is_extended(r):
            continue
        if score_filter == "⭐ Prime Only (≥80)" and r.final_score < 80:
            continue
        if score_filter == "📈 Developing (≥65)" and r.final_score < 65:
            continue
        if score_filter == "🎯 Actionable Pivot (Ready)" and (not p or not getattr(p, "is_ready_now", False)):
            continue
        if search_query:
            match_txt = f"{r.input_ticker} {r.company_name} {r.industry}".lower()
            if search_query not in match_txt:
                continue
        filtered_results.append(r)

    if "view_mode" not in st.session_state:
        st.session_state["view_mode"] = "grid"

    filter_signature = f"{score_filter}|{search_query}|{only_focus}|{hide_extended}|{len(focus_set)}"
    if st.session_state.get("grid_filter_signature") != filter_signature:
        st.session_state["grid_filter_signature"] = filter_signature
        st.session_state["grid_visible_count"] = 12

    vm1, vm2 = st.columns([6, 4])
    with vm1:
        current_vm_idx = 0 if st.session_state["view_mode"] == "grid" else 1
        view_choice = st.radio(
            "View Mode",
            ["🧩 Grid (scroll all)", "🔍 Single stock"],
            index=current_vm_idx,
            horizontal=True,
            label_visibility="collapsed",
        )
        mode_val = "grid" if "Grid" in view_choice else "single"
        if mode_val != st.session_state["view_mode"]:
            st.session_state["view_mode"] = mode_val
            st.rerun()
    with vm2:
        grid_weekly = st.checkbox("Weekly Timeframe (All)", value=False, key="grid_weekly_toggle")

    if st.session_state["view_mode"] == "grid":
        render_grid_view(filtered_results, st.session_state["theme"], is_weekly=grid_weekly)
        return

    if st.button("⬅ Back to Multi-Chart Grid View", key="back_to_grid_btn"):
        st.session_state["view_mode"] = "grid"
        st.rerun()

    col_left, col_right = st.columns([5, 7])

    with col_left:
        st.markdown(f"##### 📋 Candidates ({len(filtered_results)} of {len(results)}) — *Click any row to view chart*")

        ticker_options = [r.input_ticker for r in filtered_results]
        if not ticker_options:
            st.warning("No candidates match current filter.")
            return

        if st.session_state["selected_ticker"] not in ticker_options:
            st.session_state["selected_ticker"] = ticker_options[0]

        default_idx = 0
        try:
            default_idx = ticker_options.index(st.session_state["selected_ticker"])
        except ValueError:
            default_idx = 0

        rows = []
        for cand in filtered_results:
            p = cand.pattern
            status = "⭐ PRIME SETUP" if cand.final_score >= 80 else ("📈 DEVELOPING" if cand.final_score >= 65 else "WAIT")
            rows.append({
                "Name": cand.input_ticker,
                "Pattern": p.pattern_type if p else "Consolidation",
                "SGV Score": round(cand.final_score, 1),
                "Status": status,
                "Pivot 1": round(p.pivot_price, 2) if p else 0.0,
                "Pivot 2": round(p.pivot_2_price, 2) if p else 0.0,
            })
        candidates_df = pd.DataFrame(rows)

        def style_candidates_table(df: pd.DataFrame):
            s = df.style
            s = s.set_properties(**{
                'background-color': '#0b0e14',
                'color': '#f97316',
                'font-weight': '700',
            })
            s = s.set_properties(
                subset=['Name', 'Pattern', 'SGV Score', 'Pivot 1', 'Pivot 2'],
                **{
                    'color': '#f97316',
                    'font-weight': '800',
                }
            )
            s = s.map(
                lambda v: 'color: #4ade80; font-weight: 800;' if 'PRIME' in str(v) else ('color: #60a5fa; font-weight: 800;' if 'DEV' in str(v) else 'color: #94a3b8;'),
                subset=['Status']
            )
            s = s.set_table_styles([
                {'selector': 'th', 'props': [
                    ('background-color', '#131722'),
                    ('color', '#fb923c'),
                    ('font-weight', '800'),
                    ('border-top', '2.5px solid #f97316'),
                    ('border-bottom', '2px solid #f97316'),
                ]},
            ])
            return s

        styled_candidates = style_candidates_table(candidates_df)

        currency_pfx = "₹" if (filtered_results and filtered_results[0].exchange in ["NSE", "BSE"]) else "$"

        st.markdown('<div class="candidates-table-container">', unsafe_allow_html=True)
        selection_event = st.dataframe(
            styled_candidates,
            key="candidate_selector_table",
            on_select="rerun",
            selection_mode="single-row-required",
            selection_default={"selection": {"rows": [default_idx], "columns": [], "cells": []}},
            hide_index=True,
            width="stretch",
            column_config={
                "Name": st.column_config.TextColumn("Name", width="small"),
                "Pattern": st.column_config.TextColumn("Pattern", width="medium"),
                "SGV Score": st.column_config.NumberColumn("SGV Score", format="%.1f", width="small"),
                "Status": st.column_config.TextColumn("Status", width="medium"),
                "Pivot 1": st.column_config.NumberColumn("Pivot 1", format=f"{currency_pfx}%.2f", width="small"),
                "Pivot 2": st.column_config.NumberColumn("Pivot 2", format=f"{currency_pfx}%.2f", width="small"),
            }
        )
        st.markdown('</div>', unsafe_allow_html=True)

        if selection_event and hasattr(selection_event, "selection") and selection_event.selection:
            sel = selection_event.selection
            selected_rows = sel.get("rows", []) if isinstance(sel, dict) else getattr(sel, "rows", [])
            if selected_rows and len(selected_rows) > 0:
                clicked_idx = selected_rows[0]
                if 0 <= clicked_idx < len(filtered_results):
                    new_ticker = filtered_results[clicked_idx].input_ticker
                    if new_ticker != st.session_state["selected_ticker"]:
                        st.session_state["selected_ticker"] = new_ticker
                        st.rerun()

    with col_right:
        active_candidate = next((x for x in results if x.input_ticker == st.session_state["selected_ticker"]), None)
        if not active_candidate or active_candidate.df.empty:
            st.error("Selected stock has no chart data.")
            return

        p = active_candidate.pattern
        m = active_candidate.metrics

        header_c1, header_c2 = st.columns([7, 3])
        with header_c1:
            st.markdown(f"### {active_candidate.company_name or active_candidate.input_ticker} `{active_candidate.resolved_symbol}`")
            pattern_txt = f"Pattern: **{p.pattern_type}**" if p else ""
            contractions_txt = f" ({p.contractions_info})" if p and p.contractions_info else ""
            st.caption(
                f"Exchange: **{active_candidate.exchange}** | "
                f"Industry: **{active_candidate.industry or 'N/A'}** | "
                f"{pattern_txt}{contractions_txt} | "
                f"Surfing: **{p.surfing_status if p else 'N/A'}**"
            )
        with header_c2:
            currency_symbol = "₹" if active_candidate.exchange in ["NSE", "BSE"] else "$"
            kpi1, kpi2 = st.columns(2)
            with kpi1:
                chg_color = "#22c55e" if active_candidate.change_pct >= 0 else "#ef4444"
                st.markdown(
                    clean_html(f"""
                    <div class="kpi-tile">
                        <div class="kpi-label">Current Price</div>
                        <div class="kpi-value">{currency_symbol}{active_candidate.current_price:,.2f}</div>
                        <div style="font-size: 11px; font-weight: 800; color: #000000; font-variant-numeric: tabular-nums;">
                            {active_candidate.change_pct:+.2f}%
                        </div>
                    </div>
                    """),
                    unsafe_allow_html=True,
                )
            with kpi2:
                badge_class = "prime-badge" if active_candidate.final_score >= 80 else ("dev-badge" if active_candidate.final_score >= 65 else "avoid-badge")
                st.markdown(
                    clean_html(f"""
                    <div class="kpi-tile">
                        <div class="kpi-label">SGVscore</div>
                        <div class="kpi-value">{active_candidate.final_score:.1f}</div>
                        <div><span class="{badge_class}">{_cand_setup_label(active_candidate)}</span></div>
                    </div>
                    """),
                    unsafe_allow_html=True,
                )

        t_col1, t_col2 = st.columns([3, 7])
        with t_col1:
            is_weekly = st.checkbox("Weekly Timeframe", value=False, key=f"weekly_{active_candidate.input_ticker}")
        with t_col2:
            st.caption("Legend: 🔵 10 EMA | 🟣 21 EMA | 🟠 50 SMA | 🟡 AVWAP (Pole High) | 🟢 P1 Breakout | 🔷 P2 Anticipation (5D Avg)")

        chart_fig = create_candlestick_chart(active_candidate, is_weekly, st.session_state["theme"])
        st.plotly_chart(chart_fig, use_container_width=True)

        st.markdown("##### 🎯 Trade Blueprint and Pattern Facts")
        card_c1, card_c2, card_c3, card_c4, card_c5 = st.columns(5)
        if p:
            card_c1.metric("Pivot 1 (Breakout)", f"{p.pivot_price:,.2f}", f"{p.distance_to_pivot_pct:+.1f}% from CMP")
            card_c2.metric("Pivot 2 (5D Avg Close)", f"{p.pivot_2_price:,.2f}", f"{p.distance_to_pivot_2_pct:+.1f}% from CMP")
            card_c3.metric("Suggested Stop Loss", f"{p.stop_loss:,.2f}", f"-{p.risk_pct:.1f}% risk")
            card_c4.metric("Target 1 (3R)", f"{p.target_3r:,.2f}", f"+{p.reward_pct:.1f}% reward")
            card_c5.metric("Risk / Reward", f"1 : {p.risk_reward_ratio:.1f}", "3R Setup")

        card_c6, card_c7, card_c8, card_c9, card_c10 = st.columns(5)
        if p:
            card_c6.metric("Pattern Detected", p.pattern_type, p.contractions_info or "Standard")
            card_c7.metric("Impulse Pole Move", f"+{p.pole_gain_pct:.1f}%", f"{p.pole_bars} bars")
            card_c8.metric("Base Duration & Depth", f"{p.base_bars} bars", f"-{p.base_depth_pct:.1f}% depth")
            card_c9.metric("Volume Dry-Up", f"{p.volume_dryup_pct:.1f}%", "vs impulse pole")
            card_c10.metric("Range Tightness", f"{m.get('tightness', 0):.1f}%", "coiling")

        st.markdown("##### 📊 SGVscore Breakdown (Parts A - E)")
        sec_cols = st.columns(5)
        for i, sec in enumerate(active_candidate.sections):
            with sec_cols[i]:
                pct_val = (sec.raw / sec.max_points * 100.0) if sec.max_points > 0 else 0
                st.markdown(f"**{sec.name[:6]}**")
                st.caption(f"{sec.raw:.1f} / {sec.max_points:.0f} pts ({sec.weight * 100:.0f}% wt)")
                st.progress(min(1.0, max(0.0, pct_val / 100.0)))
                st.markdown(f"**{sec.weighted:.1f}** net pts")

        # Position Sizing & P&L Calculator
        if active_candidate.current_price > 0:
            with st.expander("🧮 Position Sizing & Risk Calculator", expanded=False):
                p2_single = getattr(p, "pivot_2_price", 0.0) if p else 0.0
                default_entry = p2_single if p2_single > 0 else float(active_candidate.current_price)
                entry_label = "Pivot 2 (5D Avg)" if p2_single > 0 else "CMP"
                default_sl = round(default_entry * 0.96, 2)

                ps_c1, ps_c2, ps_c3, ps_c4 = st.columns(4)
                with ps_c1:
                    account_val = st.number_input(
                        "Account Capital",
                        min_value=1000.0,
                        value=float(st.session_state.get("default_capital", 140000.0)),
                        step=5000.0,
                        format="%.0f",
                        key=f"acct_{active_candidate.input_ticker}",
                    )
                with ps_c2:
                    risk_pct_val = st.number_input(
                        "Max Risk Per Trade (%)",
                        min_value=0.25,
                        max_value=10.0,
                        value=float(st.session_state.get("default_risk_pct", 1.0)),
                        step=0.25,
                        key=f"risk_{active_candidate.input_ticker}",
                    )
                with ps_c3:
                    custom_sl = st.number_input(
                        "Stop Loss Price (-4.0% default)",
                        min_value=0.01,
                        max_value=float(default_entry * 0.999),
                        value=float(default_sl),
                        step=0.5,
                        format="%.2f",
                        key=f"sl_input_{active_candidate.input_ticker}",
                    )
                with ps_c4:
                    entry_price = default_entry
                    per_share_risk = max(0.01, entry_price - custom_sl)
                    total_risk_cash = account_val * (risk_pct_val / 100.0)
                    max_alloc_cap = float(st.session_state.get("max_alloc_per_stock", 40000.0))
                    qty_by_risk = int(total_risk_cash / per_share_risk) if per_share_risk > 0 else 0
                    qty_by_cap = int(max_alloc_cap / entry_price) if entry_price > 0 else 0
                    suggested_shares = max(1, min(qty_by_risk, qty_by_cap))
                    position_cost = suggested_shares * entry_price
                    actual_risk = suggested_shares * per_share_risk
                    st.metric(
                        "Max Position Shares",
                        f"{suggested_shares:,} shares",
                        f"{currency_symbol}{position_cost:,.0f} (Cap: ₹{max_alloc_cap:,.0f})",
                    )
                target_3r_calc = entry_price + (per_share_risk * 3.0)
                st.caption(
                    f"Entry: **{currency_symbol}{entry_price:,.2f}** ({entry_label}) | "
                    f"Risking **{currency_symbol}{actual_risk:,.0f}** (max {currency_symbol}{total_risk_cash:,.0f} / {risk_pct_val:.1f}%) with a {currency_symbol}{per_share_risk:,.2f}/share stop loss. "
                    f"Target 3R (+12%): **{currency_symbol}{target_3r_calc:,.2f}** (+{currency_symbol}{(suggested_shares * (target_3r_calc - entry_price)):,.0f} profit)."
                )

        st.markdown("##### 🧠 Analyst Review")
        review_key = manual_review_key(active_candidate)
        overrides_by_ticker = st.session_state.setdefault("manual_overrides", {})
        current_overrides = overrides_by_ticker.setdefault(review_key, {})

        # Streamlined 3 columns: D3 Shakeout, D4 Gap, and unified Section E Fundamental
        review_cols = st.columns([1, 1, 1])
        updated_overrides: Dict[str, str] = {}
        for idx, code in enumerate(["d3", "d4", "e"]):
            options = MANUAL_REVIEW_OPTIONS[code]
            current_value = current_overrides.get(code, options[0])
            if current_value not in options:
                current_value = options[0]
            widget_key = f"review_{review_key}_{code}"
            if widget_key not in st.session_state:
                st.session_state[widget_key] = current_value
            with review_cols[idx]:
                updated_overrides[code] = st.selectbox(
                    MANUAL_REVIEW_LABELS[code],
                    options,
                    index=options.index(current_value),
                    key=widget_key,
                    on_change=sync_manual_override,
                    args=(review_key, code, widget_key),
                )

        if updated_overrides != current_overrides:
            overrides_by_ticker[review_key] = updated_overrides
            active_candidate.sections, active_candidate.metrics = se.calculate_sgv_sections(
                active_candidate.df,
                active_candidate.pattern,
                active_candidate.benchmark_df,
                updated_overrides,
            )
            m = active_candidate.metrics

        with st.expander("🔍 View Full Scoring Detail Table", expanded=False):
            detail_rows = []
            for sec in active_candidate.sections:
                for line in sec.lines:
                    detail_rows.append({
                        "Section": sec.name[:6],
                        "Code": line.code,
                        "Condition": line.condition,
                        "Value": line.value,
                        "Points": f"{line.points:g} / {line.max_points:g}",
                        "Guide": line.guide,
                        "Source": line.source,
                    })
            st.dataframe(pd.DataFrame(detail_rows), hide_index=True, use_container_width=True)


if __name__ == "__main__":
    main()
