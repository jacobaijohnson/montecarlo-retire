"""
Reusable chart components for the Monte Carlo Retire.

All chart functions return Plotly Figure objects.
"""

import plotly.graph_objects as go
from typing import Optional

# Colors from constants
COLOR_PRIMARY = "rgb(59, 130, 246)"    # Blue
COLOR_SUCCESS = "rgb(34, 197, 94)"     # Green
COLOR_WARNING = "rgb(234, 179, 8)"     # Yellow
COLOR_DANGER = "rgb(239, 68, 68)"      # Red
COLOR_PURPLE = "rgb(139, 92, 246)"     # Purple
COLOR_ORANGE = "rgb(245, 158, 11)"     # Orange


def create_success_gauge(
    success_rate: float,
    title: str = "Success Rate",
    height: int = 250,
) -> go.Figure:
    """
    Create a success rate gauge chart.

    Args:
        success_rate: Value between 0 and 1 (e.g., 0.87 for 87%)
        title: Chart title
        height: Chart height in pixels

    Returns:
        Plotly Figure object
    """
    success_pct = success_rate * 100

    # Color based on success rate
    if success_pct >= 90:
        bar_color = COLOR_SUCCESS
    elif success_pct >= 75:
        bar_color = COLOR_WARNING
    else:
        bar_color = COLOR_DANGER

    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=success_pct,
        title={"text": title},
        number={"suffix": "%", "font": {"size": 40}},
        gauge={
            "axis": {"range": [0, 100]},
            "bar": {"color": bar_color},
            "steps": [
                {"range": [0, 75], "color": "rgba(239, 68, 68, 0.2)"},
                {"range": [75, 90], "color": "rgba(234, 179, 8, 0.2)"},
                {"range": [90, 100], "color": "rgba(34, 197, 94, 0.2)"},
            ],
            "threshold": {
                "line": {"color": "black", "width": 4},
                "thickness": 0.75,
                "value": 90,
            },
        },
    ))

    fig.update_layout(
        height=height,
        margin=dict(l=20, r=20, t=50, b=20),
    )

    return fig


def create_projection_chart(
    years: list[int],
    balance_p5: list[float],
    balance_p25: list[float],
    balance_p50: list[float],
    balance_p75: list[float],
    balance_p95: list[float],
    current_age: int,
    retirement_age: int,
    show_real: bool = False,
    inflation_rate: float = 0.03,
) -> go.Figure:
    """
    Create portfolio projection chart with confidence bands.

    Args:
        years: List of year indices (0, 1, 2, ...)
        balance_p5: 5th percentile balances
        balance_p25: 25th percentile balances
        balance_p50: Median balances
        balance_p75: 75th percentile balances
        balance_p95: 95th percentile balances
        current_age: Current age of primary person
        retirement_age: Retirement age
        show_real: If True, adjust for inflation (show real dollars)
        inflation_rate: Annual inflation rate for adjustment

    Returns:
        Plotly Figure object
    """
    # Optionally adjust for inflation
    if show_real:
        deflator = [(1 + inflation_rate) ** -y for y in years]
        balance_p5 = [b * d for b, d in zip(balance_p5, deflator)]
        balance_p25 = [b * d for b, d in zip(balance_p25, deflator)]
        balance_p50 = [b * d for b, d in zip(balance_p50, deflator)]
        balance_p75 = [b * d for b, d in zip(balance_p75, deflator)]
        balance_p95 = [b * d for b, d in zip(balance_p95, deflator)]

    # Validate trajectory lengths match (QA-008)
    min_len = min(len(balance_p95), len(balance_p50), len(balance_p25), len(balance_p75), len(balance_p5))
    if min_len < len(balance_p95):
        import logging
        logging.getLogger(__name__).warning(
            f"Trajectory length mismatch: truncating to {min_len} years"
        )
        balance_p95 = balance_p95[:min_len]
        balance_p75 = balance_p75[:min_len]
        balance_p50 = balance_p50[:min_len]
        balance_p25 = balance_p25[:min_len]
        balance_p5 = balance_p5[:min_len]
        years = years[:min_len]

    fig = go.Figure()

    # 5-95% band
    years_forward = years + years[::-1]
    band_95 = balance_p95 + balance_p5[::-1]
    fig.add_trace(go.Scatter(
        x=years_forward, y=band_95,
        fill='toself', fillcolor='rgba(59, 130, 246, 0.1)',
        line=dict(color='rgba(255,255,255,0)'),
        name='5-95%', hoverinfo='skip'
    ))

    # 25-75% band
    band_75 = balance_p75 + balance_p25[::-1]
    fig.add_trace(go.Scatter(
        x=years_forward, y=band_75,
        fill='toself', fillcolor='rgba(59, 130, 246, 0.25)',
        line=dict(color='rgba(255,255,255,0)'),
        name='25-75%', hoverinfo='skip'
    ))

    # Median line
    fig.add_trace(go.Scatter(
        x=years, y=balance_p50, name='Median',
        line=dict(color=COLOR_PRIMARY, width=3)
    ))

    # Best/Worst lines
    fig.add_trace(go.Scatter(
        x=years, y=balance_p95, name='Best (95th)',
        line=dict(color=COLOR_SUCCESS, width=2, dash='dot')
    ))
    fig.add_trace(go.Scatter(
        x=years, y=balance_p5, name='Worst (5th)',
        line=dict(color=COLOR_DANGER, width=2, dash='dot')
    ))

    # Only draw retirement line if within chart data range (QA-009)
    ret_yr = retirement_age - current_age
    if 0 <= ret_yr < len(years):
        fig.add_vline(x=ret_yr, line_dash="dash", line_color="green")
        # Position annotation at top of chart, above the data
        max_balance = max(balance_p95) if balance_p95 else 1000000
        fig.add_annotation(
            x=ret_yr, y=max_balance * 1.05,
            text="🎉 Retire", showarrow=False,
            yanchor="bottom", font=dict(size=11, color="green")
        )

    dollar_type = "Today's $" if show_real else "Future $"
    fig.update_layout(
        xaxis_title=f"Years (Age {current_age}+)",
        yaxis_title=f"Balance ({dollar_type})",
        yaxis_tickformat="$,.0f",
        legend=dict(orientation="h", y=1.02),
        hovermode="x unified",
    )

    return fig


def create_income_pie(
    portfolio_income: float,
    ss_income: float,
    spouse_ss_income: float = 0,
) -> go.Figure:
    """
    Create income breakdown pie chart.

    Args:
        portfolio_income: Annual income from portfolio withdrawals
        ss_income: Annual Social Security income (primary)
        spouse_ss_income: Annual spouse Social Security income

    Returns:
        Plotly Figure object
    """
    labels = ['Portfolio Withdrawals']
    values = [portfolio_income]
    colors = [COLOR_ORANGE]

    if ss_income > 0:
        labels.append('Social Security (Primary)')
        values.append(ss_income)
        colors.append(COLOR_PURPLE)

    if spouse_ss_income > 0:
        labels.append('Social Security (Spouse)')
        values.append(spouse_ss_income)
        colors.append('rgb(236, 72, 153)')  # Pink

    fig = go.Figure(go.Pie(
        labels=labels,
        values=values,
        hole=0.4,
        marker_colors=colors,
    ))

    fig.update_layout(
        margin=dict(l=20, r=20, t=30, b=20),
    )

    return fig


def create_tornado_chart(
    variables: list[str],
    low_impacts: list[float],
    high_impacts: list[float],
    base_success_rate: float,
) -> go.Figure:
    """
    Create tornado chart for sensitivity analysis.

    Args:
        variables: Variable names
        low_impacts: Impact of low values (negative = worse)
        high_impacts: Impact of high values (positive = better)
        base_success_rate: Base case success rate

    Returns:
        Plotly Figure object
    """
    fig = go.Figure()

    # Pessimistic (red bars going left)
    fig.add_trace(go.Bar(
        y=variables, x=low_impacts,
        orientation='h', name='Pessimistic',
        marker_color='rgba(239, 68, 68, 0.7)'
    ))

    # Optimistic (green bars going right)
    fig.add_trace(go.Bar(
        y=variables, x=high_impacts,
        orientation='h', name='Optimistic',
        marker_color='rgba(34, 197, 94, 0.7)'
    ))

    fig.update_layout(
        barmode='relative',
        xaxis_title="Impact on Success Rate (%)",
        yaxis_title="",
        legend=dict(orientation="h", y=1.02),
        height=300 + len(variables) * 30,
    )

    # Add base line
    fig.add_vline(x=0, line_dash="solid", line_color="black", line_width=1)

    return fig


def create_ruin_probability_chart(
    years: list[int],
    ruin_probabilities: list[float],
    current_age: int,
) -> go.Figure:
    """
    Create chart showing probability of ruin by year.

    Args:
        years: List of year indices
        ruin_probabilities: Cumulative probability of running out by each year
        current_age: Current age for x-axis labeling

    Returns:
        Plotly Figure object
    """
    ages = [current_age + y for y in years]

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=ages, y=[p * 100 for p in ruin_probabilities],
        mode='lines+markers',
        line=dict(color=COLOR_DANGER, width=2),
        fill='tozeroy',
        fillcolor='rgba(239, 68, 68, 0.2)',
        name='Ruin Probability'
    ))

    fig.update_layout(
        xaxis_title="Age",
        yaxis_title="Cumulative Ruin Probability (%)",
        yaxis_range=[0, 100],
        hovermode="x unified",
    )

    return fig
