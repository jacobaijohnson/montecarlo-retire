"""
Reusable UI utility components for the Monte Carlo Retire.

This module provides helper functions for common UI patterns:
- Metrics grids
- Info/warning boxes
- Formatted number displays
"""

import streamlit as st
from typing import Callable, Optional, Union
from dataclasses import dataclass


__all__ = [
    # Data classes
    "MetricItem",
    # Metrics rendering
    "render_metrics_row",
    "render_metrics_grid",
    "render_simple_metrics",
    # Formatting helpers
    "format_currency",
    "format_percent",
    # Specialized renderers
    "render_income_summary",
    "render_projection_summary",
    "render_age_milestones",
    "render_warning_box",
    "render_comparison_metrics",
]


@dataclass
class MetricItem:
    """A single metric to display."""

    label: str
    value: str
    delta: Optional[str] = None
    delta_color: str = "normal"  # "normal", "inverse", "off"
    help: Optional[str] = None


def render_metrics_row(
    metrics: list[MetricItem],
    num_columns: Optional[int] = None,
) -> None:
    """Render a row of metrics in columns.

    Args:
        metrics: List of MetricItem objects to display
        num_columns: Number of columns (defaults to len(metrics))

    Example:
        render_metrics_row([
            MetricItem("Total Balance", "$500,000", delta="+5%"),
            MetricItem("Success Rate", "87%"),
            MetricItem("Years to Retire", "15"),
        ])
    """
    if not metrics:
        return

    cols = num_columns or len(metrics)
    columns = st.columns(cols)

    for i, metric in enumerate(metrics):
        if i < len(columns):
            columns[i].metric(
                label=metric.label,
                value=metric.value,
                delta=metric.delta,
                delta_color=metric.delta_color,
                help=metric.help,
            )


def render_metrics_grid(
    rows: list[list[MetricItem]],
    num_columns: Optional[int] = None,
) -> None:
    """Render multiple rows of metrics.

    Args:
        rows: List of lists of MetricItem objects
        num_columns: Number of columns per row (defaults to max row length)

    Example:
        render_metrics_grid([
            [MetricItem("Balance", "$500K"), MetricItem("Rate", "4%")],
            [MetricItem("Years", "15"), MetricItem("Success", "87%")],
        ])
    """
    for row in rows:
        render_metrics_row(row, num_columns)


def render_simple_metrics(
    metrics: dict[str, str],
    num_columns: int = 3,
    help_text: Optional[dict[str, str]] = None,
) -> None:
    """Render metrics from a simple dictionary.

    Args:
        metrics: Dictionary of label -> value
        num_columns: Number of columns
        help_text: Optional dictionary of label -> help text

    Example:
        render_simple_metrics({
            "Balance": "$500,000",
            "Rate": "4%",
            "Years": "15",
        })
    """
    help_text = help_text or {}
    items = [
        MetricItem(
            label=label,
            value=value,
            help=help_text.get(label),
        )
        for label, value in metrics.items()
    ]

    # Split into rows
    for i in range(0, len(items), num_columns):
        row = items[i:i + num_columns]
        render_metrics_row(row, num_columns)


def format_currency(value: Union[float, int], decimals: int = 0) -> str:
    """Format a number as currency.

    Args:
        value: The number to format
        decimals: Number of decimal places

    Returns:
        Formatted string like "$1,234,567"
    """
    if decimals == 0:
        return f"${value:,.0f}"
    else:
        return f"${value:,.{decimals}f}"


def format_percent(value: float, decimals: int = 1) -> str:
    """Format a decimal as percentage.

    Args:
        value: The decimal value (e.g., 0.05 for 5%)
        decimals: Number of decimal places

    Returns:
        Formatted string like "5.0%"
    """
    return f"{value * 100:.{decimals}f}%"


def render_income_summary(
    total_income: float,
    expenses: float,
    show_details: bool = True,
) -> None:
    """Render income vs expenses summary with visual indicator.

    Args:
        total_income: Total annual income
        expenses: Total annual expenses
        show_details: Whether to show detailed breakdown
    """
    gap = total_income - expenses
    coverage = (total_income / expenses * 100) if expenses > 0 else 100

    c1, c2 = st.columns(2)
    c1.metric("Total Income", format_currency(total_income) + "/yr")
    c2.metric("Annual Expenses", format_currency(expenses) + "/yr")

    if show_details:
        if gap >= 0:
            st.success(f"✅ +{format_currency(gap)}/yr surplus ({coverage:.0f}% covered)")
        else:
            st.error(f"❌ -{format_currency(abs(gap))}/yr shortfall ({coverage:.0f}% covered)")


def render_projection_summary(
    current_value: float,
    projected_value: float,
    years: int,
    show_real: bool = False,
    inflation_rate: float = 0.03,
) -> None:
    """Render a projection summary with current and future values.

    Args:
        current_value: Current portfolio value
        projected_value: Projected future value
        years: Number of years
        show_real: Whether to show inflation-adjusted values
        inflation_rate: Annual inflation rate
    """
    if show_real:
        deflator = (1 + inflation_rate) ** -years
        projected_display = projected_value * deflator
        label_suffix = "(today's $)"
    else:
        projected_display = projected_value
        label_suffix = "(future $)"

    if current_value > 0:
        growth = ((projected_value / current_value) - 1) * 100
    else:
        growth = 0.0

    render_metrics_row([
        MetricItem("Current Value", format_currency(current_value)),
        MetricItem(f"Projected {label_suffix}", format_currency(projected_display)),
        MetricItem("Years", str(years)),
        MetricItem("Total Growth", f"{growth:.1f}%"),
    ])


def render_age_milestones(
    current_age: int,
    retirement_age: int,
    ss_age: int = 67,
    medicare_age: int = 65,
    rmd_age: int = 73,
) -> None:
    """Render age milestone metrics.

    Args:
        current_age: Current age
        retirement_age: Target retirement age
        ss_age: Social Security claiming age
        medicare_age: Medicare eligibility age
        rmd_age: Required Minimum Distribution start age
    """
    render_metrics_row([
        MetricItem("Current Age", str(current_age)),
        MetricItem("Retirement", str(retirement_age)),
        MetricItem("Medicare", str(medicare_age)),
        MetricItem("SS Claiming", str(ss_age)),
        MetricItem("RMDs Start", str(rmd_age)),
    ])


def render_warning_box(
    title: str,
    message: str,
    icon: str = "⚠️",
    severity: str = "warning",
) -> None:
    """Render a styled warning/info box.

    Args:
        title: Box title
        message: Box message content
        icon: Icon to display
        severity: One of "info", "warning", "error", "success"
    """
    func_map = {
        "info": st.info,
        "warning": st.warning,
        "error": st.error,
        "success": st.success,
    }

    func = func_map.get(severity, st.warning)
    func(f"{icon} **{title}**\n\n{message}")


def render_comparison_metrics(
    label1: str,
    value1: float,
    label2: str,
    value2: float,
    format_func: Callable[[float], str] = format_currency,
    show_difference: bool = True,
) -> None:
    """Render two values with their difference.

    Args:
        label1: First metric label
        value1: First value
        label2: Second metric label
        value2: Second value
        format_func: Function to format values (takes float, returns str)
        show_difference: Whether to show the difference as third metric
    """
    difference = value2 - value1

    metrics = [
        MetricItem(label1, format_func(value1)),
        MetricItem(label2, format_func(value2)),
    ]

    if show_difference:
        if difference >= 0:
            delta_str = f"+{format_func(difference)}"
            delta_color = "normal"
        else:
            delta_str = format_func(difference)
            delta_color = "inverse"

        metrics.append(MetricItem(
            "Difference",
            format_func(abs(difference)),
            delta=delta_str,
            delta_color=delta_color,
        ))

    render_metrics_row(metrics)
