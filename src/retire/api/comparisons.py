"""Scenario comparison API endpoints."""

import asyncio
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
import plotly.graph_objects as go
from plotly.utils import PlotlyJSONEncoder

from retire.auth.dependencies import require_auth
from retire.auth.models import User
from retire.db.engine import get_db
from retire.db.repository import ScenarioRepository, SimulationResultRepository
from retire.engine.simulator import SimulationConfig
from retire.engine.parallel import ParallelSimulator, ParallelConfig

router = APIRouter()


class ComparisonResponse(BaseModel):
    """Comparison of multiple scenarios."""
    scenarios: list[dict]
    comparison_chart: dict


class BatchRunRequest(BaseModel):
    """Request to run multiple scenarios in parallel."""
    scenario_ids: list[str]
    num_simulations: int = 1000
    random_seed: Optional[int] = None


class BatchRunResponse(BaseModel):
    """Response from batch run."""
    scenarios: list[dict]
    comparison_chart: dict


@router.get("/", response_model=ComparisonResponse)
async def compare_scenarios(
    scenario_ids: list[str] = Query(...),
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(require_auth(required=False)),
):
    """Compare multiple scenarios side by side."""
    if len(scenario_ids) < 2:
        raise HTTPException(
            status_code=400,
            detail="At least 2 scenarios required for comparison",
        )

    if len(scenario_ids) > 5:
        raise HTTPException(
            status_code=400,
            detail="Maximum 5 scenarios can be compared at once",
        )

    scenario_repo = ScenarioRepository(db)
    result_repo = SimulationResultRepository(db)

    scenarios_data = []

    for scenario_id in scenario_ids:
        scenario = await scenario_repo.get_by_id(scenario_id)
        if not scenario:
            raise HTTPException(
                status_code=404,
                detail=f"Scenario {scenario_id} not found",
            )

        result = await result_repo.get_latest(scenario_id)
        if not result:
            raise HTTPException(
                status_code=404,
                detail=f"No simulation results for scenario {scenario_id}",
            )

        scenarios_data.append({
            "id": scenario.id,
            "name": scenario.name,
            "success_rate": result.success_rate,
            "median_final_balance": result.median_final_balance,
            "percentile_5_balance": result.percentile_5_balance,
            "percentile_95_balance": result.percentile_95_balance,
            "detailed_results": result.detailed_results,
        })

    # Create comparison chart
    comparison_chart = create_comparison_chart(scenarios_data)

    return ComparisonResponse(
        scenarios=scenarios_data,
        comparison_chart=comparison_chart,
    )


def create_comparison_chart(scenarios: list[dict]) -> dict:
    """Create overlaid balance projections for multiple scenarios."""
    fig = go.Figure()

    colors = [
        "rgb(59, 130, 246)",   # Blue
        "rgb(239, 68, 68)",    # Red
        "rgb(16, 185, 129)",   # Green
        "rgb(139, 92, 246)",   # Purple
        "rgb(245, 158, 11)",   # Orange
    ]

    for i, scenario in enumerate(scenarios):
        color = colors[i % len(colors)]
        details = scenario["detailed_results"]
        years = details.get("years", [])
        median = details.get("balance_p50", [])
        p25 = details.get("balance_p25", [])
        p75 = details.get("balance_p75", [])

        if not years or not median:
            continue

        # Confidence band
        years_forward = years + years[::-1]
        band = p75 + p25[::-1]

        # Extract RGB values for transparency
        rgb_values = color.replace("rgb(", "").replace(")", "")

        fig.add_trace(go.Scatter(
            x=years_forward,
            y=band,
            fill="toself",
            fillcolor=f"rgba({rgb_values}, 0.15)",
            line=dict(color="rgba(255,255,255,0)"),
            name=f"{scenario['name']} (25-75%)",
            showlegend=False,
            hoverinfo="skip",
        ))

        # Median line
        fig.add_trace(go.Scatter(
            x=years,
            y=median,
            mode="lines",
            line=dict(color=color, width=2),
            name=f"{scenario['name']} ({scenario['success_rate']*100:.0f}%)",
        ))

    fig.update_layout(
        title="Scenario Comparison: Portfolio Projections",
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


@router.get("/metrics")
async def compare_metrics(
    scenario_ids: list[str] = Query(...),
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(require_auth(required=False)),
):
    """Get comparison metrics table for scenarios."""
    scenario_repo = ScenarioRepository(db)
    result_repo = SimulationResultRepository(db)

    metrics = []

    for scenario_id in scenario_ids:
        scenario = await scenario_repo.get_by_id(scenario_id)
        if not scenario:
            continue

        result = await result_repo.get_latest(scenario_id)
        if not result:
            continue

        pydantic_scenario = scenario_repo.orm_to_pydantic(scenario)

        metrics.append({
            "id": scenario.id,
            "name": scenario.name,
            "total_balance": sum(a.balance for a in scenario.accounts),
            "withdrawal_rate": pydantic_scenario.withdrawal_rate,
            "expected_return": pydantic_scenario.expected_return,
            "success_rate": result.success_rate,
            "median_final_balance": result.median_final_balance,
            "percentile_5_balance": result.percentile_5_balance,
            "average_withdrawal": result.detailed_results.get("average_withdrawal", 0),
            "average_tax_rate": result.detailed_results.get("average_tax_rate", 0),
        })

    return {"metrics": metrics}


@router.post("/batch-run", response_model=BatchRunResponse)
async def batch_run_scenarios(
    request: BatchRunRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_auth()),
):
    """
    Run simulations for multiple scenarios in parallel.

    Uses thread pool for concurrent execution while keeping
    the async event loop responsive.
    """
    if len(request.scenario_ids) < 1:
        raise HTTPException(
            status_code=400,
            detail="At least 1 scenario required",
        )

    if len(request.scenario_ids) > 10:
        raise HTTPException(
            status_code=400,
            detail="Maximum 10 scenarios can be run at once",
        )

    scenario_repo = ScenarioRepository(db)

    # Load all scenarios
    scenarios = []
    for scenario_id in request.scenario_ids:
        scenario_orm = await scenario_repo.get_by_id(scenario_id)
        if not scenario_orm:
            raise HTTPException(
                status_code=404,
                detail=f"Scenario {scenario_id} not found",
            )
        scenarios.append(scenario_repo.orm_to_pydantic(scenario_orm))

    # Run simulations in parallel using thread pool
    sim_config = SimulationConfig(
        num_simulations=request.num_simulations,
        random_seed=request.random_seed,
    )

    # Use threaded execution within async context
    runner = ParallelSimulator(ParallelConfig(use_processes=False))

    # Run in executor to not block the event loop
    loop = asyncio.get_event_loop()
    results = await loop.run_in_executor(
        None,
        lambda: runner.run_scenarios_threaded(scenarios, sim_config)
    )

    # Save results and build response
    result_repo = SimulationResultRepository(db)
    scenarios_data = []

    for scenario, result in zip(scenarios, results):
        # Save to database
        await result_repo.save(scenario.id, result)

        scenarios_data.append({
            "id": scenario.id,
            "name": scenario.name,
            "success_rate": result.success_rate,
            "median_final_balance": result.median_final_balance,
            "percentile_5_balance": result.percentile_5_balance,
            "percentile_95_balance": result.percentile_95_balance,
            "detailed_results": {
                "years": result.years,
                "balance_p25": result.balance_p25,
                "balance_p50": result.balance_p50,
                "balance_p75": result.balance_p75,
                "average_withdrawal": result.average_withdrawal,
                "average_tax_rate": result.average_effective_tax_rate,
            },
        })

    # Create comparison chart
    comparison_chart = create_comparison_chart(scenarios_data)

    return BatchRunResponse(
        scenarios=scenarios_data,
        comparison_chart=comparison_chart,
    )
