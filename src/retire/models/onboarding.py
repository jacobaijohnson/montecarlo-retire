"""Onboarding wizard model and API for retirement planning."""

from datetime import date, datetime
from enum import Enum
from typing import Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, computed_field

from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.models.scenario import FilingStatus, ReturnModel, Scenario, WithdrawalStrategy


class OnboardingStep(str, Enum):
    """Steps in the onboarding wizard."""

    WELCOME = "welcome"
    PERSONAL_INFO = "personal_info"
    CURRENT_SAVINGS = "current_savings"
    INCOME_SOURCES = "income_sources"
    RETIREMENT_GOALS = "retirement_goals"
    RISK_ASSESSMENT = "risk_assessment"
    REVIEW = "review"
    COMPLETE = "complete"


class RiskTolerance(str, Enum):
    """Risk tolerance levels for investment strategy."""

    CONSERVATIVE = "conservative"
    MODERATE = "moderate"
    AGGRESSIVE = "aggressive"
    VERY_AGGRESSIVE = "very_aggressive"


class RiskOption(BaseModel):
    """A single option for a risk assessment question."""

    value: int = Field(description="Numeric value for scoring (1-5)")
    label: str = Field(description="Display label for the option")


class RiskQuestion(BaseModel):
    """A risk assessment question with multiple choice options."""

    id: str = Field(description="Unique identifier for the question")
    question: str = Field(description="The question text")
    options: list[RiskOption] = Field(description="Available answer options")


RISK_QUESTIONS: list[RiskQuestion] = [
    RiskQuestion(
        id="time_horizon",
        question="How many years until you plan to retire?",
        options=[
            RiskOption(value=1, label="Less than 5 years"),
            RiskOption(value=2, label="5-10 years"),
            RiskOption(value=3, label="10-20 years"),
            RiskOption(value=4, label="20-30 years"),
            RiskOption(value=5, label="More than 30 years"),
        ],
    ),
    RiskQuestion(
        id="market_drop_reaction",
        question="If your portfolio dropped 20% in a market downturn, what would you do?",
        options=[
            RiskOption(value=1, label="Sell everything to prevent further losses"),
            RiskOption(value=2, label="Sell some investments to reduce risk"),
            RiskOption(value=3, label="Hold steady and wait for recovery"),
            RiskOption(value=4, label="Buy more at the lower prices"),
            RiskOption(value=5, label="Significantly increase my investments"),
        ],
    ),
    RiskQuestion(
        id="income_stability",
        question="How stable is your current income?",
        options=[
            RiskOption(value=1, label="Very unstable - income varies significantly"),
            RiskOption(value=2, label="Somewhat unstable - occasional fluctuations"),
            RiskOption(value=3, label="Moderately stable - minor variations"),
            RiskOption(value=4, label="Stable - consistent income"),
            RiskOption(value=5, label="Very stable - guaranteed or multiple income sources"),
        ],
    ),
    RiskQuestion(
        id="emergency_fund",
        question="How many months of expenses do you have in emergency savings?",
        options=[
            RiskOption(value=1, label="Less than 1 month"),
            RiskOption(value=2, label="1-3 months"),
            RiskOption(value=3, label="3-6 months"),
            RiskOption(value=4, label="6-12 months"),
            RiskOption(value=5, label="More than 12 months"),
        ],
    ),
    RiskQuestion(
        id="investment_goal",
        question="What is your primary investment goal?",
        options=[
            RiskOption(value=1, label="Preserve capital - minimize any losses"),
            RiskOption(value=2, label="Generate income - steady returns with low risk"),
            RiskOption(value=3, label="Balanced growth - moderate risk for moderate returns"),
            RiskOption(value=4, label="Growth - higher risk for higher potential returns"),
            RiskOption(value=5, label="Aggressive growth - maximum returns, accept high volatility"),
        ],
    ),
]


class UserProfile(BaseModel):
    """User profile for onboarding and scenario generation."""

    # Identity
    id: str = Field(default_factory=lambda: str(uuid4()))

    # Onboarding progress
    current_step: OnboardingStep = OnboardingStep.WELCOME
    completed_steps: list[OnboardingStep] = Field(default_factory=list)

    # Timestamps
    onboarding_started: Optional[datetime] = None
    onboarding_completed: Optional[datetime] = None

    # Risk assessment
    risk_tolerance: Optional[RiskTolerance] = None
    risk_score: Optional[int] = Field(
        default=None, ge=1, le=100, description="Risk score from 1 (conservative) to 100 (aggressive)"
    )

    # Retirement goals
    primary_goal: Optional[Literal["comfortable_retirement", "early_retirement", "leave_legacy"]] = None
    target_retirement_age: Optional[int] = Field(default=None, ge=50, le=80)
    target_monthly_income: Optional[float] = Field(default=None, ge=0)

    # Experience and preferences
    investment_experience: Optional[Literal["beginner", "intermediate", "advanced"]] = None
    show_advanced_options: bool = Field(default=False)

    # Personal info collected during onboarding
    name: Optional[str] = None
    birth_date: Optional[date] = None
    state_of_residence: Optional[str] = Field(default=None, min_length=2, max_length=2)

    # Financial info collected during onboarding
    current_savings: Optional[float] = Field(default=None, ge=0)
    annual_income: Optional[float] = Field(default=None, ge=0)
    monthly_expenses: Optional[float] = Field(default=None, ge=0)
    has_spouse: bool = False
    spouse_name: Optional[str] = None
    spouse_birth_date: Optional[date] = None

    # Social Security
    estimated_ss_benefit: Optional[float] = Field(default=None, ge=0)
    spouse_estimated_ss_benefit: Optional[float] = Field(default=None, ge=0)

    def get_next_step(self) -> Optional[OnboardingStep]:
        """Get the next step in the onboarding process."""
        step_order = list(OnboardingStep)
        current_index = step_order.index(self.current_step)

        if current_index < len(step_order) - 1:
            return step_order[current_index + 1]
        return None

    def is_complete(self) -> bool:
        """Check if onboarding is complete."""
        return self.current_step == OnboardingStep.COMPLETE

    @computed_field
    @property
    def progress_percentage(self) -> float:
        """Calculate the progress percentage through onboarding."""
        step_order = list(OnboardingStep)
        total_steps = len(step_order) - 1  # Exclude COMPLETE from count
        current_index = step_order.index(self.current_step)
        return (current_index / total_steps) * 100 if total_steps > 0 else 0.0


def calculate_risk_score(answers: dict[str, int]) -> tuple[int, RiskTolerance]:
    """
    Calculate risk score and tolerance from questionnaire answers.

    Args:
        answers: Dictionary mapping question IDs to selected option values (1-5)

    Returns:
        Tuple of (risk_score 1-100, RiskTolerance enum)
    """
    if not answers:
        return (50, RiskTolerance.MODERATE)

    # Calculate raw score (sum of all answers)
    question_ids = [q.id for q in RISK_QUESTIONS]
    total_score = 0
    answered_count = 0

    for question_id in question_ids:
        if question_id in answers:
            total_score += answers[question_id]
            answered_count += 1

    if answered_count == 0:
        return (50, RiskTolerance.MODERATE)

    # Normalize to 1-100 scale
    # Each question has values 1-5, so max possible = 5 * num_questions
    max_possible = 5 * answered_count
    min_possible = 1 * answered_count

    # Scale from 1-100
    normalized_score = int(
        ((total_score - min_possible) / (max_possible - min_possible)) * 99 + 1
    )
    normalized_score = max(1, min(100, normalized_score))

    # Determine risk tolerance category
    if normalized_score <= 25:
        tolerance = RiskTolerance.CONSERVATIVE
    elif normalized_score <= 50:
        tolerance = RiskTolerance.MODERATE
    elif normalized_score <= 75:
        tolerance = RiskTolerance.AGGRESSIVE
    else:
        tolerance = RiskTolerance.VERY_AGGRESSIVE

    return (normalized_score, tolerance)


class OnboardingWizard:
    """Manages the onboarding wizard flow and scenario generation."""

    def start_onboarding(self) -> UserProfile:
        """
        Start a new onboarding session.

        Returns:
            A new UserProfile with onboarding initialized
        """
        return UserProfile(
            current_step=OnboardingStep.WELCOME,
            completed_steps=[],
            onboarding_started=datetime.now(),
        )

    def complete_step(
        self,
        profile: UserProfile,
        step: OnboardingStep,
        data: dict,
    ) -> UserProfile:
        """
        Complete a step in the onboarding process and advance to the next.

        Args:
            profile: The current user profile
            step: The step being completed
            data: Data collected during this step

        Returns:
            Updated UserProfile with step completed and data applied
        """
        if step != profile.current_step:
            raise ValueError(
                f"Cannot complete step {step.value}. Current step is {profile.current_step.value}"
            )

        # Apply step-specific data to profile
        if step == OnboardingStep.PERSONAL_INFO:
            if "name" in data:
                profile.name = data["name"]
            if "birth_date" in data:
                profile.birth_date = data["birth_date"]
            if "state_of_residence" in data:
                profile.state_of_residence = data["state_of_residence"]
            if "has_spouse" in data:
                profile.has_spouse = data["has_spouse"]
            if "spouse_name" in data:
                profile.spouse_name = data["spouse_name"]
            if "spouse_birth_date" in data:
                profile.spouse_birth_date = data["spouse_birth_date"]

        elif step == OnboardingStep.CURRENT_SAVINGS:
            if "current_savings" in data:
                profile.current_savings = data["current_savings"]
            if "annual_income" in data:
                profile.annual_income = data["annual_income"]
            if "monthly_expenses" in data:
                profile.monthly_expenses = data["monthly_expenses"]

        elif step == OnboardingStep.INCOME_SOURCES:
            if "estimated_ss_benefit" in data:
                profile.estimated_ss_benefit = data["estimated_ss_benefit"]
            if "spouse_estimated_ss_benefit" in data:
                profile.spouse_estimated_ss_benefit = data["spouse_estimated_ss_benefit"]

        elif step == OnboardingStep.RETIREMENT_GOALS:
            if "primary_goal" in data:
                profile.primary_goal = data["primary_goal"]
            if "target_retirement_age" in data:
                profile.target_retirement_age = data["target_retirement_age"]
            if "target_monthly_income" in data:
                profile.target_monthly_income = data["target_monthly_income"]

        elif step == OnboardingStep.RISK_ASSESSMENT:
            if "answers" in data:
                score, tolerance = self.calculate_risk_profile(data["answers"])
                profile.risk_score = score
                profile.risk_tolerance = tolerance
            if "investment_experience" in data:
                profile.investment_experience = data["investment_experience"]
            if "show_advanced_options" in data:
                profile.show_advanced_options = data["show_advanced_options"]

        elif step == OnboardingStep.REVIEW:
            # Review step - no data changes, just confirmation
            pass

        # Mark step as completed
        if step not in profile.completed_steps:
            profile.completed_steps.append(step)

        # Advance to next step
        next_step = profile.get_next_step()
        if next_step:
            profile.current_step = next_step
        else:
            profile.current_step = OnboardingStep.COMPLETE
            profile.onboarding_completed = datetime.now()

        return profile

    def calculate_risk_profile(self, answers: dict[str, int]) -> tuple[int, RiskTolerance]:
        """
        Calculate risk profile from questionnaire answers.

        Args:
            answers: Dictionary mapping question IDs to selected option values

        Returns:
            Tuple of (risk_score, RiskTolerance)
        """
        return calculate_risk_score(answers)

    def generate_default_scenario(self, profile: UserProfile) -> Scenario:
        """
        Generate a default retirement scenario based on the user profile.

        Args:
            profile: Completed user profile from onboarding

        Returns:
            A Scenario with sensible defaults based on profile data
        """
        # Calculate current age from birth date
        today = date.today()
        if profile.birth_date:
            age = today.year - profile.birth_date.year
            if (today.month, today.day) < (profile.birth_date.month, profile.birth_date.day):
                age -= 1
        else:
            age = 40  # Default assumption

        # Determine retirement age
        retirement_age = profile.target_retirement_age or 65

        # Adjust life expectancy based on risk profile
        life_expectancy = 95
        if profile.primary_goal == "leave_legacy":
            life_expectancy = 100

        # Create primary person
        primary = Person(
            name=profile.name or "Primary",
            birth_date=profile.birth_date or date(today.year - 40, 1, 1),
            retirement_age=retirement_age,
            life_expectancy=life_expectancy,
            ss_claiming_age=min(max(retirement_age, 62), 70),
            estimated_ss_benefit=profile.estimated_ss_benefit,
            state_of_residence=profile.state_of_residence or "CA",
        )

        # Create spouse if applicable
        spouse = None
        if profile.has_spouse and profile.spouse_name:
            spouse = Person(
                name=profile.spouse_name,
                birth_date=profile.spouse_birth_date or date(today.year - 38, 1, 1),
                retirement_age=retirement_age,
                life_expectancy=life_expectancy,
                ss_claiming_age=min(max(retirement_age, 62), 70),
                estimated_ss_benefit=profile.spouse_estimated_ss_benefit,
                state_of_residence=profile.state_of_residence or "CA",
            )

        # Create accounts based on current savings
        accounts = []
        current_savings = profile.current_savings or 100000

        # Allocate savings across account types based on risk profile
        if profile.risk_tolerance == RiskTolerance.CONSERVATIVE:
            # More in stable, tax-advantaged accounts
            pretax_pct = 0.50
            roth_pct = 0.30
            taxable_pct = 0.20
        elif profile.risk_tolerance == RiskTolerance.MODERATE:
            pretax_pct = 0.45
            roth_pct = 0.30
            taxable_pct = 0.25
        elif profile.risk_tolerance == RiskTolerance.AGGRESSIVE:
            pretax_pct = 0.40
            roth_pct = 0.30
            taxable_pct = 0.30
        else:  # VERY_AGGRESSIVE
            pretax_pct = 0.35
            roth_pct = 0.25
            taxable_pct = 0.40

        # 401(k) / Traditional IRA
        accounts.append(
            Account(
                name="401(k)",
                account_type=AccountType.TRADITIONAL_401K,
                balance=current_savings * pretax_pct,
                owner="primary",
            )
        )

        # Roth IRA
        accounts.append(
            Account(
                name="Roth IRA",
                account_type=AccountType.ROTH_IRA,
                balance=current_savings * roth_pct,
                owner="primary",
            )
        )

        # Taxable brokerage
        accounts.append(
            Account(
                name="Brokerage Account",
                account_type=AccountType.TAXABLE_BROKERAGE,
                balance=current_savings * taxable_pct,
                owner="primary",
            )
        )

        # Add spouse accounts if applicable
        if spouse and profile.has_spouse:
            spouse_savings = current_savings * 0.5  # Assume 50% additional
            accounts.append(
                Account(
                    name="Spouse 401(k)",
                    account_type=AccountType.TRADITIONAL_401K,
                    balance=spouse_savings * pretax_pct,
                    owner="spouse",
                )
            )
            accounts.append(
                Account(
                    name="Spouse Roth IRA",
                    account_type=AccountType.ROTH_IRA,
                    balance=spouse_savings * roth_pct,
                    owner="spouse",
                )
            )

        # Determine annual expenses
        if profile.target_monthly_income:
            annual_expenses = profile.target_monthly_income * 12
        elif profile.monthly_expenses:
            annual_expenses = profile.monthly_expenses * 12
        else:
            annual_expenses = 80000  # Default

        # Determine withdrawal rate based on risk tolerance and goals
        if profile.primary_goal == "early_retirement":
            withdrawal_rate = 0.035  # More conservative for longer retirement
        elif profile.primary_goal == "leave_legacy":
            withdrawal_rate = 0.03  # Very conservative to preserve wealth
        else:
            withdrawal_rate = 0.04  # Standard for comfortable retirement

        # Determine expected return and std dev based on risk tolerance
        if profile.risk_tolerance == RiskTolerance.CONSERVATIVE:
            expected_return = 0.05
            return_std_dev = 0.08
        elif profile.risk_tolerance == RiskTolerance.MODERATE:
            expected_return = 0.07
            return_std_dev = 0.12
        elif profile.risk_tolerance == RiskTolerance.AGGRESSIVE:
            expected_return = 0.08
            return_std_dev = 0.16
        else:  # VERY_AGGRESSIVE
            expected_return = 0.09
            return_std_dev = 0.20

        # Generate scenario name based on goal
        goal_names = {
            "comfortable_retirement": "Comfortable Retirement Plan",
            "early_retirement": "Early Retirement Plan",
            "leave_legacy": "Legacy Building Plan",
        }
        scenario_name = goal_names.get(profile.primary_goal or "", "My Retirement Plan")

        # Create the scenario
        scenario = Scenario(
            id=str(uuid4()),
            name=scenario_name,
            description=f"Generated from onboarding wizard on {today.isoformat()}",
            created_at=datetime.now(),
            updated_at=datetime.now(),
            primary=primary,
            spouse=spouse,
            accounts=accounts,
            return_model=ReturnModel.MONTE_CARLO,
            expected_return=expected_return,
            return_std_dev=return_std_dev,
            inflation_rate=0.03,
            withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
            withdrawal_rate=withdrawal_rate,
            annual_expenses=annual_expenses,
            filing_status=FilingStatus.MARRIED_FILING_JOINTLY if spouse else FilingStatus.SINGLE,
            include_state_tax=True,
            roth_conversion_strategy=profile.investment_experience == "advanced",
            roth_conversion_limit=50000 if profile.investment_experience == "advanced" else 0,
        )

        return scenario
