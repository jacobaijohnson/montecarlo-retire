"""
Chart loading utilities with spinners for better UX.

Provides wrapper functions that show loading indicators while
charts are being generated and rendered.
"""

from typing import Any, Callable, Optional
import streamlit as st
import plotly.graph_objects as go


def render_chart_with_spinner(
    chart_func: Callable[..., go.Figure],
    chart_args: dict[str, Any],
    spinner_text: str = "Loading chart...",
    width: str = "stretch",
    height: Optional[int] = None,
    key: Optional[str] = None,
) -> None:
    """
    Render a Plotly chart with a loading spinner.

    Args:
        chart_func: Function that returns a Plotly Figure
        chart_args: Arguments to pass to the chart function
        spinner_text: Text to show in the spinner
        width: Chart width mode ("stretch" for full container, "content" for auto)
        height: Optional fixed height for the chart
        key: Optional key for the Streamlit chart element
    """
    with st.spinner(spinner_text):
        fig = chart_func(**chart_args)
        if height:
            fig.update_layout(height=height)
        st.plotly_chart(
            fig,
            width=width,
            key=key,
        )


def render_cached_chart(
    cache_key: str,
    chart_func: Callable[..., go.Figure],
    chart_args: dict[str, Any],
    spinner_text: str = "Loading chart...",
    width: str = "stretch",
    height: Optional[int] = None,
) -> None:
    """
    Render a chart with session state caching and spinner.

    If the chart figure is already cached, renders immediately.
    Otherwise, shows spinner while generating.

    Args:
        cache_key: Unique key for caching the figure in session state
        chart_func: Function that returns a Plotly Figure
        chart_args: Arguments to pass to the chart function
        spinner_text: Text to show in the spinner
        width: Chart width mode ("stretch" for full container, "content" for auto)
        height: Optional fixed height for the chart
    """
    if cache_key not in st.session_state:
        with st.spinner(spinner_text):
            fig = chart_func(**chart_args)
            if height:
                fig.update_layout(height=height)
            st.session_state[cache_key] = fig

    st.plotly_chart(
        st.session_state[cache_key],
        width=width,
    )


def show_chart_placeholder(
    text: str = "Chart loading...",
    icon: str = "📊",
    height: int = 200,
) -> None:
    """
    Show a placeholder while chart data is being calculated.

    Use this for cases where the chart data itself takes time to compute.

    Args:
        text: Placeholder message
        icon: Icon to display
        height: Height of placeholder in pixels
    """
    st.markdown(
        f"""
        <div style="
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            height: {height}px;
            background: linear-gradient(135deg, #f5f7fa 0%, #e4e8eb 100%);
            border-radius: 8px;
            color: #6b7280;
        ">
            <div style="font-size: 48px; margin-bottom: 8px;">{icon}</div>
            <div style="font-size: 14px;">{text}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def invalidate_chart_cache(prefix: str) -> None:
    """
    Invalidate all cached charts with the given prefix.

    Call this when underlying data changes and charts need to be regenerated.

    Args:
        prefix: Key prefix to match (e.g., "projection_chart_")
    """
    keys_to_remove = [
        key for key in st.session_state.keys()
        if isinstance(key, str) and key.startswith(prefix)
    ]
    for key in keys_to_remove:
        del st.session_state[key]
