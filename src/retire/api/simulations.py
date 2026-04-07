"""Simulation API endpoints."""

import asyncio
import json
import logging
import queue
import threading
from typing import Optional

logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
import plotly.graph_objects as go
from plotly.utils import PlotlyJSONEncoder

from retire.auth.dependencies import require_auth
from retire.auth.models import User
from retire.db.engine import get_db
from retire.db.repository import ScenarioRepository, SimulationResultRepository
from retire.engine.simulator import Simulator, SimulationConfig
from retire.engine.memory_guardrails import check_memory_budget
from retire.engine.tax_optimizer import TaxOptimizer
from retire.engine.advanced_monte_carlo import (
    AdvancedMonteCarloEngine,
    SamplingMethod,
    DistributionType,
    MarketRegime,
    SensitivityAnalyzer,
    TornadoChartData,
)
from retire.engine.beyond_monte_carlo import (
    GuardrailsStrategy,
    GuardrailsConfig,
    WhatIfAnalyzer,
    WhatIfScenario,
    OrthogonalArrayEngine,
)
from retire.models.simulation import SimulationResult

router = APIRouter()


class SimulationRequest(BaseModel):
    """Request to run a simulation."""
    num_simulations: int = 1000
    random_seed: Optional[int] = None
    sampling_method: str = "latin_hypercube"  # simple, latin_hypercube, median_latin_hypercube, sobol
    distribution_type: str = "log_normal"  # normal, log_normal, student_t, historical
    use_regime_switching: bool = False


class SimulationResponse(BaseModel):
    """Simulation result response."""
    scenario_id: str
    scenario_name: str
    num_simulations: int
    success_rate: float
    median_final_balance: float
    percentile_5_balance: float
    percentile_95_balance: float
    average_withdrawal: float
    average_tax_rate: float
    charts: dict


@router.post("/{scenario_id}/run", response_model=SimulationResponse)
async def run_simulation(
    scenario_id: str,
    request: SimulationRequest = SimulationRequest(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_auth()),
):
    """Run a Monte Carlo simulation for a scenario."""
    # Get scenario
    scenario_repo = ScenarioRepository(db)
    scenario_orm = await scenario_repo.get_by_id(scenario_id)

    if not scenario_orm:
        raise HTTPException(status_code=404, detail="Scenario not found")

    # Convert to domain model
    scenario = scenario_repo.orm_to_pydantic(scenario_orm)

    # Pre-flight memory check
    from retire.engine.memory_guardrails import check_memory_budget
    n_years = scenario.primary.life_expectancy - scenario.primary.current_age + 1
    ok, message, max_safe = check_memory_budget(request.num_simulations, n_years, 1)
    if not ok:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient memory: {message}. Max safe: {max_safe:,} simulations."
        )

    # Run simulation
    config = SimulationConfig(
        num_simulations=request.num_simulations,
        random_seed=request.random_seed,
    )
    simulator = Simulator(scenario, config)
    result = simulator.run()

    # Save result
    result_repo = SimulationResultRepository(db)
    await result_repo.save(scenario_id, result)

    # Generate charts
    charts = {
        "balance_projection": create_balance_chart(result),
        "success_gauge": create_success_gauge(result),
        "withdrawal_chart": create_withdrawal_chart(result),
    }

    return SimulationResponse(
        scenario_id=scenario_id,
        scenario_name=scenario.name,
        num_simulations=result.num_simulations,
        success_rate=result.success_rate,
        median_final_balance=result.median_final_balance,
        percentile_5_balance=result.percentile_5_balance,
        percentile_95_balance=result.percentile_95_balance,
        average_withdrawal=result.average_withdrawal,
        average_tax_rate=result.average_effective_tax_rate,
        charts=charts,
    )


@router.get("/{scenario_id}/latest")
async def get_latest_simulation(
    scenario_id: str,
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(require_auth(required=False)),
):
    """Get the most recent simulation result for a scenario."""
    result_repo = SimulationResultRepository(db)
    result = await result_repo.get_latest(scenario_id)

    if not result:
        raise HTTPException(status_code=404, detail="No simulation results found")

    return {
        "scenario_id": scenario_id,
        "run_at": result.run_at.isoformat(),
        "num_simulations": result.num_simulations,
        "success_rate": result.success_rate,
        "median_final_balance": result.median_final_balance,
        "percentile_5_balance": result.percentile_5_balance,
        "percentile_95_balance": result.percentile_95_balance,
        "detailed_results": result.detailed_results,
    }


@router.get("/{scenario_id}/run-stream")
async def run_simulation_stream(
    scenario_id: str,
    num_simulations: int = 1000,
    random_seed: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_auth()),
):
    """
    Run a simulation with Server-Sent Events for progress updates.

    Returns SSE stream with progress events during simulation,
    followed by the final result.
    """
    # Get scenario
    scenario_repo = ScenarioRepository(db)
    scenario_orm = await scenario_repo.get_by_id(scenario_id)

    if not scenario_orm:
        raise HTTPException(status_code=404, detail="Scenario not found")

    scenario = scenario_repo.orm_to_pydantic(scenario_orm)

    # Pre-flight memory check
    n_years = scenario.primary.life_expectancy - scenario.primary.current_age + 1
    ok, message, max_safe = check_memory_budget(num_simulations, n_years, 1)
    if not ok:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient memory: {message}. Max safe: {max_safe:,} simulations."
        )

    # Queue for progress updates from simulation thread
    progress_queue: queue.Queue = queue.Queue()

    def progress_callback(current_year: int, total_years: int, percent: float):
        """Callback invoked during simulation to report progress."""
        progress_queue.put({
            "event": "progress",
            "data": {
                "current_year": current_year,
                "total_years": total_years,
                "percent_complete": round(percent, 1),
            }
        })

    # Container for result from thread
    result_container: dict = {"result": None, "error": None}

    def run_simulation_sync():
        """Run simulation in a separate thread."""
        try:
            config = SimulationConfig(
                num_simulations=num_simulations,
                random_seed=random_seed,
                progress_callback=progress_callback,
            )
            simulator = Simulator(scenario, config)
            result_container["result"] = simulator.run()
        except Exception as e:
            logger.exception("Simulation failed")
            result_container["error"] = "An error occurred while running the simulation."
        finally:
            progress_queue.put({"event": "done"})

    async def event_generator():
        """Generate SSE events."""
        # Start simulation in background thread
        sim_thread = threading.Thread(target=run_simulation_sync)
        sim_thread.start()

        # Stream progress events
        while True:
            try:
                # Non-blocking check with small timeout
                msg = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: progress_queue.get(timeout=0.1)
                )

                if msg["event"] == "done":
                    break

                if msg["event"] == "progress":
                    yield f"event: progress\ndata: {json.dumps(msg['data'])}\n\n"

            except queue.Empty:
                # No message yet, continue waiting
                await asyncio.sleep(0.05)
                continue

        # Wait for thread to finish
        sim_thread.join()

        # Send final result or error
        if result_container["error"]:
            yield f"event: error\ndata: {json.dumps({'error': result_container['error']})}\n\n"
        else:
            result = result_container["result"]

            # Save result to database
            try:
                result_repo = SimulationResultRepository(db)
                await result_repo.save(scenario_id, result)
            except Exception as e:
                print(f"Warning: Failed to save simulation result: {e}")

            # Generate charts
            charts = {
                "balance_projection": create_balance_chart(result),
                "success_gauge": create_success_gauge(result),
                "withdrawal_chart": create_withdrawal_chart(result),
            }

            final_data = {
                "scenario_id": scenario_id,
                "scenario_name": scenario.name,
                "num_simulations": result.num_simulations,
                "success_rate": result.success_rate,
                "median_final_balance": result.median_final_balance,
                "percentile_5_balance": result.percentile_5_balance,
                "percentile_95_balance": result.percentile_95_balance,
                "average_withdrawal": result.average_withdrawal,
                "average_tax_rate": result.average_effective_tax_rate,
                "charts": charts,
            }
            yield f"event: result\ndata: {json.dumps(final_data)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        }
    )


def create_balance_chart(result: SimulationResult) -> dict:
    """Create Plotly balance projection chart with confidence bands."""
    fig = go.Figure()

    # 5th-95th percentile band
    years_forward = result.years + result.years[::-1]
    band_95 = result.balance_p95 + result.balance_p5[::-1]

    fig.add_trace(go.Scatter(
        x=years_forward,
        y=band_95,
        fill="toself",
        fillcolor="rgba(59, 130, 246, 0.1)",
        line=dict(color="rgba(255,255,255,0)"),
        name="5th-95th Percentile",
        showlegend=True,
        hoverinfo="skip",
    ))

    # 25th-75th percentile band
    band_75 = result.balance_p75 + result.balance_p25[::-1]

    fig.add_trace(go.Scatter(
        x=years_forward,
        y=band_75,
        fill="toself",
        fillcolor="rgba(59, 130, 246, 0.2)",
        line=dict(color="rgba(255,255,255,0)"),
        name="25th-75th Percentile",
        showlegend=True,
        hoverinfo="skip",
    ))

    # Median line
    fig.add_trace(go.Scatter(
        x=result.years,
        y=result.balance_p50,
        mode="lines",
        line=dict(color="rgb(59, 130, 246)", width=3),
        name="Median",
    ))

    # Add sample runs (faded)
    for i, run in enumerate(result.sample_runs[:5]):
        balances = [s.total_balance for s in run.yearly_snapshots]
        fig.add_trace(go.Scatter(
            x=result.years[:len(balances)],
            y=balances,
            mode="lines",
            line=dict(color="gray", width=1),
            opacity=0.3,
            name=f"Sample {i+1}",
            showlegend=False,
        ))

    fig.update_layout(
        title="Portfolio Balance Projection",
        xaxis_title="Years from Now",
        yaxis_title="Balance ($)",
        yaxis_tickformat="$,.0f",
        template="plotly_white",
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
        ),
    )

    return json.loads(json.dumps(fig.to_dict(), cls=PlotlyJSONEncoder))


def create_success_gauge(result: SimulationResult) -> dict:
    """Create success probability gauge chart."""
    success_pct = result.success_rate * 100

    # Determine color based on success rate
    if success_pct >= 90:
        bar_color = "rgb(34, 197, 94)"  # Green
    elif success_pct >= 75:
        bar_color = "rgb(234, 179, 8)"  # Yellow
    else:
        bar_color = "rgb(239, 68, 68)"  # Red

    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=success_pct,
        title={"text": "Success Probability"},
        number={"suffix": "%", "font": {"size": 40}},
        gauge={
            "axis": {"range": [0, 100], "tickwidth": 1},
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
        height=250,
        margin=dict(l=20, r=20, t=50, b=20),
    )

    return json.loads(json.dumps(fig.to_dict(), cls=PlotlyJSONEncoder))


def create_withdrawal_chart(result: SimulationResult) -> dict:
    """Create withdrawal over time chart."""
    fig = go.Figure()

    # Withdrawal band
    years_forward = result.years + result.years[::-1]
    band = result.withdrawal_p75 + result.withdrawal_p25[::-1]

    fig.add_trace(go.Scatter(
        x=years_forward,
        y=band,
        fill="toself",
        fillcolor="rgba(16, 185, 129, 0.2)",
        line=dict(color="rgba(255,255,255,0)"),
        name="25th-75th Percentile",
        hoverinfo="skip",
    ))

    # Median withdrawal
    fig.add_trace(go.Scatter(
        x=result.years,
        y=result.withdrawal_p50,
        mode="lines",
        line=dict(color="rgb(16, 185, 129)", width=2),
        name="Median Withdrawal",
    ))

    fig.update_layout(
        title="Annual Withdrawals",
        xaxis_title="Years from Now",
        yaxis_title="Withdrawal ($)",
        yaxis_tickformat="$,.0f",
        template="plotly_white",
        hovermode="x unified",
    )

    return json.loads(json.dumps(fig.to_dict(), cls=PlotlyJSONEncoder))


@router.get("/{scenario_id}/tax-optimization")
async def get_tax_optimization(
    scenario_id: str,
    target_bracket: str = "12%",
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(require_auth(required=False)),
):
    """
    Generate tax optimization recommendations for a scenario.

    Analyzes the scenario and provides:
    - RMD projections over time
    - Roth conversion recommendations
    - Estimated tax savings

    Args:
        scenario_id: The scenario to analyze
        target_bracket: Target tax bracket to fill with conversions ("10%", "12%", "22%", "24%")

    Returns:
        Tax optimization plan with recommendations
    """
    # Get scenario
    scenario_repo = ScenarioRepository(db)
    scenario_orm = await scenario_repo.get_by_id(scenario_id)

    if not scenario_orm:
        raise HTTPException(status_code=404, detail="Scenario not found")

    scenario = scenario_repo.orm_to_pydantic(scenario_orm)

    # Run tax optimizer
    optimizer = TaxOptimizer(
        scenario=scenario,
        expected_return=scenario.expected_return,
        inflation_rate=scenario.inflation_rate,
    )

    plan = optimizer.generate_optimization_plan()

    # Convert to JSON-serializable format
    return {
        "scenario_id": scenario_id,
        "scenario_name": scenario.name,
        "current_pretax_balance": scenario.pretax_balance,
        "current_roth_balance": scenario.roth_balance,
        "rmd_projections": [
            {
                "age": p.age,
                "year": p.year,
                "pretax_balance": round(p.pretax_balance, 0),
                "rmd_amount": round(p.rmd_amount, 0),
                "tax_on_rmd": round(p.tax_on_rmd, 0),
                "effective_rate": round(p.effective_rate, 1),
                "cumulative_rmd": round(p.cumulative_rmd, 0),
                "cumulative_tax": round(p.cumulative_tax, 0),
            }
            for p in plan.rmd_projections
            if p.age >= 73 or p.rmd_amount > 0  # Only show RMD years
        ],
        "conversion_recommendations": [
            {
                "year": r.year,
                "age": r.age,
                "current_pretax": round(r.current_pretax, 0),
                "current_roth": round(r.current_roth, 0),
                "recommended_conversion": round(r.recommended_conversion, 0),
                "tax_on_conversion": round(r.tax_on_conversion, 0),
                "tax_bracket_used": r.tax_bracket_used,
                "rationale": r.rationale,
            }
            for r in plan.conversion_recommendations
        ],
        "total_lifetime_rmd_tax": round(plan.total_lifetime_rmd_tax, 0),
        "total_conversion_tax": round(plan.total_conversion_tax, 0),
        "estimated_tax_savings": round(plan.estimated_tax_savings, 0),
        "optimal_conversion_years": plan.optimal_conversion_years,
        "summary": plan.summary,
        "key_insights": plan.key_insights,
    }


@router.get("/{scenario_id}/sensitivity-analysis")
async def run_sensitivity_analysis(
    scenario_id: str,
    num_simulations: int = Query(default=10000, ge=1000, le=100000),
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(require_auth(required=False)),
):
    """
    Run sensitivity analysis (tornado chart) for a scenario.

    Tests how varying each key parameter affects the success rate.
    Returns data for tornado chart visualization.

    Args:
        scenario_id: The scenario to analyze
        num_simulations: Number of simulations per parameter test

    Returns:
        Tornado chart data showing impact of each variable
    """
    import numpy as np

    # Get scenario
    scenario_repo = ScenarioRepository(db)
    scenario_orm = await scenario_repo.get_by_id(scenario_id)

    if not scenario_orm:
        raise HTTPException(status_code=404, detail="Scenario not found")

    scenario = scenario_repo.orm_to_pydantic(scenario_orm)

    # Define base parameters
    base_params = {
        "withdrawal_rate": scenario.withdrawal_rate,
        "retirement_age": scenario.primary.retirement_age,
        "expected_return": scenario.expected_return,
        "inflation_rate": scenario.inflation_rate,
        "annual_contribution": sum(a.annual_contribution for a in scenario.accounts),
        "life_expectancy": scenario.primary.life_expectancy,
    }

    # Define parameter ranges (10th and 90th percentile typical ranges)
    variable_ranges = {
        "withdrawal_rate": (0.03, 0.05, "Withdrawal Rate (3%-5%)"),
        "retirement_age": (scenario.primary.retirement_age - 3, scenario.primary.retirement_age + 3, "Retirement Age (±3 years)"),
        "expected_return": (0.05, 0.09, "Expected Return (5%-9%)"),
        "inflation_rate": (0.02, 0.04, "Inflation Rate (2%-4%)"),
        "life_expectancy": (scenario.primary.life_expectancy - 5, scenario.primary.life_expectancy + 5, "Life Expectancy (±5 years)"),
    }

    # Helper function to run simulation with modified params
    def run_sim_with_params(params: dict, n_sims: int) -> float:
        """Run simulation and return success rate."""
        from retire.models.scenario import Scenario
        import copy

        # Create modified scenario
        modified = copy.deepcopy(scenario)
        modified.withdrawal_rate = params["withdrawal_rate"]
        modified.primary.retirement_age = int(params["retirement_age"])
        modified.expected_return = params["expected_return"]
        modified.inflation_rate = params["inflation_rate"]
        modified.primary.life_expectancy = int(params["life_expectancy"])

        config = SimulationConfig(num_simulations=n_sims)
        simulator = Simulator(modified, config)
        result = simulator.run()
        return result.success_rate

    # Run sensitivity analysis
    analyzer = SensitivityAnalyzer(run_sim_with_params)
    tornado_data = analyzer.run_tornado_analysis(
        base_params=base_params,
        variable_ranges=variable_ranges,
        n_simulations=num_simulations,
    )

    # Calculate importance contributions
    # Build response with sorted results
    sorted_vars = [tornado_data.variables[i] for i in tornado_data.sorted_indices]
    sorted_low = [tornado_data.low_impacts[i] * 100 for i in tornado_data.sorted_indices]
    sorted_high = [tornado_data.high_impacts[i] * 100 for i in tornado_data.sorted_indices]
    sorted_ranges = [abs(sorted_high[i] - sorted_low[i]) for i in range(len(sorted_vars))]

    # Calculate contribution percentages
    total_range = sum(sorted_ranges) if sum(sorted_ranges) > 0 else 1
    contributions = [r / total_range * 100 for r in sorted_ranges]

    return {
        "scenario_id": scenario_id,
        "base_success_rate": round(tornado_data.base_success_rate * 100, 1),
        "num_simulations_per_test": num_simulations,
        "tornado_data": {
            "variables": sorted_vars,
            "low_impacts": [round(x, 2) for x in sorted_low],
            "high_impacts": [round(x, 2) for x in sorted_high],
            "total_impacts": [round(x, 2) for x in sorted_ranges],
            "contributions": [round(x, 1) for x in contributions],
        },
        "key_insights": generate_sensitivity_insights(
            sorted_vars, sorted_low, sorted_high, contributions, tornado_data.base_success_rate
        ),
    }


def generate_sensitivity_insights(
    variables: list[str],
    low_impacts: list[float],
    high_impacts: list[float],
    contributions: list[float],
    base_success: float,
) -> list[str]:
    """Generate human-readable insights from sensitivity analysis."""
    insights = []

    if len(variables) == 0:
        return ["Insufficient data for sensitivity analysis"]

    # Most impactful variable
    most_impactful = variables[0]
    impact_range = abs(high_impacts[0] - low_impacts[0])
    insights.append(
        f"**{most_impactful}** has the largest impact on success rate, "
        f"causing a {impact_range:.1f}% swing in outcomes."
    )

    # Contribution insight
    if contributions[0] > 40:
        insights.append(
            f"This single factor accounts for {contributions[0]:.0f}% of all outcome variation."
        )

    # Direction insights
    for i, var in enumerate(variables[:3]):
        if low_impacts[i] < -5:
            insights.append(f"⚠️ Pessimistic {var.lower()} reduces success rate by {abs(low_impacts[i]):.1f}%")
        if high_impacts[i] > 5:
            insights.append(f"✅ Optimistic {var.lower()} improves success rate by {high_impacts[i]:.1f}%")

    # Overall assessment
    if base_success >= 0.9:
        insights.append("📊 Your plan is resilient to most parameter changes.")
    elif base_success >= 0.75:
        insights.append("📊 Your plan is moderately sensitive to key assumptions.")
    else:
        insights.append("📊 Your plan is highly sensitive to assumptions - consider adjustments.")

    return insights


@router.get("/{scenario_id}/simulation-options")
async def get_simulation_options(
    scenario_id: str,
    user: Optional[User] = Depends(require_auth(required=False)),
):
    """
    Get available simulation options for the advanced Monte Carlo engine.

    Returns available sampling methods, distribution types, and regime presets.
    """
    return {
        "sampling_methods": [
            {"value": "simple", "label": "Simple Monte Carlo", "description": "Basic random sampling"},
            {"value": "latin_hypercube", "label": "Latin Hypercube (Recommended)", "description": "More uniform coverage, better accuracy"},
            {"value": "median_latin_hypercube", "label": "Median Latin Hypercube", "description": "Most accurate for given sample size"},
            {"value": "sobol", "label": "Sobol Sequence", "description": "Quasi-random, best for <40 year simulations"},
        ],
        "distribution_types": [
            {"value": "log_normal", "label": "Log-Normal (Default)", "description": "Standard financial modeling assumption"},
            {"value": "normal", "label": "Normal", "description": "Simpler distribution, may underestimate extremes"},
            {"value": "student_t", "label": "Fat-Tailed (Student-t)", "description": "Better captures market crashes and booms"},
            {"value": "historical", "label": "Historical Bootstrap", "description": "Uses actual S&P 500 returns since 1928"},
        ],
        "regime_presets": [
            {
                "name": "Two-State (Bull/Bear)",
                "description": "Markets alternate between good and bad periods",
                "regimes": [
                    {"name": "Bull", "mean": 0.12, "std": 0.12},
                    {"name": "Bear", "mean": -0.05, "std": 0.25},
                ],
            },
            {
                "name": "Three-State (Normal/Boom/Crisis)",
                "description": "Includes rare extreme events",
                "regimes": [
                    {"name": "Normal", "mean": 0.08, "std": 0.12},
                    {"name": "Boom", "mean": 0.20, "std": 0.10},
                    {"name": "Crisis", "mean": -0.25, "std": 0.35},
                ],
            },
        ],
    }


# BEYOND MONTE CARLO ENDPOINTS


@router.get("/{scenario_id}/what-if-scenarios")
async def get_what_if_scenarios(
    scenario_id: str,
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(require_auth(required=False)),
):
    """
    Get available what-if scenarios and run analysis.

    Returns results for all preset historical scenarios, showing how
    the portfolio would perform in each situation.
    """
    # Get scenario
    scenario_repo = ScenarioRepository(db)
    scenario_orm = await scenario_repo.get_by_id(scenario_id)

    if not scenario_orm:
        raise HTTPException(status_code=404, detail="Scenario not found")

    scenario = scenario_repo.orm_to_pydantic(scenario_orm)

    # Calculate initial portfolio and base spending
    initial_portfolio = scenario.total_balance
    base_spending = initial_portfolio * scenario.withdrawal_rate

    # Run what-if analysis
    analyzer = WhatIfAnalyzer(
        initial_portfolio=initial_portfolio,
        base_spending=base_spending,
        use_guardrails=True,
    )

    results = analyzer.run_all_scenarios()

    # Format results
    scenario_results = []
    for name, result in results.items():
        preset = WhatIfAnalyzer.PRESET_SCENARIOS.get(name)
        scenario_results.append({
            "id": name,
            "name": result.scenario_name,
            "description": preset.description if preset else "",
            "starting_portfolio": round(result.starting_portfolio, 0),
            "ending_portfolio": round(result.ending_portfolio, 0),
            "portfolio_change_pct": round((result.ending_portfolio / result.starting_portfolio - 1) * 100, 1) if result.starting_portfolio > 0 else 0,
            "total_withdrawals": round(result.total_withdrawals, 0),
            "average_spending": round(result.average_spending, 0),
            "adjustments_count": result.adjustments_count,
            "years_below_floor": result.years_below_floor,
            "ran_out_of_money": result.ran_out_of_money,
            "ran_out_year": result.ran_out_year,
            "portfolio_trajectory": [round(x, 0) for x in result.portfolio_trajectory],
            "spending_trajectory": [round(x, 0) for x in result.spending_trajectory],
            "actions_taken": result.actions_taken[:5],  # Limit to 5 actions for UI
        })

    return {
        "scenario_id": scenario_id,
        "initial_portfolio": round(initial_portfolio, 0),
        "base_spending": round(base_spending, 0),
        "withdrawal_rate": scenario.withdrawal_rate,
        "scenarios": scenario_results,
        "insights": generate_what_if_insights(scenario_results),
    }


def generate_what_if_insights(results: list[dict]) -> list[str]:
    """Generate insights from what-if scenario analysis."""
    insights = []

    # Count scenarios that ran out of money
    failures = [r for r in results if r["ran_out_of_money"]]
    if len(failures) == 0:
        insights.append("✅ Your portfolio survives all tested historical scenarios!")
    else:
        insights.append(f"⚠️ Your portfolio runs out of money in {len(failures)} of {len(results)} scenarios: " +
                       ", ".join([f["name"] for f in failures]))

    # Best and worst outcomes
    if results:
        best = max(results, key=lambda x: x["ending_portfolio"])
        worst = min(results, key=lambda x: x["ending_portfolio"])
        insights.append(f"📈 Best outcome: **{best['name']}** - Portfolio grows to ${best['ending_portfolio']:,.0f}")
        insights.append(f"📉 Worst outcome: **{worst['name']}** - Portfolio ends at ${worst['ending_portfolio']:,.0f}")

    # Average adjustments needed
    avg_adjustments = sum(r["adjustments_count"] for r in results) / len(results) if results else 0
    if avg_adjustments > 3:
        insights.append(f"⚙️ On average, {avg_adjustments:.1f} spending adjustments needed across scenarios")

    return insights


@router.get("/{scenario_id}/what-if-scenarios/{scenario_name}")
async def run_single_what_if(
    scenario_id: str,
    scenario_name: str,
    use_guardrails: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(require_auth(required=False)),
):
    """
    Run a single what-if scenario with detailed results.

    Args:
        scenario_name: Name of preset scenario (2008_crisis, stagflation_70s, etc.)
        use_guardrails: Whether to use guardrails strategy
    """
    # Get scenario
    scenario_repo = ScenarioRepository(db)
    scenario_orm = await scenario_repo.get_by_id(scenario_id)

    if not scenario_orm:
        raise HTTPException(status_code=404, detail="Scenario not found")

    scenario = scenario_repo.orm_to_pydantic(scenario_orm)

    # Check if scenario name is valid
    if scenario_name not in WhatIfAnalyzer.PRESET_SCENARIOS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown scenario. Available: {list(WhatIfAnalyzer.PRESET_SCENARIOS.keys())}"
        )

    # Run analysis
    initial_portfolio = scenario.total_balance
    base_spending = initial_portfolio * scenario.withdrawal_rate

    analyzer = WhatIfAnalyzer(
        initial_portfolio=initial_portfolio,
        base_spending=base_spending,
        use_guardrails=use_guardrails,
    )

    preset = WhatIfAnalyzer.PRESET_SCENARIOS[scenario_name]
    result = analyzer.run_scenario(preset)

    return {
        "scenario_id": scenario_id,
        "what_if_scenario": scenario_name,
        "scenario_name": result.scenario_name,
        "description": preset.description,
        "use_guardrails": use_guardrails,
        "market_returns": preset.market_returns,
        "inflation_rates": preset.inflation_rates,
        "starting_portfolio": round(result.starting_portfolio, 0),
        "ending_portfolio": round(result.ending_portfolio, 0),
        "total_withdrawals": round(result.total_withdrawals, 0),
        "average_spending": round(result.average_spending, 0),
        "adjustments_count": result.adjustments_count,
        "years_below_floor": result.years_below_floor,
        "ran_out_of_money": result.ran_out_of_money,
        "ran_out_year": result.ran_out_year,
        "portfolio_trajectory": [round(x, 0) for x in result.portfolio_trajectory],
        "spending_trajectory": [round(x, 0) for x in result.spending_trajectory],
        "actions_taken": result.actions_taken,
    }


@router.post("/{scenario_id}/what-if-scenarios/compare")
async def compare_strategies(
    scenario_id: str,
    scenario_name: str = Query(default="2008_crisis"),
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(require_auth(required=False)),
):
    """
    Compare guardrails vs fixed withdrawal strategy for a given scenario.

    Returns side-by-side comparison of outcomes.
    """
    # Get scenario
    scenario_repo = ScenarioRepository(db)
    scenario_orm = await scenario_repo.get_by_id(scenario_id)

    if not scenario_orm:
        raise HTTPException(status_code=404, detail="Scenario not found")

    scenario = scenario_repo.orm_to_pydantic(scenario_orm)

    # Check if scenario name is valid
    if scenario_name not in WhatIfAnalyzer.PRESET_SCENARIOS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown scenario. Available: {list(WhatIfAnalyzer.PRESET_SCENARIOS.keys())}"
        )

    # Run comparison
    initial_portfolio = scenario.total_balance
    base_spending = initial_portfolio * scenario.withdrawal_rate

    analyzer = WhatIfAnalyzer(
        initial_portfolio=initial_portfolio,
        base_spending=base_spending,
    )

    comparison = analyzer.compare_strategies(scenario_name)

    return {
        "scenario_id": scenario_id,
        "what_if_scenario": scenario_name,
        "initial_portfolio": round(initial_portfolio, 0),
        "base_spending": round(base_spending, 0),
        "guardrails_result": {
            "ending_portfolio": round(comparison["guardrails"]["ending_portfolio"], 0),
            "total_withdrawals": round(comparison["guardrails"]["total_withdrawals"], 0),
            "average_spending": round(comparison["guardrails"]["average_spending"], 0),
            "adjustments": comparison["guardrails"]["adjustments"],
            "ran_out": comparison["guardrails"]["ran_out"],
        },
        "fixed_withdrawal_result": {
            "ending_portfolio": round(comparison["fixed_withdrawal"]["ending_portfolio"], 0),
            "total_withdrawals": round(comparison["fixed_withdrawal"]["total_withdrawals"], 0),
            "average_spending": round(comparison["fixed_withdrawal"]["average_spending"], 0),
            "adjustments": 0,
            "ran_out": comparison["fixed_withdrawal"]["ran_out"],
        },
        "difference": {
            "portfolio_preserved": round(comparison["difference"]["portfolio_preserved"], 0),
            "spending_difference": round(comparison["difference"]["spending_difference"], 0),
        },
        "recommendation": generate_comparison_recommendation(comparison),
    }


def generate_comparison_recommendation(comparison: dict) -> str:
    """Generate recommendation based on strategy comparison."""
    guardrails = comparison["guardrails"]
    fixed = comparison["fixed_withdrawal"]

    # Check for ruin
    if guardrails["ran_out"] and not fixed["ran_out"]:
        return "⚠️ Guardrails still ran out - your withdrawal rate may be too aggressive."
    if fixed["ran_out"] and not guardrails["ran_out"]:
        return "✅ Guardrails saved your portfolio! Fixed withdrawal would have failed."
    if guardrails["ran_out"] and fixed["ran_out"]:
        return "🛑 Both strategies failed - consider reducing withdrawal rate."

    # Compare outcomes
    preserved = comparison["difference"]["portfolio_preserved"]
    spending_diff = comparison["difference"]["spending_difference"]

    if preserved > 0 and spending_diff >= 0:
        return f"✅ Guardrails wins: Preserved ${preserved:,.0f} more while maintaining similar spending."
    elif preserved > 0 and spending_diff < 0:
        return f"⚖️ Trade-off: Guardrails preserved ${preserved:,.0f} more but reduced spending by ${abs(spending_diff):,.0f}/yr."
    elif preserved <= 0 and spending_diff > 0:
        return f"💰 Guardrails allowed ${spending_diff:,.0f}/yr more spending but ended with less portfolio."
    else:
        return "📊 Results are similar between strategies for this scenario."


@router.get("/{scenario_id}/guardrails-config")
async def get_guardrails_config(
    scenario_id: str,
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(require_auth(required=False)),
):
    """
    Get guardrails configuration and current recommended action.

    Returns the current guardrails settings and any immediate
    recommendations based on recent portfolio performance.
    """
    # Get scenario
    scenario_repo = ScenarioRepository(db)
    scenario_orm = await scenario_repo.get_by_id(scenario_id)

    if not scenario_orm:
        raise HTTPException(status_code=404, detail="Scenario not found")

    scenario = scenario_repo.orm_to_pydantic(scenario_orm)

    # Create guardrails config
    config = GuardrailsConfig()

    # Calculate spending bounds
    initial_portfolio = scenario.total_balance
    base_spending = initial_portfolio * scenario.withdrawal_rate
    spending_floor = base_spending * config.spending_floor_percent
    spending_ceiling = base_spending * config.spending_ceiling_percent

    return {
        "scenario_id": scenario_id,
        "initial_portfolio": round(initial_portfolio, 0),
        "base_spending": round(base_spending, 0),
        "spending_bounds": {
            "floor": round(spending_floor, 0),
            "floor_percent": config.spending_floor_percent * 100,
            "ceiling": round(spending_ceiling, 0),
            "ceiling_percent": config.spending_ceiling_percent * 100,
        },
        "decline_triggers": {
            "mild": {
                "threshold_percent": config.mild_decline_threshold * 100,
                "adjustment_percent": config.mild_decline_adjustment * 100,
            },
            "moderate": {
                "threshold_percent": config.moderate_decline_threshold * 100,
                "adjustment_percent": config.moderate_decline_adjustment * 100,
            },
            "severe": {
                "threshold_percent": config.severe_decline_threshold * 100,
                "adjustment_percent": config.severe_decline_adjustment * 100,
            },
        },
        "surge_triggers": {
            "mild": {
                "threshold_percent": config.mild_surge_threshold * 100,
                "adjustment_percent": config.mild_surge_adjustment * 100,
            },
            "strong": {
                "threshold_percent": config.strong_surge_threshold * 100,
                "cap_percent": config.strong_surge_cap * 100,
            },
        },
        "recovery_settings": {
            "threshold_percent": config.recovery_threshold * 100,
            "gradual_steps": config.gradual_recovery_steps,
        },
        "explanation": {
            "title": "How Guardrails Work",
            "description": (
                "Guardrails dynamically adjust your spending based on portfolio performance. "
                "When markets drop, you reduce spending to preserve capital. When markets surge, "
                "you can increase spending. This helps avoid the 'pass/fail' mentality of "
                "traditional Monte Carlo analysis."
            ),
            "key_benefits": [
                "🛡️ Protects against sequence of returns risk",
                "📈 Allows you to spend more in good times",
                "⚖️ Balances lifestyle vs portfolio preservation",
                "🔄 Adapts to real market conditions",
            ],
        },
    }


@router.post("/{scenario_id}/guardrails-simulate")
async def simulate_guardrails_year(
    scenario_id: str,
    current_portfolio: float = Query(..., description="Current portfolio value"),
    market_return: float = Query(..., description="Most recent annual return (e.g., -0.15 for -15%)"),
    inflation_rate: float = Query(default=0.03, description="Current inflation rate"),
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(require_auth(required=False)),
):
    """
    Simulate a single year with guardrails strategy.

    Given current portfolio value and recent market performance,
    returns the recommended withdrawal and any actions to take.

    This endpoint is useful for real-time decision making.
    """
    # Get scenario
    scenario_repo = ScenarioRepository(db)
    scenario_orm = await scenario_repo.get_by_id(scenario_id)

    if not scenario_orm:
        raise HTTPException(status_code=404, detail="Scenario not found")

    scenario = scenario_repo.orm_to_pydantic(scenario_orm)

    # Create guardrails strategy
    initial_portfolio = scenario.total_balance
    base_spending = initial_portfolio * scenario.withdrawal_rate

    strategy = GuardrailsStrategy(
        initial_portfolio=initial_portfolio,
        base_spending=base_spending,
    )

    # Update peak if current is higher
    strategy.peak_portfolio = max(initial_portfolio, current_portfolio)

    # Calculate recommended withdrawal
    recommended, action = strategy.calculate_withdrawal(
        current_portfolio=current_portfolio,
        market_return=market_return,
        inflation_rate=inflation_rate,
    )

    # Get current band
    band = strategy.get_current_band(current_portfolio)

    response = {
        "scenario_id": scenario_id,
        "current_portfolio": round(current_portfolio, 0),
        "market_return_pct": round(market_return * 100, 1),
        "recommended_withdrawal": round(recommended, 0),
        "recommended_monthly": round(recommended / 12, 0),
        "spending_band": {
            "floor": round(band.floor, 0),
            "base": round(band.base, 0),
            "ceiling": round(band.ceiling, 0),
        },
        "portfolio_status": {
            "vs_initial": round((current_portfolio / initial_portfolio - 1) * 100, 1),
            "vs_peak": round((current_portfolio / strategy.peak_portfolio - 1) * 100, 1),
        },
    }

    if action:
        response["action"] = {
            "trigger": action.trigger.value,
            "adjustment_percent": round(action.adjustment_percent, 1),
            "reason": action.reason,
            "urgency": action.urgency,
        }
    else:
        response["action"] = None
        response["status"] = "✅ No adjustment needed - continue current spending"

    return response
