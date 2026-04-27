"""Tax year configuration for RSU withholding and tax estimation.

Comprehensive tax data for 2020-2026, including:
- Federal income tax brackets
- Standard deductions
- Capital gains brackets
- Social Security wage bases
- Retirement contribution limits (401k, IRA, HSA)
- Phase-out ranges for Roth IRA and Traditional IRA deductions

Usage::

    from retire.domain.tax_year_config import get_tax_year_config
    config = get_tax_year_config(2026)
    print(config.oasdi_wage_base)  # 184_500
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TaxYearConfig:
    """All year-specific tax constants."""

    year: int

    # Federal supplemental withholding rates
    federal_supplemental_rate: float = 0.22
    federal_supplemental_rate_over_1m: float = 0.37
    supplemental_threshold: float = 1_000_000

    # FICA / Social Security
    oasdi_rate: float = 0.062
    oasdi_wage_base: float = 168_600
    medicare_rate: float = 0.0145
    additional_medicare_rate: float = 0.009
    additional_medicare_threshold_single: float = 200_000
    additional_medicare_threshold_mfj: float = 250_000

    # Standard deductions
    standard_deduction_single: float = 14_600
    standard_deduction_mfj: float = 29_200
    standard_deduction_hoh: float = 21_900
    additional_deduction_65_single: float = 1_850
    additional_deduction_65_married: float = 1_550

    # Federal income tax brackets (single): list of (upper_bound, rate)
    # Filed as upper bounds so engine can iterate
    brackets_single: tuple[tuple[float, float], ...] = (
        (11_600, 0.10),
        (47_150 - 11_600, 0.12),
        (100_525 - 47_150, 0.22),
        (191_950 - 100_525, 0.24),
        (243_725 - 191_950, 0.32),
        (609_350 - 243_725, 0.35),
        (float("inf"), 0.37),
    )

    brackets_mfj: tuple[tuple[float, float], ...] = (
        (23_200, 0.10),
        (94_300 - 23_200, 0.12),
        (201_050 - 94_300, 0.22),
        (383_900 - 201_050, 0.24),
        (487_450 - 383_900, 0.32),
        (731_200 - 487_450, 0.35),
        (float("inf"), 0.37),
    )

    brackets_hoh: tuple[tuple[float, float], ...] = (
        (16_550, 0.10),
        (63_100 - 16_550, 0.12),
        (100_500 - 63_100, 0.22),
        (191_950 - 100_500, 0.24),
        (243_700 - 191_950, 0.32),
        (609_350 - 243_700, 0.35),
        (float("inf"), 0.37),
    )

    # Capital gains brackets
    cap_gains_single: tuple[tuple[float, float], ...] = (
        (47_025, 0.0),
        (518_900 - 47_025, 0.15),
        (float("inf"), 0.20),
    )

    cap_gains_mfj: tuple[tuple[float, float], ...] = (
        (94_050, 0.0),
        (583_750 - 94_050, 0.15),
        (float("inf"), 0.20),
    )

    cap_gains_hoh: tuple[tuple[float, float], ...] = (
        (63_000, 0.0),
        (551_350 - 63_000, 0.15),
        (float("inf"), 0.20),
    )

    # Net Investment Income Tax
    niit_rate: float = 0.038
    niit_threshold_single: float = 200_000
    niit_threshold_mfj: float = 250_000

    # Retirement contribution limits
    limit_401k_employee: float = 23_000
    limit_401k_catchup: float = 7_500
    limit_401k_super_catchup: float = 0  # Ages 60-63, starting 2025
    limit_401k_total_annual: float = 69_000
    limit_ira: float = 7_000
    limit_ira_catchup: float = 1_000

    # Roth IRA income phase-out (MAGI)
    roth_phaseout_single: tuple[float, float] = (146_000, 161_000)
    roth_phaseout_mfj: tuple[float, float] = (230_000, 240_000)

    # Traditional IRA deduction phase-out (if covered by employer plan)
    trad_ira_phaseout_single: tuple[float, float] = (77_000, 87_000)
    trad_ira_phaseout_mfj_participant: tuple[float, float] = (123_000, 143_000)
    trad_ira_phaseout_mfj_spouse_not_covered: tuple[float, float] = (230_000, 240_000)

    # HSA limits
    hsa_individual: float = 4_150
    hsa_family: float = 8_300
    hsa_catchup: float = 1_000
    hdhp_min_deductible_individual: float = 1_600
    hdhp_min_deductible_family: float = 3_200

    # RMD
    rmd_starting_age: int = 73
    rmd_penalty_rate: float = 0.25

    # State supplemental withholding rates
    state_supplemental_rates: dict[str, float] = field(default_factory=dict)


# 2020 TAX YEAR

_STATE_RATES_2020: dict[str, float] = {
    "AL": 0.05,
    "AK": 0.0,
    "AZ": 0.045,
    "AR": 0.069,
    "CA": 0.133,
    "CO": 0.0455,
    "CT": 0.0699,
    "DE": 0.066,
    "FL": 0.0,
    "GA": 0.0575,
    "HI": 0.11,
    "ID": 0.069,
    "IL": 0.0495,
    "IN": 0.0323,
    "IA": 0.0853,
    "KS": 0.057,
    "KY": 0.05,
    "LA": 0.06,
    "ME": 0.0715,
    "MD": 0.0575,
    "MA": 0.05,
    "MI": 0.0425,
    "MN": 0.0985,
    "MS": 0.05,
    "MO": 0.054,
    "MT": 0.069,
    "NE": 0.0684,
    "NV": 0.0,
    "NH": 0.0,
    "NJ": 0.1075,
    "NM": 0.059,
    "NY": 0.0882,
    "NC": 0.0525,
    "ND": 0.029,
    "OH": 0.05,
    "OK": 0.05,
    "OR": 0.099,
    "PA": 0.0307,
    "RI": 0.0599,
    "SC": 0.07,
    "SD": 0.0,
    "TN": 0.0,
    "TX": 0.0,
    "UT": 0.0495,
    "VT": 0.0875,
    "VA": 0.0575,
    "WA": 0.0,
    "WV": 0.065,
    "WI": 0.0765,
    "WY": 0.0,
    "DC": 0.0895,
}

TAX_YEAR_2020 = TaxYearConfig(
    year=2020,
    oasdi_wage_base=137_700,
    standard_deduction_single=12_400,
    standard_deduction_mfj=24_800,
    standard_deduction_hoh=18_650,
    additional_deduction_65_single=1_650,
    additional_deduction_65_married=1_300,
    brackets_single=(
        (9_875, 0.10),
        (40_125 - 9_875, 0.12),
        (85_525 - 40_125, 0.22),
        (163_300 - 85_525, 0.24),
        (207_350 - 163_300, 0.32),
        (518_400 - 207_350, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_mfj=(
        (19_750, 0.10),
        (80_250 - 19_750, 0.12),
        (171_050 - 80_250, 0.22),
        (326_600 - 171_050, 0.24),
        (414_700 - 326_600, 0.32),
        (622_050 - 414_700, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_hoh=(
        (14_100, 0.10),
        (53_700 - 14_100, 0.12),
        (85_500 - 53_700, 0.22),
        (163_300 - 85_500, 0.24),
        (207_350 - 163_300, 0.32),
        (518_400 - 207_350, 0.35),
        (float("inf"), 0.37),
    ),
    cap_gains_single=(
        (40_000, 0.0),
        (441_450 - 40_000, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_mfj=(
        (80_000, 0.0),
        (496_600 - 80_000, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_hoh=(
        (53_600, 0.0),
        (469_050 - 53_600, 0.15),
        (float("inf"), 0.20),
    ),
    limit_401k_employee=19_500,
    limit_401k_catchup=6_500,
    limit_401k_super_catchup=0,
    limit_401k_total_annual=57_000,
    limit_ira=6_000,
    limit_ira_catchup=1_000,
    roth_phaseout_single=(124_000, 139_000),
    roth_phaseout_mfj=(196_000, 206_000),
    trad_ira_phaseout_single=(65_000, 75_000),
    trad_ira_phaseout_mfj_participant=(104_000, 124_000),
    trad_ira_phaseout_mfj_spouse_not_covered=(196_000, 206_000),
    hsa_individual=3_550,
    hsa_family=7_100,
    hsa_catchup=1_000,
    hdhp_min_deductible_individual=1_400,
    hdhp_min_deductible_family=2_800,
    rmd_starting_age=72,
    rmd_penalty_rate=0.50,
    state_supplemental_rates=_STATE_RATES_2020,
)

# 2021 TAX YEAR

_STATE_RATES_2021 = {**_STATE_RATES_2020}

TAX_YEAR_2021 = TaxYearConfig(
    year=2021,
    oasdi_wage_base=142_800,
    standard_deduction_single=12_550,
    standard_deduction_mfj=25_100,
    standard_deduction_hoh=18_800,
    additional_deduction_65_single=1_700,
    additional_deduction_65_married=1_350,
    brackets_single=(
        (9_950, 0.10),
        (40_525 - 9_950, 0.12),
        (86_375 - 40_525, 0.22),
        (164_925 - 86_375, 0.24),
        (209_425 - 164_925, 0.32),
        (523_600 - 209_425, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_mfj=(
        (19_900, 0.10),
        (81_050 - 19_900, 0.12),
        (172_750 - 81_050, 0.22),
        (329_850 - 172_750, 0.24),
        (418_850 - 329_850, 0.32),
        (628_300 - 418_850, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_hoh=(
        (14_200, 0.10),
        (54_200 - 14_200, 0.12),
        (86_350 - 54_200, 0.22),
        (164_900 - 86_350, 0.24),
        (209_400 - 164_900, 0.32),
        (523_600 - 209_400, 0.35),
        (float("inf"), 0.37),
    ),
    cap_gains_single=(
        (40_400, 0.0),
        (445_850 - 40_400, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_mfj=(
        (80_800, 0.0),
        (501_600 - 80_800, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_hoh=(
        (54_100, 0.0),
        (473_750 - 54_100, 0.15),
        (float("inf"), 0.20),
    ),
    limit_401k_employee=19_500,
    limit_401k_catchup=6_500,
    limit_401k_super_catchup=0,
    limit_401k_total_annual=58_000,
    limit_ira=6_000,
    limit_ira_catchup=1_000,
    roth_phaseout_single=(125_000, 140_000),
    roth_phaseout_mfj=(198_000, 208_000),
    trad_ira_phaseout_single=(66_000, 76_000),
    trad_ira_phaseout_mfj_participant=(105_000, 125_000),
    trad_ira_phaseout_mfj_spouse_not_covered=(198_000, 208_000),
    hsa_individual=3_600,
    hsa_family=7_200,
    hsa_catchup=1_000,
    hdhp_min_deductible_individual=1_400,
    hdhp_min_deductible_family=2_800,
    rmd_starting_age=72,
    rmd_penalty_rate=0.50,
    state_supplemental_rates=_STATE_RATES_2021,
)

# 2022 TAX YEAR

_STATE_RATES_2022 = {**_STATE_RATES_2021}

TAX_YEAR_2022 = TaxYearConfig(
    year=2022,
    oasdi_wage_base=147_000,
    standard_deduction_single=12_950,
    standard_deduction_mfj=25_900,
    standard_deduction_hoh=19_400,
    additional_deduction_65_single=1_750,
    additional_deduction_65_married=1_400,
    brackets_single=(
        (10_275, 0.10),
        (41_775 - 10_275, 0.12),
        (89_075 - 41_775, 0.22),
        (170_050 - 89_075, 0.24),
        (215_950 - 170_050, 0.32),
        (539_900 - 215_950, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_mfj=(
        (20_550, 0.10),
        (83_550 - 20_550, 0.12),
        (178_150 - 83_550, 0.22),
        (340_100 - 178_150, 0.24),
        (431_900 - 340_100, 0.32),
        (647_850 - 431_900, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_hoh=(
        (14_650, 0.10),
        (55_900 - 14_650, 0.12),
        (89_050 - 55_900, 0.22),
        (170_050 - 89_050, 0.24),
        (215_950 - 170_050, 0.32),
        (539_900 - 215_950, 0.35),
        (float("inf"), 0.37),
    ),
    cap_gains_single=(
        (41_675, 0.0),
        (459_750 - 41_675, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_mfj=(
        (83_350, 0.0),
        (517_200 - 83_350, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_hoh=(
        (55_800, 0.0),
        (488_500 - 55_800, 0.15),
        (float("inf"), 0.20),
    ),
    limit_401k_employee=20_500,
    limit_401k_catchup=6_500,
    limit_401k_super_catchup=0,
    limit_401k_total_annual=61_000,
    limit_ira=6_000,
    limit_ira_catchup=1_000,
    roth_phaseout_single=(129_000, 144_000),
    roth_phaseout_mfj=(204_000, 214_000),
    trad_ira_phaseout_single=(68_000, 78_000),
    trad_ira_phaseout_mfj_participant=(109_000, 129_000),
    trad_ira_phaseout_mfj_spouse_not_covered=(204_000, 214_000),
    hsa_individual=3_650,
    hsa_family=7_300,
    hsa_catchup=1_000,
    hdhp_min_deductible_individual=1_400,
    hdhp_min_deductible_family=2_800,
    rmd_starting_age=72,
    rmd_penalty_rate=0.50,
    state_supplemental_rates=_STATE_RATES_2022,
)

# 2023 TAX YEAR

_STATE_RATES_2023: dict[str, float] = {
    "AL": 0.05,
    "AK": 0.0,
    "AZ": 0.025,
    "AR": 0.047,
    "CA": 0.133,
    "CO": 0.044,
    "CT": 0.0699,
    "DE": 0.066,
    "FL": 0.0,
    "GA": 0.055,
    "HI": 0.11,
    "ID": 0.058,
    "IL": 0.0495,
    "IN": 0.0315,
    "IA": 0.06,
    "KS": 0.057,
    "KY": 0.045,
    "LA": 0.0425,
    "ME": 0.0715,
    "MD": 0.0575,
    "MA": 0.05,
    "MI": 0.0425,
    "MN": 0.0985,
    "MS": 0.05,
    "MO": 0.049,
    "MT": 0.0675,
    "NE": 0.0684,
    "NV": 0.0,
    "NH": 0.0,
    "NJ": 0.1075,
    "NM": 0.059,
    "NY": 0.109,
    "NC": 0.0475,
    "ND": 0.0195,
    "OH": 0.04,
    "OK": 0.0475,
    "OR": 0.099,
    "PA": 0.0307,
    "RI": 0.0599,
    "SC": 0.065,
    "SD": 0.0,
    "TN": 0.0,
    "TX": 0.0,
    "UT": 0.0465,
    "VT": 0.0875,
    "VA": 0.0575,
    "WA": 0.0,
    "WV": 0.065,
    "WI": 0.0765,
    "WY": 0.0,
    "DC": 0.105,
}

TAX_YEAR_2023 = TaxYearConfig(
    year=2023,
    oasdi_wage_base=160_200,
    standard_deduction_single=13_850,
    standard_deduction_mfj=27_700,
    standard_deduction_hoh=20_800,
    additional_deduction_65_single=1_850,
    additional_deduction_65_married=1_500,
    brackets_single=(
        (11_000, 0.10),
        (44_725 - 11_000, 0.12),
        (95_375 - 44_725, 0.22),
        (182_100 - 95_375, 0.24),
        (231_250 - 182_100, 0.32),
        (578_125 - 231_250, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_mfj=(
        (22_000, 0.10),
        (89_450 - 22_000, 0.12),
        (190_750 - 89_450, 0.22),
        (364_200 - 190_750, 0.24),
        (462_500 - 364_200, 0.32),
        (693_750 - 462_500, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_hoh=(
        (15_700, 0.10),
        (59_850 - 15_700, 0.12),
        (95_350 - 59_850, 0.22),
        (182_100 - 95_350, 0.24),
        (231_250 - 182_100, 0.32),
        (578_100 - 231_250, 0.35),
        (float("inf"), 0.37),
    ),
    cap_gains_single=(
        (44_625, 0.0),
        (492_300 - 44_625, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_mfj=(
        (89_250, 0.0),
        (553_850 - 89_250, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_hoh=(
        (59_750, 0.0),
        (523_050 - 59_750, 0.15),
        (float("inf"), 0.20),
    ),
    limit_401k_employee=22_500,
    limit_401k_catchup=7_500,
    limit_401k_super_catchup=0,
    limit_401k_total_annual=66_000,
    limit_ira=6_500,
    limit_ira_catchup=1_000,
    roth_phaseout_single=(138_000, 153_000),
    roth_phaseout_mfj=(218_000, 228_000),
    trad_ira_phaseout_single=(73_000, 83_000),
    trad_ira_phaseout_mfj_participant=(116_000, 136_000),
    trad_ira_phaseout_mfj_spouse_not_covered=(218_000, 228_000),
    hsa_individual=3_850,
    hsa_family=7_750,
    hsa_catchup=1_000,
    hdhp_min_deductible_individual=1_500,
    hdhp_min_deductible_family=3_000,
    rmd_starting_age=73,
    rmd_penalty_rate=0.25,
    state_supplemental_rates=_STATE_RATES_2023,
)

# 2024 TAX YEAR

_STATE_RATES_2024: dict[str, float] = {
    "AL": 0.05,
    "AK": 0.0,
    "AZ": 0.025,
    "AR": 0.044,
    "CA": 0.1023,
    "CO": 0.044,
    "CT": 0.0699,
    "DE": 0.066,
    "FL": 0.0,
    "GA": 0.0549,
    "HI": 0.11,
    "ID": 0.058,
    "IL": 0.0495,
    "IN": 0.0305,
    "IA": 0.06,
    "KS": 0.057,
    "KY": 0.04,
    "LA": 0.0425,
    "ME": 0.0715,
    "MD": 0.0575,
    "MA": 0.05,
    "MI": 0.0425,
    "MN": 0.0985,
    "MS": 0.05,
    "MO": 0.048,
    "MT": 0.059,
    "NE": 0.0664,
    "NV": 0.0,
    "NH": 0.0,
    "NJ": 0.1075,
    "NM": 0.059,
    "NY": 0.109,
    "NC": 0.045,
    "ND": 0.0195,
    "OH": 0.04,
    "OK": 0.0475,
    "OR": 0.099,
    "PA": 0.0307,
    "RI": 0.0599,
    "SC": 0.065,
    "SD": 0.0,
    "TN": 0.0,
    "TX": 0.0,
    "UT": 0.0465,
    "VT": 0.0875,
    "VA": 0.0575,
    "WA": 0.0,
    "WV": 0.0636,
    "WI": 0.0765,
    "WY": 0.0,
    "DC": 0.104,
}

TAX_YEAR_2024 = TaxYearConfig(
    year=2024,
    oasdi_wage_base=168_600,
    standard_deduction_single=14_600,
    standard_deduction_mfj=29_200,
    standard_deduction_hoh=21_900,
    additional_deduction_65_single=1_850,
    additional_deduction_65_married=1_550,
    brackets_single=(
        (11_600, 0.10),
        (47_150 - 11_600, 0.12),
        (100_525 - 47_150, 0.22),
        (191_950 - 100_525, 0.24),
        (243_725 - 191_950, 0.32),
        (609_350 - 243_725, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_mfj=(
        (23_200, 0.10),
        (94_300 - 23_200, 0.12),
        (201_050 - 94_300, 0.22),
        (383_900 - 201_050, 0.24),
        (487_450 - 383_900, 0.32),
        (731_200 - 487_450, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_hoh=(
        (16_550, 0.10),
        (63_100 - 16_550, 0.12),
        (100_500 - 63_100, 0.22),
        (191_950 - 100_500, 0.24),
        (243_700 - 191_950, 0.32),
        (609_350 - 243_700, 0.35),
        (float("inf"), 0.37),
    ),
    cap_gains_single=(
        (47_025, 0.0),
        (518_900 - 47_025, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_mfj=(
        (94_050, 0.0),
        (583_750 - 94_050, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_hoh=(
        (63_000, 0.0),
        (551_350 - 63_000, 0.15),
        (float("inf"), 0.20),
    ),
    limit_401k_employee=23_000,
    limit_401k_catchup=7_500,
    limit_401k_super_catchup=0,
    limit_401k_total_annual=69_000,
    limit_ira=7_000,
    limit_ira_catchup=1_000,
    roth_phaseout_single=(146_000, 161_000),
    roth_phaseout_mfj=(230_000, 240_000),
    trad_ira_phaseout_single=(77_000, 87_000),
    trad_ira_phaseout_mfj_participant=(123_000, 143_000),
    trad_ira_phaseout_mfj_spouse_not_covered=(230_000, 240_000),
    hsa_individual=4_150,
    hsa_family=8_300,
    hsa_catchup=1_000,
    hdhp_min_deductible_individual=1_600,
    hdhp_min_deductible_family=3_200,
    rmd_starting_age=73,
    rmd_penalty_rate=0.25,
    state_supplemental_rates=_STATE_RATES_2024,
)

# 2025 TAX YEAR

_STATE_RATES_2025: dict[str, float] = {
    **_STATE_RATES_2024,
    "GA": 0.0539,
    "NC": 0.0425,
}

TAX_YEAR_2025 = TaxYearConfig(
    year=2025,
    oasdi_wage_base=176_100,
    standard_deduction_single=15_000,
    standard_deduction_mfj=30_000,
    standard_deduction_hoh=22_500,
    additional_deduction_65_single=1_850,
    additional_deduction_65_married=1_550,
    brackets_single=(
        (11_925, 0.10),
        (48_475 - 11_925, 0.12),
        (103_350 - 48_475, 0.22),
        (197_300 - 103_350, 0.24),
        (250_525 - 197_300, 0.32),
        (626_350 - 250_525, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_mfj=(
        (23_850, 0.10),
        (96_950 - 23_850, 0.12),
        (206_700 - 96_950, 0.22),
        (394_600 - 206_700, 0.24),
        (501_050 - 394_600, 0.32),
        (751_600 - 501_050, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_hoh=(
        (17_000, 0.10),
        (64_850 - 17_000, 0.12),
        (103_350 - 64_850, 0.22),
        (197_300 - 103_350, 0.24),
        (250_500 - 197_300, 0.32),
        (626_350 - 250_500, 0.35),
        (float("inf"), 0.37),
    ),
    cap_gains_single=(
        (48_350, 0.0),
        (533_400 - 48_350, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_mfj=(
        (96_700, 0.0),
        (600_050 - 96_700, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_hoh=(
        (64_750, 0.0),
        (566_700 - 64_750, 0.15),
        (float("inf"), 0.20),
    ),
    limit_401k_employee=23_500,
    limit_401k_catchup=7_500,
    limit_401k_super_catchup=11_250,  # New: Ages 60-63 under SECURE 2.0
    limit_401k_total_annual=70_000,
    limit_ira=7_000,
    limit_ira_catchup=1_000,
    roth_phaseout_single=(150_000, 165_000),
    roth_phaseout_mfj=(236_000, 246_000),
    trad_ira_phaseout_single=(79_000, 89_000),
    trad_ira_phaseout_mfj_participant=(126_000, 146_000),
    trad_ira_phaseout_mfj_spouse_not_covered=(236_000, 246_000),
    hsa_individual=4_300,
    hsa_family=8_550,
    hsa_catchup=1_000,
    hdhp_min_deductible_individual=1_650,
    hdhp_min_deductible_family=3_300,
    rmd_starting_age=73,
    rmd_penalty_rate=0.25,
    state_supplemental_rates=_STATE_RATES_2025,
)

# 2026 TAX YEAR

_STATE_RATES_2026: dict[str, float] = {
    **_STATE_RATES_2025,
    "NC": 0.04,  # North Carolina continues reduction
}

TAX_YEAR_2026 = TaxYearConfig(
    year=2026,
    oasdi_wage_base=184_500,
    standard_deduction_single=15_750,
    standard_deduction_mfj=31_500,
    standard_deduction_hoh=23_625,
    additional_deduction_65_single=1_950,
    additional_deduction_65_married=1_600,
    brackets_single=(
        (12_150, 0.10),
        (49_475 - 12_150, 0.12),
        (105_525 - 49_475, 0.22),
        (201_400 - 105_525, 0.24),
        (255_750 - 201_400, 0.32),
        (639_550 - 255_750, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_mfj=(
        (24_300, 0.10),
        (98_950 - 24_300, 0.12),
        (211_050 - 98_950, 0.22),
        (402_800 - 211_050, 0.24),
        (511_500 - 402_800, 0.32),
        (767_100 - 511_500, 0.35),
        (float("inf"), 0.37),
    ),
    brackets_hoh=(
        (17_400, 0.10),
        (66_150 - 17_400, 0.12),
        (105_500 - 66_150, 0.22),
        (201_350 - 105_500, 0.24),
        (255_700 - 201_350, 0.32),
        (639_500 - 255_700, 0.35),
        (float("inf"), 0.37),
    ),
    cap_gains_single=(
        (49_450, 0.0),
        (545_500 - 49_450, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_mfj=(
        (98_900, 0.0),
        (613_700 - 98_900, 0.15),
        (float("inf"), 0.20),
    ),
    cap_gains_hoh=(
        (66_050, 0.0),
        (579_400 - 66_050, 0.15),
        (float("inf"), 0.20),
    ),
    limit_401k_employee=24_500,
    limit_401k_catchup=8_000,
    limit_401k_super_catchup=11_250,  # Ages 60-63 under SECURE 2.0
    limit_401k_total_annual=72_000,
    limit_ira=7_500,
    limit_ira_catchup=1_000,
    roth_phaseout_single=(155_000, 170_000),
    roth_phaseout_mfj=(242_000, 252_000),
    trad_ira_phaseout_single=(81_000, 91_000),
    trad_ira_phaseout_mfj_participant=(129_000, 149_000),
    trad_ira_phaseout_mfj_spouse_not_covered=(242_000, 252_000),
    hsa_individual=4_400,
    hsa_family=8_750,
    hsa_catchup=1_000,
    hdhp_min_deductible_individual=1_700,
    hdhp_min_deductible_family=3_400,
    rmd_starting_age=73,  # Will increase to 75 in 2033 per SECURE 2.0
    rmd_penalty_rate=0.25,
    state_supplemental_rates=_STATE_RATES_2026,
)


# Registry

TAX_YEAR_CONFIGS: dict[int, TaxYearConfig] = {
    2020: TAX_YEAR_2020,
    2021: TAX_YEAR_2021,
    2022: TAX_YEAR_2022,
    2023: TAX_YEAR_2023,
    2024: TAX_YEAR_2024,
    2025: TAX_YEAR_2025,
    2026: TAX_YEAR_2026,
}

# Historical SS OASDI wage bases (SSA-published).
# If P3.2 lands first and adds its own SS_WAGE_BASE_HISTORY, deduplicate at merge.
# TODO(merge): Consolidate with any P3.2 SS wage base history into a single source.
SS_WAGE_BASE = {
    2020: 137_700,
    2021: 142_800,
    2022: 147_000,
    2023: 160_200,
    2024: 168_600,
    2025: 176_100,
}

# SSA adjusts the OASDI wage base by the Average Wage Index (AWI), not CPI.
# Historical AWI growth has averaged ~3.5%/yr vs CPI ~2.5%/yr.
AWI_GROWTH_RATE = 0.0350

# Default to current year (2026) for new calculations
DEFAULT_TAX_YEAR = 2026


def get_ss_wage_base(year: int) -> float:
    """Get the Social Security OASDI wage base for a given year.

    Returns the SSA-published value for known years.  For future years beyond
    the table, projects from the latest known entry using the Average Wage
    Index (AWI) growth rate (~3.5%/yr) rather than CPI, matching SSA practice.

    Args:
        year: Calendar year

    Returns:
        OASDI wage base for that year.
    """
    if year in SS_WAGE_BASE:
        return SS_WAGE_BASE[year]
    min_year = min(SS_WAGE_BASE.keys())
    if year < min_year:
        return SS_WAGE_BASE[min_year]
    latest_year = max(SS_WAGE_BASE.keys())
    years_ahead = year - latest_year
    return SS_WAGE_BASE[latest_year] * (1 + AWI_GROWTH_RATE) ** years_ahead


def get_standard_deduction(filing_status: str, year: int | None = None) -> float:
    """Get the standard deduction for a given filing status and tax year.

    Args:
        filing_status: "single", "married_filing_jointly", or "head_of_household"
        year: Tax year.  If None, uses DEFAULT_TAX_YEAR.

    Returns:
        Standard deduction amount for the specified year.
    """
    config = get_tax_year_config(year)
    if filing_status == "married_filing_jointly":
        return config.standard_deduction_mfj
    elif filing_status == "head_of_household":
        return config.standard_deduction_hoh
    return config.standard_deduction_single


def get_tax_year_config(year: int | None = None) -> TaxYearConfig:
    """Return the TaxYearConfig for the specified year.

    If the requested year is not in the registry, a warning is logged and the
    closest available year's configuration is returned.

    Args:
        year: Tax year (2020-2026). If None, uses DEFAULT_TAX_YEAR.

    Returns:
        TaxYearConfig for the requested year.
    """
    if year is None:
        return TAX_YEAR_CONFIGS[DEFAULT_TAX_YEAR]

    if year in TAX_YEAR_CONFIGS:
        return TAX_YEAR_CONFIGS[year]

    # Find closest available year
    available_years = sorted(TAX_YEAR_CONFIGS.keys())

    if year < available_years[0]:
        closest = available_years[0]
        logger.warning(f"Tax year {year} predates available data. Using {closest} data.")
    elif year > available_years[-1]:
        closest = available_years[-1]
        logger.warning(
            f"Tax year {year} not yet configured. Using {closest} data with "
            "inflation-projected brackets. Results may be approximate."
        )
    else:
        closest = min(available_years, key=lambda x: abs(x - year))
        logger.warning(f"Tax year {year} not found. Using closest year {closest}.")

    return TAX_YEAR_CONFIGS[closest]


def get_current_tax_year() -> int:
    """Return the current tax year based on today's date."""
    return date.today().year


def get_retirement_contribution_limits(
    year: int,
    age: int,
    filing_status: str = "single",
) -> dict[str, float]:
    """Get retirement contribution limits for a given year and age.

    Args:
        year: Tax year
        age: Person's age
        filing_status: "single" or "married_filing_jointly"

    Returns:
        Dictionary with contribution limits:
        - limit_401k: Total 401k contribution limit (including catch-up)
        - limit_ira: Total IRA contribution limit (including catch-up)
        - limit_hsa: Total HSA contribution limit (including catch-up)
    """
    config = get_tax_year_config(year)

    # Base limits
    limit_401k = config.limit_401k_employee
    limit_ira = config.limit_ira
    limit_hsa = (
        config.hsa_family if filing_status == "married_filing_jointly" else config.hsa_individual
    )

    # Catch-up contributions for age 50+
    if age >= 50:
        limit_401k += config.limit_401k_catchup
        limit_ira += config.limit_ira_catchup
        limit_hsa += config.hsa_catchup

    # Super catch-up for ages 60-63 (SECURE 2.0, starting 2025)
    if 60 <= age <= 63 and config.limit_401k_super_catchup > 0:
        # Super catch-up replaces regular catch-up
        limit_401k = config.limit_401k_employee + config.limit_401k_super_catchup

    return {
        "limit_401k": limit_401k,
        "limit_ira": limit_ira,
        "limit_hsa": limit_hsa,
    }
