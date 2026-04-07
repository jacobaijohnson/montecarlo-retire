"""
Financial Service Provider Models and Instructions Database.

This module provides:
- Provider enum for all supported financial service providers
- ProviderConfig with metadata about each provider
- ProviderInstruction with step-by-step guidance for common actions
- ProviderInstructionsDB to look up provider-specific instructions
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING


class ProviderCategory(str, Enum):
    """Category of financial service provider."""

    WORKPLACE_RETIREMENT = "workplace_retirement"  # 401k, 403b, 457b
    INDIVIDUAL_RETIREMENT = "individual_retirement"  # IRA, Roth IRA
    BROKERAGE = "brokerage"  # Taxable accounts
    HSA = "hsa"  # Health Savings Accounts


class Provider(str, Enum):
    """Supported financial service providers."""

    # === Workplace Retirement (401k/403b/457b) ===
    FIDELITY_NETBENEFITS = "fidelity_netbenefits"
    VANGUARD_INSTITUTIONAL = "vanguard_institutional"
    EMPOWER = "empower"
    T_ROWE_PRICE = "t_rowe_price"
    PRINCIPAL = "principal"
    TIAA = "tiaa"
    JOHN_HANCOCK = "john_hancock"
    PRUDENTIAL = "prudential"
    SCHWAB_WORKPLACE = "schwab_workplace"
    ADP = "adp"
    MERRILL_LYNCH = "merrill_lynch"

    # === Individual Retirement & Brokerage ===
    FIDELITY = "fidelity"
    VANGUARD = "vanguard"
    SCHWAB = "schwab"
    ETRADE = "etrade"
    ROBINHOOD = "robinhood"
    M1_FINANCE = "m1_finance"
    BETTERMENT = "betterment"
    WEALTHFRONT = "wealthfront"
    INTERACTIVE_BROKERS = "interactive_brokers"

    # === HSA Providers ===
    FIDELITY_HSA = "fidelity_hsa"
    HEALTHEQUITY = "healthequity"
    OPTUM_BANK = "optum_bank"
    HSA_BANK = "hsa_bank"
    LIVELY = "lively"

    # === Generic ===
    OTHER = "other"


@dataclass
class ProviderConfig:
    """Configuration and metadata for a financial provider."""

    provider: Provider
    display_name: str
    categories: list[ProviderCategory]
    website_url: str
    login_url: str | None = None
    description: str | None = None
    supports_mega_backdoor: bool = False  # For workplace 401k
    supports_in_plan_conversion: bool = False  # For workplace 401k
    supports_auto_invest: bool = True
    notes: str | None = None


# Provider configurations database
PROVIDER_CONFIGS: dict[Provider, ProviderConfig] = {
    # === Workplace Retirement Providers ===
    Provider.FIDELITY_NETBENEFITS: ProviderConfig(
        provider=Provider.FIDELITY_NETBENEFITS,
        display_name="Fidelity NetBenefits",
        categories=[ProviderCategory.WORKPLACE_RETIREMENT],
        website_url="https://www.netbenefits.com",
        login_url="https://nb.fidelity.com/public/nb/default/home",
        description="Fidelity's employer-sponsored retirement platform",
        supports_mega_backdoor=True,  # Plan dependent
        supports_in_plan_conversion=True,
    ),
    Provider.VANGUARD_INSTITUTIONAL: ProviderConfig(
        provider=Provider.VANGUARD_INSTITUTIONAL,
        display_name="Vanguard (Workplace)",
        categories=[ProviderCategory.WORKPLACE_RETIREMENT],
        website_url="https://retirementplans.vanguard.com",
        login_url="https://ownyourfuture.vanguard.com",
        description="Vanguard's employer-sponsored retirement platform",
    ),
    Provider.EMPOWER: ProviderConfig(
        provider=Provider.EMPOWER,
        display_name="Empower",
        categories=[ProviderCategory.WORKPLACE_RETIREMENT],
        website_url="https://www.empower.com",
        login_url="https://participant.empower-retirement.com",
        description="Formerly Great-West Financial",
    ),
    Provider.T_ROWE_PRICE: ProviderConfig(
        provider=Provider.T_ROWE_PRICE,
        display_name="T. Rowe Price",
        categories=[ProviderCategory.WORKPLACE_RETIREMENT],
        website_url="https://www.troweprice.com",
        login_url="https://www.troweprice.com/usis/login",
    ),
    Provider.PRINCIPAL: ProviderConfig(
        provider=Provider.PRINCIPAL,
        display_name="Principal",
        categories=[ProviderCategory.WORKPLACE_RETIREMENT],
        website_url="https://www.principal.com",
        login_url="https://secure05.principal.com/public/welcome",
    ),
    Provider.TIAA: ProviderConfig(
        provider=Provider.TIAA,
        display_name="TIAA",
        categories=[ProviderCategory.WORKPLACE_RETIREMENT],
        website_url="https://www.tiaa.org",
        login_url="https://www.tiaa.org/public/authentication/login",
        description="Common for 403(b) plans in education/nonprofit",
    ),
    Provider.JOHN_HANCOCK: ProviderConfig(
        provider=Provider.JOHN_HANCOCK,
        display_name="John Hancock",
        categories=[ProviderCategory.WORKPLACE_RETIREMENT],
        website_url="https://www.johnhancock.com",
        login_url="https://myplan.johnhancock.com",
    ),
    Provider.PRUDENTIAL: ProviderConfig(
        provider=Provider.PRUDENTIAL,
        display_name="Prudential",
        categories=[ProviderCategory.WORKPLACE_RETIREMENT],
        website_url="https://www.prudential.com",
        login_url="https://www.prudential.com/login",
    ),
    Provider.SCHWAB_WORKPLACE: ProviderConfig(
        provider=Provider.SCHWAB_WORKPLACE,
        display_name="Schwab (Workplace)",
        categories=[ProviderCategory.WORKPLACE_RETIREMENT],
        website_url="https://www.schwab.com",
        login_url="https://workplace.schwab.com",
    ),
    Provider.ADP: ProviderConfig(
        provider=Provider.ADP,
        display_name="ADP Retirement Services",
        categories=[ProviderCategory.WORKPLACE_RETIREMENT],
        website_url="https://www.adp.com",
        login_url="https://my.adp.com",
        description="Integrated with ADP payroll",
    ),
    Provider.MERRILL_LYNCH: ProviderConfig(
        provider=Provider.MERRILL_LYNCH,
        display_name="Merrill Lynch",
        categories=[ProviderCategory.WORKPLACE_RETIREMENT],
        website_url="https://www.benefits.ml.com",
        login_url="https://www.benefits.ml.com",
    ),
    # === Individual Retirement & Brokerage ===
    Provider.FIDELITY: ProviderConfig(
        provider=Provider.FIDELITY,
        display_name="Fidelity",
        categories=[
            ProviderCategory.INDIVIDUAL_RETIREMENT,
            ProviderCategory.BROKERAGE,
        ],
        website_url="https://www.fidelity.com",
        login_url="https://www.fidelity.com/customer-service/login",
        supports_auto_invest=True,
    ),
    Provider.VANGUARD: ProviderConfig(
        provider=Provider.VANGUARD,
        display_name="Vanguard",
        categories=[
            ProviderCategory.INDIVIDUAL_RETIREMENT,
            ProviderCategory.BROKERAGE,
        ],
        website_url="https://www.vanguard.com",
        login_url="https://investor.vanguard.com/client-login",
        supports_auto_invest=True,
    ),
    Provider.SCHWAB: ProviderConfig(
        provider=Provider.SCHWAB,
        display_name="Charles Schwab",
        categories=[
            ProviderCategory.INDIVIDUAL_RETIREMENT,
            ProviderCategory.BROKERAGE,
        ],
        website_url="https://www.schwab.com",
        login_url="https://www.schwab.com/public/schwab/nn/login",
        description="Merged with TD Ameritrade",
        supports_auto_invest=True,
    ),
    Provider.ETRADE: ProviderConfig(
        provider=Provider.ETRADE,
        display_name="E*TRADE",
        categories=[
            ProviderCategory.INDIVIDUAL_RETIREMENT,
            ProviderCategory.BROKERAGE,
        ],
        website_url="https://www.etrade.com",
        login_url="https://us.etrade.com/e/t/home",
        description="Now part of Morgan Stanley",
    ),
    Provider.ROBINHOOD: ProviderConfig(
        provider=Provider.ROBINHOOD,
        display_name="Robinhood",
        categories=[
            ProviderCategory.INDIVIDUAL_RETIREMENT,
            ProviderCategory.BROKERAGE,
        ],
        website_url="https://www.robinhood.com",
        login_url="https://robinhood.com/login",
        supports_auto_invest=True,
        notes="Now offers IRA with 1% match",
    ),
    Provider.M1_FINANCE: ProviderConfig(
        provider=Provider.M1_FINANCE,
        display_name="M1 Finance",
        categories=[
            ProviderCategory.INDIVIDUAL_RETIREMENT,
            ProviderCategory.BROKERAGE,
        ],
        website_url="https://www.m1.com",
        login_url="https://dashboard.m1.com/login",
        description="Pie-based investing",
        supports_auto_invest=True,
    ),
    Provider.BETTERMENT: ProviderConfig(
        provider=Provider.BETTERMENT,
        display_name="Betterment",
        categories=[
            ProviderCategory.INDIVIDUAL_RETIREMENT,
            ProviderCategory.BROKERAGE,
        ],
        website_url="https://www.betterment.com",
        login_url="https://www.betterment.com/login",
        description="Robo-advisor with auto-rebalancing",
        supports_auto_invest=True,
    ),
    Provider.WEALTHFRONT: ProviderConfig(
        provider=Provider.WEALTHFRONT,
        display_name="Wealthfront",
        categories=[
            ProviderCategory.INDIVIDUAL_RETIREMENT,
            ProviderCategory.BROKERAGE,
        ],
        website_url="https://www.wealthfront.com",
        login_url="https://www.wealthfront.com/login",
        description="Robo-advisor with tax-loss harvesting",
        supports_auto_invest=True,
    ),
    Provider.INTERACTIVE_BROKERS: ProviderConfig(
        provider=Provider.INTERACTIVE_BROKERS,
        display_name="Interactive Brokers",
        categories=[
            ProviderCategory.INDIVIDUAL_RETIREMENT,
            ProviderCategory.BROKERAGE,
        ],
        website_url="https://www.interactivebrokers.com",
        login_url="https://www.interactivebrokers.com/sso/Login",
        description="Professional-grade trading platform",
    ),
    # === HSA Providers ===
    Provider.FIDELITY_HSA: ProviderConfig(
        provider=Provider.FIDELITY_HSA,
        display_name="Fidelity HSA",
        categories=[ProviderCategory.HSA],
        website_url="https://www.fidelity.com/go/hsa/overview",
        login_url="https://www.fidelity.com/customer-service/login",
        description="No fees, great investment options",
        supports_auto_invest=True,
    ),
    Provider.HEALTHEQUITY: ProviderConfig(
        provider=Provider.HEALTHEQUITY,
        display_name="HealthEquity",
        categories=[ProviderCategory.HSA],
        website_url="https://www.healthequity.com",
        login_url="https://my.healthequity.com",
        description="Largest HSA administrator",
        supports_auto_invest=True,
        notes="Requires minimum cash balance before investing",
    ),
    Provider.OPTUM_BANK: ProviderConfig(
        provider=Provider.OPTUM_BANK,
        display_name="Optum Bank",
        categories=[ProviderCategory.HSA],
        website_url="https://www.optumbank.com",
        login_url="https://www.optumbank.com/signon.html",
        description="UnitedHealth Group owned",
    ),
    Provider.HSA_BANK: ProviderConfig(
        provider=Provider.HSA_BANK,
        display_name="HSA Bank",
        categories=[ProviderCategory.HSA],
        website_url="https://www.hsabank.com",
        login_url="https://www.hsabank.com/signin",
        description="Webster Bank owned",
    ),
    Provider.LIVELY: ProviderConfig(
        provider=Provider.LIVELY,
        display_name="Lively",
        categories=[ProviderCategory.HSA],
        website_url="https://livelyme.com",
        login_url="https://app.livelyme.com/login",
        description="Modern, low-fee HSA with Schwab integration",
        supports_auto_invest=True,
    ),
    # === Generic ===
    Provider.OTHER: ProviderConfig(
        provider=Provider.OTHER,
        display_name="Other Provider",
        categories=[
            ProviderCategory.WORKPLACE_RETIREMENT,
            ProviderCategory.INDIVIDUAL_RETIREMENT,
            ProviderCategory.BROKERAGE,
            ProviderCategory.HSA,
        ],
        website_url="",
        description="Generic instructions for unlisted providers",
    ),
}


class ActionType(str, Enum):
    """Types of actions users can take at their provider."""

    CHANGE_CONTRIBUTION_RATE = "change_contribution_rate"
    CHANGE_CONTRIBUTION_TYPE = "change_contribution_type"  # Traditional vs Roth
    SETUP_AUTO_INVEST = "setup_auto_invest"
    REBALANCE_PORTFOLIO = "rebalance_portfolio"
    ENABLE_MEGA_BACKDOOR = "enable_mega_backdoor"
    CHANGE_BENEFICIARY = "change_beneficiary"
    ROLLOVER_REQUEST = "rollover_request"
    ROTH_CONVERSION = "roth_conversion"
    SET_INVESTMENT_THRESHOLD = "set_investment_threshold"  # HSA specific
    ENABLE_AUTO_REBALANCE = "enable_auto_rebalance"


@dataclass
class ProviderInstruction:
    """Step-by-step instructions for an action at a specific provider."""

    provider: Provider
    action: ActionType
    steps: list[str]
    direct_url: str | None = None  # Deep link if available
    ui_location: str | None = None  # Where to find in the UI
    notes: str | None = None  # Provider-specific caveats
    last_verified: str | None = None  # When instructions were last verified


# Provider instructions database
PROVIDER_INSTRUCTIONS: dict[tuple[Provider, ActionType], ProviderInstruction] = {
    # FIDELITY NETBENEFITS (Workplace 401k)
    (Provider.FIDELITY_NETBENEFITS, ActionType.CHANGE_CONTRIBUTION_RATE): ProviderInstruction(
        provider=Provider.FIDELITY_NETBENEFITS,
        action=ActionType.CHANGE_CONTRIBUTION_RATE,
        steps=[
            "Go to netbenefits.com and log in",
            'Click "Contributions" in the left menu',
            'Select "Change Contribution Amount"',
            "Enter your desired contribution percentage for each type:",
            "  - Before-Tax (Traditional): Enter percentage",
            "  - Roth: Enter percentage",
            "  - After-Tax (if available): Enter percentage",
            'Click "Submit" to save changes',
            "Changes typically take effect next pay period",
        ],
        direct_url="https://nb.fidelity.com/public/nb/default/home",
        ui_location="Contributions → Change Contribution Amount",
        notes="Some employers limit changes to once per pay period",
        last_verified="2024-12",
    ),
    (Provider.FIDELITY_NETBENEFITS, ActionType.CHANGE_CONTRIBUTION_TYPE): ProviderInstruction(
        provider=Provider.FIDELITY_NETBENEFITS,
        action=ActionType.CHANGE_CONTRIBUTION_TYPE,
        steps=[
            "Go to netbenefits.com and log in",
            'Click "Contributions" in the left menu',
            'Select "Change Contribution Amount"',
            "Adjust the split between Traditional and Roth:",
            "  - Reduce one type to 0%",
            "  - Increase the other type",
            'Click "Submit"',
        ],
        ui_location="Contributions → Change Contribution Amount",
    ),
    (Provider.FIDELITY_NETBENEFITS, ActionType.ENABLE_MEGA_BACKDOOR): ProviderInstruction(
        provider=Provider.FIDELITY_NETBENEFITS,
        action=ActionType.ENABLE_MEGA_BACKDOOR,
        steps=[
            "First, verify your plan allows after-tax contributions",
            "Go to netbenefits.com and log in",
            'Click "Contributions" in the left menu',
            'Look for "After-Tax" contribution option',
            "Enter your after-tax contribution percentage",
            'If available, enable "Auto-Convert to Roth" for in-plan conversion',
            'Click "Submit"',
        ],
        ui_location="Contributions → After-Tax section",
        notes="Not all plans support this. Check with HR if option is not visible.",
    ),
    (Provider.FIDELITY_NETBENEFITS, ActionType.REBALANCE_PORTFOLIO): ProviderInstruction(
        provider=Provider.FIDELITY_NETBENEFITS,
        action=ActionType.REBALANCE_PORTFOLIO,
        steps=[
            "Go to netbenefits.com and log in",
            'Click "Investments" in the left menu',
            'Select "Change Investments"',
            'Choose "Exchange" to change current allocation',
            "OR choose \"Change Future Investments\" for new contributions",
            "Select your target fund allocation",
            'Click "Submit"',
        ],
        ui_location="Investments → Change Investments",
    ),
    # VANGUARD INSTITUTIONAL (Workplace 401k)
    (Provider.VANGUARD_INSTITUTIONAL, ActionType.CHANGE_CONTRIBUTION_RATE): ProviderInstruction(
        provider=Provider.VANGUARD_INSTITUTIONAL,
        action=ActionType.CHANGE_CONTRIBUTION_RATE,
        steps=[
            "Go to retirementplans.vanguard.com and log in",
            'Click "Manage my money" in the top menu',
            'Select "Contribution amount"',
            "Enter your new contribution rate as a percentage",
            "Select Traditional, Roth, or both",
            'Click "Continue" then "Submit"',
        ],
        direct_url="https://retirementplans.vanguard.com",
        ui_location="Manage my money → Contribution amount",
    ),
    (Provider.VANGUARD_INSTITUTIONAL, ActionType.REBALANCE_PORTFOLIO): ProviderInstruction(
        provider=Provider.VANGUARD_INSTITUTIONAL,
        action=ActionType.REBALANCE_PORTFOLIO,
        steps=[
            "Go to retirementplans.vanguard.com and log in",
            'Click "Manage my money"',
            'Select "Change investments"',
            'Choose "Exchange" to rebalance current holdings',
            'Or choose "Change future investments" for new contributions',
            "Enter target percentages for each fund",
            'Click "Submit"',
        ],
        ui_location="Manage my money → Change investments",
    ),
    # EMPOWER (Workplace 401k)
    (Provider.EMPOWER, ActionType.CHANGE_CONTRIBUTION_RATE): ProviderInstruction(
        provider=Provider.EMPOWER,
        action=ActionType.CHANGE_CONTRIBUTION_RATE,
        steps=[
            "Go to empower.com and log in",
            'Click "My Account" tab',
            'Select "Contributions" from the dropdown',
            'Click "Change Contribution Rate"',
            "Enter your new percentage",
            "Select Pre-tax or Roth (or split)",
            'Click "Submit"',
        ],
        direct_url="https://participant.empower-retirement.com",
        ui_location="My Account → Contributions",
    ),
    # T. ROWE PRICE (Workplace 401k)
    (Provider.T_ROWE_PRICE, ActionType.CHANGE_CONTRIBUTION_RATE): ProviderInstruction(
        provider=Provider.T_ROWE_PRICE,
        action=ActionType.CHANGE_CONTRIBUTION_RATE,
        steps=[
            "Go to troweprice.com and log in to your retirement account",
            'Click "Contributions" in the main menu',
            'Select "Change Contribution Rate"',
            "Enter your desired contribution percentage",
            "Allocate between Pre-Tax and Roth if desired",
            'Click "Continue" and confirm',
        ],
        direct_url="https://www.troweprice.com/usis/login",
        ui_location="Contributions menu",
    ),
    # TIAA (403b)
    (Provider.TIAA, ActionType.CHANGE_CONTRIBUTION_RATE): ProviderInstruction(
        provider=Provider.TIAA,
        action=ActionType.CHANGE_CONTRIBUTION_RATE,
        steps=[
            "Go to tiaa.org and log in",
            'Click "Manage My Money" tab',
            'Select "Contributions"',
            'Click "Change Contribution Amount"',
            "Enter new contribution amount or percentage",
            "Select contribution type (Before-tax, Roth, After-tax)",
            'Click "Submit"',
        ],
        direct_url="https://www.tiaa.org/public/authentication/login",
        ui_location="Manage My Money → Contributions",
        notes="May require separate changes for TIAA Traditional vs CREF accounts",
    ),
    # FIDELITY (Individual IRA/Brokerage)
    (Provider.FIDELITY, ActionType.SETUP_AUTO_INVEST): ProviderInstruction(
        provider=Provider.FIDELITY,
        action=ActionType.SETUP_AUTO_INVEST,
        steps=[
            "Go to fidelity.com and log in",
            'Click "Accounts & Trade" → "Account Features"',
            'Select "Automatic Investments"',
            'Click "Set Up Automatic Investments"',
            "Choose your account (IRA, Brokerage, etc.)",
            "Select the fund(s) to invest in",
            "Set the amount and frequency (weekly, biweekly, monthly)",
            "Link your bank account for transfers",
            "Review and confirm",
        ],
        direct_url="https://www.fidelity.com/customer-service/how-to-automatic-investments",
        ui_location="Accounts & Trade → Account Features → Automatic Investments",
    ),
    (Provider.FIDELITY, ActionType.ROTH_CONVERSION): ProviderInstruction(
        provider=Provider.FIDELITY,
        action=ActionType.ROTH_CONVERSION,
        steps=[
            "Go to fidelity.com and log in",
            "Navigate to your Traditional IRA",
            'Click "Transfer" or "Move Money"',
            'Select "Convert to Roth IRA"',
            "Enter the amount to convert",
            "Choose tax withholding preference (recommend 0% - pay taxes separately)",
            "Review tax implications shown",
            'Click "Submit Conversion"',
        ],
        ui_location="Traditional IRA → Transfer → Convert to Roth",
        notes="Conversions are taxable. Consider doing in lower income years.",
    ),
    (Provider.FIDELITY, ActionType.REBALANCE_PORTFOLIO): ProviderInstruction(
        provider=Provider.FIDELITY,
        action=ActionType.REBALANCE_PORTFOLIO,
        steps=[
            "Go to fidelity.com and log in",
            "Navigate to your account",
            'Click "Trade" button',
            "Sell positions that are overweight",
            "Buy positions that are underweight",
            "Alternative: Use the \"Rebalance\" tool in Analysis & Tools",
        ],
        ui_location="Account → Trade",
    ),
    # VANGUARD (Individual IRA/Brokerage)
    (Provider.VANGUARD, ActionType.SETUP_AUTO_INVEST): ProviderInstruction(
        provider=Provider.VANGUARD,
        action=ActionType.SETUP_AUTO_INVEST,
        steps=[
            "Go to vanguard.com and log in",
            'Click "Transact" in the top menu',
            'Select "Automatic investment"',
            'Click "Set up automatic investments"',
            "Choose your account",
            "Select the fund(s) and amounts",
            "Set the schedule (1st, 15th, or both)",
            "Link your bank account",
            'Click "Submit"',
        ],
        direct_url="https://investor.vanguard.com/client-login",
        ui_location="Transact → Automatic investment",
    ),
    (Provider.VANGUARD, ActionType.ROTH_CONVERSION): ProviderInstruction(
        provider=Provider.VANGUARD,
        action=ActionType.ROTH_CONVERSION,
        steps=[
            "Go to vanguard.com and log in",
            "Navigate to your Traditional IRA",
            'Click "Convert to Roth IRA"',
            "If you don't have a Roth IRA, you'll open one during conversion",
            "Select the amount to convert",
            "Choose holdings to convert or convert cash",
            "Select tax withholding (recommend paying separately)",
            "Review and submit",
        ],
        ui_location="Traditional IRA → Convert to Roth IRA",
    ),
    # SCHWAB (Individual IRA/Brokerage)
    (Provider.SCHWAB, ActionType.SETUP_AUTO_INVEST): ProviderInstruction(
        provider=Provider.SCHWAB,
        action=ActionType.SETUP_AUTO_INVEST,
        steps=[
            "Go to schwab.com and log in",
            'Click "Service" in the top menu',
            'Select "Automatic Investment Program"',
            'Click "Set Up New AIP"',
            "Choose your account",
            "Select investments and amounts",
            "Set frequency (weekly, biweekly, monthly)",
            "Set up bank link if needed",
            "Review and confirm",
        ],
        direct_url="https://www.schwab.com/public/schwab/nn/login",
        ui_location="Service → Automatic Investment Program",
    ),
    (Provider.SCHWAB, ActionType.ROTH_CONVERSION): ProviderInstruction(
        provider=Provider.SCHWAB,
        action=ActionType.ROTH_CONVERSION,
        steps=[
            "Go to schwab.com and log in",
            "Navigate to your Traditional IRA",
            'Click "Transfers & Payments"',
            'Select "Roth Conversion"',
            "Enter the conversion amount",
            "Choose whether to withhold taxes (recommend no)",
            "Review and submit",
        ],
        ui_location="Transfers & Payments → Roth Conversion",
    ),
    # HSA - HEALTHEQUITY
    (Provider.HEALTHEQUITY, ActionType.SET_INVESTMENT_THRESHOLD): ProviderInstruction(
        provider=Provider.HEALTHEQUITY,
        action=ActionType.SET_INVESTMENT_THRESHOLD,
        steps=[
            "Go to my.healthequity.com and log in",
            'Click "Investments" in the main menu',
            'Select "Manage Investments"',
            'Look for "Investment Threshold" or "Cash Threshold"',
            "Set your minimum cash balance (recommend $1,000-2,000)",
            "Amounts above this will be available to invest",
            "Save changes",
        ],
        direct_url="https://my.healthequity.com",
        ui_location="Investments → Manage Investments",
        notes="You must maintain a cash balance; cannot invest 100% of HSA",
    ),
    (Provider.HEALTHEQUITY, ActionType.SETUP_AUTO_INVEST): ProviderInstruction(
        provider=Provider.HEALTHEQUITY,
        action=ActionType.SETUP_AUTO_INVEST,
        steps=[
            "Go to my.healthequity.com and log in",
            'Click "Investments"',
            'Select "Manage Investments"',
            "Set up your investment threshold first",
            'Look for "Auto-Invest" or "Automatic Investment" option',
            "Select funds and percentages",
            "Enable auto-invest",
        ],
        ui_location="Investments → Auto-Invest",
    ),
    # HSA - FIDELITY HSA
    (Provider.FIDELITY_HSA, ActionType.SETUP_AUTO_INVEST): ProviderInstruction(
        provider=Provider.FIDELITY_HSA,
        action=ActionType.SETUP_AUTO_INVEST,
        steps=[
            "Go to fidelity.com and log in",
            "Navigate to your HSA account",
            'Click "Accounts & Trade" → "Account Features"',
            'Select "Automatic Investments"',
            "Set up recurring investments",
            "Note: Fidelity HSA has no cash threshold requirement!",
        ],
        ui_location="HSA Account → Automatic Investments",
        notes="Fidelity HSA allows investing your full balance - no cash minimum",
    ),
    # HSA - LIVELY
    (Provider.LIVELY, ActionType.SETUP_AUTO_INVEST): ProviderInstruction(
        provider=Provider.LIVELY,
        action=ActionType.SETUP_AUTO_INVEST,
        steps=[
            "Go to livelyme.com and log in",
            'Click "Investments" tab',
            'Select "TD Ameritrade" (now Schwab) investment account',
            "Transfer funds to investment account",
            "Log into linked Schwab account",
            "Set up automatic investments there",
        ],
        direct_url="https://app.livelyme.com/login",
        ui_location="Investments tab",
        notes="Lively uses Schwab for investments - must manage there",
    ),
    # GENERIC / OTHER
    (Provider.OTHER, ActionType.CHANGE_CONTRIBUTION_RATE): ProviderInstruction(
        provider=Provider.OTHER,
        action=ActionType.CHANGE_CONTRIBUTION_RATE,
        steps=[
            "Log into your provider's website",
            "Navigate to your retirement account",
            'Look for "Contributions" or "Salary Deferrals" section',
            "Find option to change contribution rate",
            "Enter your new percentage",
            "Save changes",
            "Note: Changes typically take effect next pay period",
        ],
        notes="Steps vary by provider. Contact HR or provider support if needed.",
    ),
    (Provider.OTHER, ActionType.SETUP_AUTO_INVEST): ProviderInstruction(
        provider=Provider.OTHER,
        action=ActionType.SETUP_AUTO_INVEST,
        steps=[
            "Log into your provider's website",
            "Navigate to your account",
            'Look for "Automatic Investments" or "Recurring Investments"',
            "Set up the amount and frequency",
            "Select your target funds",
            "Link your bank account if required",
            "Confirm and save",
        ],
        notes="Feature availability varies by provider",
    ),
}


def get_provider_config(provider: Provider) -> ProviderConfig:
    """Get configuration for a provider."""
    return PROVIDER_CONFIGS.get(provider, PROVIDER_CONFIGS[Provider.OTHER])


def get_provider_instruction(
    provider: Provider, action: ActionType
) -> ProviderInstruction | None:
    """Get instructions for a specific action at a provider.

    Falls back to OTHER provider if specific instructions not available.
    """
    instruction = PROVIDER_INSTRUCTIONS.get((provider, action))
    if instruction:
        return instruction

    # Fall back to generic instructions
    return PROVIDER_INSTRUCTIONS.get((Provider.OTHER, action))


def get_providers_for_category(category: ProviderCategory) -> list[Provider]:
    """Get all providers that support a given category."""
    return [
        p
        for p, config in PROVIDER_CONFIGS.items()
        if category in config.categories
    ]


def get_workplace_providers() -> list[tuple[Provider, str]]:
    """Get list of workplace retirement providers (401k/403b/457b)."""
    return [
        (p, config.display_name)
        for p, config in PROVIDER_CONFIGS.items()
        if ProviderCategory.WORKPLACE_RETIREMENT in config.categories
    ]


def get_individual_providers() -> list[tuple[Provider, str]]:
    """Get list of individual account providers (IRA/Brokerage)."""
    return [
        (p, config.display_name)
        for p, config in PROVIDER_CONFIGS.items()
        if ProviderCategory.INDIVIDUAL_RETIREMENT in config.categories
        or ProviderCategory.BROKERAGE in config.categories
    ]


def get_hsa_providers() -> list[tuple[Provider, str]]:
    """Get list of HSA providers."""
    return [
        (p, config.display_name)
        for p, config in PROVIDER_CONFIGS.items()
        if ProviderCategory.HSA in config.categories
    ]


def format_instructions_markdown(instruction: ProviderInstruction) -> str:
    """Format provider instructions as markdown."""
    lines = []

    # Steps
    lines.append("**Steps:**")
    for i, step in enumerate(instruction.steps, 1):
        if step.startswith("  "):
            # Indent sub-steps
            lines.append(f"   {step}")
        else:
            lines.append(f"{i}. {step}")

    # Direct link
    if instruction.direct_url:
        lines.append(f"\n🔗 **Direct Link:** [{instruction.direct_url}]({instruction.direct_url})")

    # Notes
    if instruction.notes:
        lines.append(f"\n⚠️ **Note:** {instruction.notes}")

    return "\n".join(lines)
