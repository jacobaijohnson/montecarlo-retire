"""Mobile-responsive CSS injection for Streamlit.

Injects custom CSS to improve the layout on mobile devices
and tablets. Call inject_mobile_css() once at app startup.
"""

from __future__ import annotations

import streamlit as st

_MOBILE_CSS = """
<style>
/* ── Scrollable tab bar (ALL screen sizes) ── */

/* Force single-row horizontal scroll instead of wrapping */
.stTabs [data-baseweb="tab-list"] {
    overflow-x: auto;
    overflow-y: hidden;
    -webkit-overflow-scrolling: touch;
    flex-wrap: nowrap !important;
    gap: 0;
    scrollbar-width: thin;
    scrollbar-color: rgba(100,100,100,0.3) transparent;
    position: relative;
    padding-bottom: 2px;
}

/* Subtle scrollbar styling for webkit (Chrome/Safari) */
.stTabs [data-baseweb="tab-list"]::-webkit-scrollbar {
    height: 4px;
}
.stTabs [data-baseweb="tab-list"]::-webkit-scrollbar-track {
    background: transparent;
}
.stTabs [data-baseweb="tab-list"]::-webkit-scrollbar-thumb {
    background: rgba(100,100,100,0.3);
    border-radius: 4px;
}
.stTabs [data-baseweb="tab-list"]::-webkit-scrollbar-thumb:hover {
    background: rgba(100,100,100,0.5);
}

/* Keep tabs compact and non-wrapping */
.stTabs [data-baseweb="tab"] {
    flex-shrink: 0;
    white-space: nowrap;
    font-size: 0.88rem;
    padding: 0.5rem 0.9rem;
}

/* ── Mobile overrides ── */
@media (max-width: 768px) {
    .stApp > header { display: none; }

    .block-container {
        padding-top: 1rem !important;
        padding-left: 0.5rem !important;
        padding-right: 0.5rem !important;
    }

    /* Stack columns vertically on mobile */
    [data-testid="column"] {
        width: 100% !important;
        flex: 100% !important;
        min-width: 100% !important;
    }

    /* Tighter tabs on mobile */
    .stTabs [data-baseweb="tab"] {
        font-size: 0.8rem;
        padding: 0.4rem 0.6rem;
    }

    /* Larger touch targets */
    .stButton > button {
        min-height: 44px;
        font-size: 1rem;
    }
    .stSelectbox, .stMultiSelect, .stNumberInput {
        min-height: 44px;
    }

    /* Sidebar collapses by default on mobile */
    [data-testid="stSidebar"] {
        min-width: 0 !important;
        max-width: 100vw !important;
    }
    [data-testid="stSidebar"][aria-expanded="true"] {
        width: 85vw !important;
    }

    /* Metric cards: reduce font sizes */
    [data-testid="stMetricValue"] {
        font-size: 1.4rem !important;
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.75rem !important;
    }

    /* Tables: allow horizontal scroll */
    .stDataFrame {
        overflow-x: auto !important;
    }

    /* Expander content: less padding */
    .streamlit-expanderContent {
        padding-left: 0.5rem !important;
        padding-right: 0.5rem !important;
    }
}

/* ── Tablet tweaks ── */
@media (min-width: 769px) and (max-width: 1024px) {
    .block-container {
        padding-left: 1rem !important;
        padding-right: 1rem !important;
    }

    .stTabs [data-baseweb="tab"] {
        font-size: 0.85rem;
        padding: 0.5rem 0.8rem;
    }
}

/* ── General UX polish (all sizes) ── */

/* Smooth transitions on sidebar */
[data-testid="stSidebar"] {
    transition: width 0.2s ease-in-out;
}

/* Better focus indicators for keyboard/accessibility */
.stButton > button:focus-visible,
input:focus-visible,
select:focus-visible,
textarea:focus-visible {
    outline: 2px solid #4F8BF9 !important;
    outline-offset: 2px;
}

/* Scrollable chart containers */
.stPlotlyChart {
    overflow-x: auto;
}
</style>
"""


def inject_mobile_css() -> None:
    """Inject mobile-responsive CSS into the Streamlit app.

    Call once from the main entry point (e.g., in main_modular()).
    Streamlit deduplicates identical st.markdown calls, so calling
    this multiple times is safe.
    """
    st.markdown(_MOBILE_CSS, unsafe_allow_html=True)
