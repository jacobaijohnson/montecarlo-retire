#!/usr/bin/env python3
"""
Sample simulation with institutional glide paths and risk metrics.
Demonstrates the integrated Vanguard/BlackRock/Fidelity models.
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from retire.domain.simulator import SimulationConfig, Simulator
from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.models.scenario import (
    AnnuityStrategy,
    GlidePathPhilosophy,
    RiskToleranceLevel,
    Scenario,
)


def create_institutional_scenario():
    """Create a scenario with institutional features enabled."""
    # Person born in 1970 = 55 years old in 2025
    return Scenario(
        name="Institutional Test Scenario",
        description="Test scenario with glide paths and risk metrics",
        primary=Person(
            name="Test User",
            birth_date=date(1970, 6, 15),  # 55 years old
            retirement_age=65,
            life_expectancy=90,
            estimated_ss_benefit=2800,  # Monthly SS benefit at FRA
        ),
        accounts=[
            Account(
                name="Taxable Brokerage",
                account_type=AccountType.TAXABLE_BROKERAGE,
                balance=500_000,
                cost_basis=300_000,
            ),
            Account(
                name="Traditional 401k",
                account_type=AccountType.TRADITIONAL_401K,
                balance=800_000,
            ),
            Account(
                name="Roth 401k",
                account_type=AccountType.ROTH_401K,
                balance=200_000,
            ),
            Account(
                name="Traditional IRA",
                account_type=AccountType.TRADITIONAL_IRA,
                balance=100_000,
            ),
            Account(
                name="Roth IRA",
                account_type=AccountType.ROTH_IRA,
                balance=150_000,
            ),
        ],
        annual_expenses=80_000,
        inflation_rate=0.025,
        # === Institutional Features ===
        use_institutional_glide_path=True,
        glide_path_philosophy=GlidePathPhilosophy.THROUGH,  # Vanguard style
        risk_tolerance=RiskToleranceLevel.MODERATE,
        # CAPE-based adjustment
        use_cape_adjustment=True,
        current_cape_ratio=32.0,  # Above historical average (elevated)
        # Risk metrics
        calculate_risk_metrics=True,
        run_stress_tests=True,
        # Annuity/Income floor
        annuity_strategy=AnnuityStrategy.INCOME_FLOOR,
        essential_expenses_ratio=0.6,
        target_floor_coverage=0.8,
        # Human capital consideration
        include_human_capital=True,
        human_capital_discount_rate=0.04,
    )


def print_results(result):
    """Print simulation results with institutional metrics."""
    print("\n" + "=" * 70)
    print("INSTITUTIONAL SIMULATION RESULTS")
    print("=" * 70)

    # Core metrics
    print("\n📊 CORE METRICS")
    print("-" * 40)
    print(f"  Success Rate:           {result.success_rate * 100:.1f}%")
    print(f"  Median Final Balance:   ${result.median_final_balance:,.0f}")
    print(f"  Mean Final Balance:     ${result.mean_final_balance:,.0f}")
    print(f"  10th Percentile:        ${result.percentile_10_balance:,.0f}")
    print(f"  90th Percentile:        ${result.percentile_90_balance:,.0f}")

    # Glide path info
    print("\n📉 GLIDE PATH")
    print("-" * 40)
    print(f"  Philosophy:             {result.glide_path_philosophy or 'N/A'}")
    print(
        f"  Equity at Retirement:   {result.equity_at_retirement * 100:.1f}%"
        if result.equity_at_retirement
        else "  Equity at Retirement:   N/A"
    )

    # Risk metrics (VaR/CVaR)
    print("\n⚠️  RISK METRICS (Value at Risk)")
    print("-" * 40)
    print(f"  VaR 95%:                ${result.var_95_amount:,.0f}")
    print(f"  VaR 99%:                ${result.var_99_amount:,.0f}")
    print(f"  CVaR 95% (Exp.Short.):  ${result.cvar_95_amount:,.0f}")
    print(f"  CVaR 99% (Exp.Short.):  ${result.cvar_99_amount:,.0f}")

    # Downside metrics
    print("\n📉 DOWNSIDE RISK")
    print("-" * 40)
    print(f"  Max Drawdown:           {result.max_drawdown * 100:.1f}%")
    print(f"  Sortino Ratio:          {result.sortino_ratio:.2f}")
    print(f"  Downside Deviation:     {result.downside_deviation * 100:.2f}%")

    # Risk score/grade
    print("\n🏆 OVERALL RISK ASSESSMENT")
    print("-" * 40)
    print(f"  Risk Score:             {result.risk_score:.1f}/100")
    print(f"  Risk Grade:             {result.risk_grade or 'N/A'}")

    # CAPE adjustment
    if result.cape_adjusted_withdrawal_rate:
        print("\n📈 CAPE ADJUSTMENT")
        print("-" * 40)
        print(f"  Adjusted Withdrawal:    {result.cape_adjusted_withdrawal_rate * 100:.2f}%")
        print(f"  Reason:                 {result.cape_adjustment_reason}")

    # Stress tests
    if result.stress_test_survival:
        print("\n🔥 STRESS TEST SURVIVAL RATES")
        print("-" * 40)
        for scenario_name, survival in result.stress_test_survival.items():
            print(f"  {scenario_name:25} {survival * 100:.1f}%")

    print("\n" + "=" * 70)


def main():
    print("Creating institutional scenario...")
    scenario = create_institutional_scenario()

    print("\nScenario Configuration:")
    print(f"  - Total Portfolio:  ${scenario.total_balance:,.0f}")
    print(f"  - Glide Path:       {scenario.glide_path_philosophy.value}")
    print(f"  - Risk Tolerance:   {scenario.risk_tolerance.value}")
    print(f"  - CAPE Ratio:       {scenario.current_cape_ratio}")
    print(f"  - Annuity Strategy: {scenario.annuity_strategy.value}")

    print("\nRunning simulation with institutional models (1000 iterations)...")
    print("(This may take a few seconds)")

    config = SimulationConfig(num_simulations=1000)
    simulator = Simulator(scenario, config)
    result = simulator.run()

    print_results(result)

    # Also test different glide path philosophies
    print("\n\n" + "=" * 70)
    print("GLIDE PATH COMPARISON (Quick 200 sim runs)")
    print("=" * 70)

    philosophies = [
        (GlidePathPhilosophy.TO, "BlackRock 'To' Target"),
        (GlidePathPhilosophy.THROUGH, "Vanguard 'Through' Target"),
        (GlidePathPhilosophy.RISING_EQUITY, "Kitces/Pfau Rising Equity"),
        (GlidePathPhilosophy.STATIC, "Static Allocation (No Glide)"),
    ]

    # Use a fresh scenario for comparison
    for philosophy, name in philosophies:
        test_scenario = create_institutional_scenario()
        test_scenario.glide_path_philosophy = philosophy
        if philosophy == GlidePathPhilosophy.STATIC:
            test_scenario.use_institutional_glide_path = False

        test_config = SimulationConfig(num_simulations=200)
        sim = Simulator(test_scenario, test_config)
        res = sim.run()
        print(f"\n{name}:")
        print(f"  Success Rate:       {res.success_rate * 100:.1f}%")
        print(f"  Median Balance:     ${res.median_final_balance:,.0f}")
        print(f"  Risk Score:         {res.risk_score:.1f}/100")
        if res.equity_at_retirement:
            print(f"  Equity at Retire:   {res.equity_at_retirement * 100:.1f}%")

    print("\n✅ Institutional simulation completed successfully!")


if __name__ == "__main__":
    main()
