"""Required Minimum Distribution (RMD) calculator."""

import logging
from typing import Optional

import numpy as np
from numpy.typing import NDArray

logger = logging.getLogger(__name__)


# IRS Uniform Lifetime Table (2024+) — Table III from Publication 590-B
# Used for most RMD calculations (account owner's sole beneficiary is not
# a spouse more than 10 years younger)
UNIFORM_LIFETIME_TABLE = {
    72: 27.4,
    73: 26.5,
    74: 25.5,
    75: 24.6,
    76: 23.7,
    77: 22.9,
    78: 22.0,
    79: 21.1,
    80: 20.2,
    81: 19.4,
    82: 18.5,
    83: 17.7,
    84: 16.8,
    85: 16.0,
    86: 15.2,
    87: 14.4,
    88: 13.7,
    89: 12.9,
    90: 12.2,
    91: 11.5,
    92: 10.8,
    93: 10.1,
    94: 9.5,
    95: 8.9,
    96: 8.4,
    97: 7.8,
    98: 7.3,
    99: 6.8,
    100: 6.4,
    101: 6.0,
    102: 5.6,
    103: 5.2,
    104: 4.9,
    105: 4.6,
    106: 4.3,
    107: 4.1,
    108: 3.9,
    109: 3.7,
    110: 3.5,
    111: 3.4,
    112: 3.3,
    113: 3.1,
    114: 3.0,
    115: 2.9,
    116: 2.8,
    117: 2.7,
    118: 2.5,
    119: 2.3,
    120: 2.0,
}

# IRS Joint Life and Last Survivor Expectancy Table (2024+) — Table II from Publication 590-B
# Used when the sole beneficiary is a spouse who is more than 10 years younger
# than the account owner (SECURE 2.0 spouse exception).
# Key: (owner_age, spouse_age) → distribution period
# fmt: off
JOINT_LIFE_TABLE: dict[tuple[int, int], float] = {
    # Owner age 72
    (72, 42): 43.2, (72, 43): 42.3, (72, 44): 41.3, (72, 45): 40.4,
    (72, 46): 39.4, (72, 47): 38.5, (72, 48): 37.6, (72, 49): 36.7,
    (72, 50): 35.8, (72, 51): 34.9, (72, 52): 34.0, (72, 53): 33.2,
    (72, 54): 32.3, (72, 55): 31.5, (72, 56): 30.7, (72, 57): 29.9,
    (72, 58): 29.2, (72, 59): 28.4, (72, 60): 27.7, (72, 61): 27.0,
    (72, 62): 25.6,
    # Owner age 73
    (73, 43): 42.8, (73, 44): 41.8, (73, 45): 40.9, (73, 46): 39.9,
    (73, 47): 39.0, (73, 48): 38.1, (73, 49): 37.2, (73, 50): 36.3,
    (73, 51): 35.4, (73, 52): 34.5, (73, 53): 33.7, (73, 54): 32.8,
    (73, 55): 32.0, (73, 56): 31.2, (73, 57): 30.4, (73, 58): 29.7,
    (73, 59): 28.9, (73, 60): 28.2, (73, 61): 27.5, (73, 62): 26.8,
    (73, 63): 25.1,
    # Owner age 74
    (74, 44): 42.3, (74, 45): 41.4, (74, 46): 40.4, (74, 47): 39.5,
    (74, 48): 38.6, (74, 49): 37.7, (74, 50): 36.8, (74, 51): 35.9,
    (74, 52): 35.0, (74, 53): 34.2, (74, 54): 33.3, (74, 55): 32.5,
    (74, 56): 31.7, (74, 57): 30.9, (74, 58): 30.2, (74, 59): 29.4,
    (74, 60): 28.7, (74, 61): 28.0, (74, 62): 27.3, (74, 63): 26.6,
    (74, 64): 24.6,
    # Owner age 75
    (75, 45): 41.9, (75, 46): 40.9, (75, 47): 40.0, (75, 48): 39.1,
    (75, 49): 38.2, (75, 50): 37.3, (75, 51): 36.4, (75, 52): 35.5,
    (75, 53): 34.7, (75, 54): 33.8, (75, 55): 33.0, (75, 56): 32.2,
    (75, 57): 31.4, (75, 58): 30.7, (75, 59): 29.9, (75, 60): 29.2,
    (75, 61): 28.5, (75, 62): 27.8, (75, 63): 27.1, (75, 64): 26.4,
    (75, 65): 24.2,
    # Owner age 76
    (76, 46): 41.4, (76, 47): 40.5, (76, 48): 39.6, (76, 49): 38.7,
    (76, 50): 37.8, (76, 51): 36.9, (76, 52): 36.0, (76, 53): 35.2,
    (76, 54): 34.3, (76, 55): 33.5, (76, 56): 32.7, (76, 57): 31.9,
    (76, 58): 31.2, (76, 59): 30.4, (76, 60): 29.7, (76, 61): 29.0,
    (76, 62): 28.3, (76, 63): 27.6, (76, 64): 26.9, (76, 65): 26.3,
    (76, 66): 23.8,
    # Owner age 77
    (77, 47): 41.0, (77, 48): 40.1, (77, 49): 39.2, (77, 50): 38.3,
    (77, 51): 37.4, (77, 52): 36.5, (77, 53): 35.7, (77, 54): 34.8,
    (77, 55): 34.0, (77, 56): 33.2, (77, 57): 32.4, (77, 58): 31.7,
    (77, 59): 30.9, (77, 60): 30.2, (77, 61): 29.5, (77, 62): 28.8,
    (77, 63): 28.1, (77, 64): 27.4, (77, 65): 26.8, (77, 66): 26.1,
    (77, 67): 23.4,
    # Owner age 78
    (78, 48): 40.6, (78, 49): 39.7, (78, 50): 38.8, (78, 51): 37.9,
    (78, 52): 37.0, (78, 53): 36.2, (78, 54): 35.3, (78, 55): 34.5,
    (78, 56): 33.7, (78, 57): 32.9, (78, 58): 32.2, (78, 59): 31.4,
    (78, 60): 30.7, (78, 61): 30.0, (78, 62): 29.3, (78, 63): 28.6,
    (78, 64): 27.9, (78, 65): 27.3, (78, 66): 26.6, (78, 67): 26.0,
    (78, 68): 23.0,
    # Owner age 79
    (79, 49): 40.2, (79, 50): 39.3, (79, 51): 38.4, (79, 52): 37.5,
    (79, 53): 36.7, (79, 54): 35.8, (79, 55): 35.0, (79, 56): 34.2,
    (79, 57): 33.4, (79, 58): 32.7, (79, 59): 31.9, (79, 60): 31.2,
    (79, 61): 30.5, (79, 62): 29.8, (79, 63): 29.1, (79, 64): 28.4,
    (79, 65): 27.8, (79, 66): 27.1, (79, 67): 26.5, (79, 68): 25.9,
    (79, 69): 22.7,
    # Owner age 80
    (80, 50): 39.8, (80, 51): 38.9, (80, 52): 38.0, (80, 53): 37.2,
    (80, 54): 36.3, (80, 55): 35.5, (80, 56): 34.7, (80, 57): 33.9,
    (80, 58): 33.2, (80, 59): 32.4, (80, 60): 31.7, (80, 61): 31.0,
    (80, 62): 30.3, (80, 63): 29.6, (80, 64): 28.9, (80, 65): 28.3,
    (80, 66): 27.6, (80, 67): 27.0, (80, 68): 26.4, (80, 69): 25.8,
    (80, 70): 22.0,
    # Owner age 81
    (81, 51): 39.4, (81, 52): 38.5, (81, 53): 37.7, (81, 54): 36.8,
    (81, 55): 36.0, (81, 56): 35.2, (81, 57): 34.4, (81, 58): 33.7,
    (81, 59): 32.9, (81, 60): 32.2, (81, 61): 31.5, (81, 62): 30.8,
    (81, 63): 30.1, (81, 64): 29.4, (81, 65): 28.8, (81, 66): 28.1,
    (81, 67): 27.5, (81, 68): 26.9, (81, 69): 26.3, (81, 70): 25.7,
    (81, 71): 21.3,
    # Owner age 82
    (82, 52): 39.0, (82, 53): 38.2, (82, 54): 37.3, (82, 55): 36.5,
    (82, 56): 35.7, (82, 57): 34.9, (82, 58): 34.2, (82, 59): 33.4,
    (82, 60): 32.7, (82, 61): 32.0, (82, 62): 31.3, (82, 63): 30.6,
    (82, 64): 29.9, (82, 65): 29.3, (82, 66): 28.6, (82, 67): 28.0,
    (82, 68): 27.4, (82, 69): 26.8, (82, 70): 26.2, (82, 71): 25.6,
    (82, 72): 20.6,
    # Owner age 83
    (83, 53): 38.7, (83, 54): 37.8, (83, 55): 37.0, (83, 56): 36.2,
    (83, 57): 35.4, (83, 58): 34.7, (83, 59): 33.9, (83, 60): 33.2,
    (83, 61): 32.5, (83, 62): 31.8, (83, 63): 31.1, (83, 64): 30.4,
    (83, 65): 29.8, (83, 66): 29.1, (83, 67): 28.5, (83, 68): 27.9,
    (83, 69): 27.3, (83, 70): 26.7, (83, 71): 26.1, (83, 72): 25.5,
    (83, 73): 19.9,
    # Owner age 84
    (84, 54): 38.3, (84, 55): 37.5, (84, 56): 36.7, (84, 57): 35.9,
    (84, 58): 35.2, (84, 59): 34.4, (84, 60): 33.7, (84, 61): 33.0,
    (84, 62): 32.3, (84, 63): 31.6, (84, 64): 30.9, (84, 65): 30.3,
    (84, 66): 29.6, (84, 67): 29.0, (84, 68): 28.4, (84, 69): 27.8,
    (84, 70): 27.2, (84, 71): 26.6, (84, 72): 26.0, (84, 73): 25.5,
    (84, 74): 19.2,
    # Owner age 85
    (85, 55): 38.0, (85, 56): 37.2, (85, 57): 36.4, (85, 58): 35.7,
    (85, 59): 34.9, (85, 60): 34.2, (85, 61): 33.5, (85, 62): 32.8,
    (85, 63): 32.1, (85, 64): 31.4, (85, 65): 30.8, (85, 66): 30.1,
    (85, 67): 29.5, (85, 68): 28.9, (85, 69): 28.3, (85, 70): 27.7,
    (85, 71): 27.1, (85, 72): 26.5, (85, 73): 26.0, (85, 74): 25.4,
    (85, 75): 18.5,
    # Owner age 86
    (86, 56): 37.7, (86, 57): 36.9, (86, 58): 36.2, (86, 59): 35.4,
    (86, 60): 34.7, (86, 61): 34.0, (86, 62): 33.3, (86, 63): 32.6,
    (86, 64): 31.9, (86, 65): 31.3, (86, 66): 30.6, (86, 67): 30.0,
    (86, 68): 29.4, (86, 69): 28.8, (86, 70): 28.2, (86, 71): 27.6,
    (86, 72): 27.0, (86, 73): 26.5, (86, 74): 25.9, (86, 75): 25.4,
    (86, 76): 17.8,
    # Owner age 87
    (87, 57): 37.4, (87, 58): 36.7, (87, 59): 35.9, (87, 60): 35.2,
    (87, 61): 34.5, (87, 62): 33.8, (87, 63): 33.1, (87, 64): 32.4,
    (87, 65): 31.8, (87, 66): 31.1, (87, 67): 30.5, (87, 68): 29.9,
    (87, 69): 29.3, (87, 70): 28.7, (87, 71): 28.1, (87, 72): 27.5,
    (87, 73): 27.0, (87, 74): 26.4, (87, 75): 25.9, (87, 76): 25.3,
    (87, 77): 17.1,
    # Owner age 88
    (88, 58): 37.2, (88, 59): 36.4, (88, 60): 35.7, (88, 61): 35.0,
    (88, 62): 34.3, (88, 63): 33.6, (88, 64): 32.9, (88, 65): 32.3,
    (88, 66): 31.6, (88, 67): 31.0, (88, 68): 30.4, (88, 69): 29.8,
    (88, 70): 29.2, (88, 71): 28.6, (88, 72): 28.0, (88, 73): 27.5,
    (88, 74): 26.9, (88, 75): 26.4, (88, 76): 25.8, (88, 77): 25.3,
    (88, 78): 16.5,
    # Owner age 89
    (89, 59): 36.9, (89, 60): 36.2, (89, 61): 35.5, (89, 62): 34.8,
    (89, 63): 34.1, (89, 64): 33.4, (89, 65): 32.8, (89, 66): 32.1,
    (89, 67): 31.5, (89, 68): 30.9, (89, 69): 30.3, (89, 70): 29.7,
    (89, 71): 29.1, (89, 72): 28.5, (89, 73): 28.0, (89, 74): 27.4,
    (89, 75): 26.9, (89, 76): 26.3, (89, 77): 25.8, (89, 78): 25.2,
    (89, 79): 15.9,
    # Owner age 90
    (90, 60): 36.7, (90, 61): 36.0, (90, 62): 35.3, (90, 63): 34.6,
    (90, 64): 33.9, (90, 65): 33.3, (90, 66): 32.6, (90, 67): 32.0,
    (90, 68): 31.4, (90, 69): 30.8, (90, 70): 30.2, (90, 71): 29.6,
    (90, 72): 29.0, (90, 73): 28.5, (90, 74): 27.9, (90, 75): 27.4,
    (90, 76): 26.8, (90, 77): 26.3, (90, 78): 25.7, (90, 79): 25.2,
    (90, 80): 15.3,
    # Owner ages 91-100 (subset of key entries)
    (91, 61): 36.5, (91, 65): 33.8, (91, 70): 30.7, (91, 75): 27.9,
    (91, 80): 25.1, (91, 81): 14.8,
    (92, 62): 36.3, (92, 65): 34.3, (92, 70): 31.2, (92, 75): 28.4,
    (92, 80): 25.6, (92, 82): 14.3,
    (93, 63): 36.1, (93, 65): 34.8, (93, 70): 31.7, (93, 75): 28.9,
    (93, 80): 26.1, (93, 83): 13.8,
    (94, 64): 35.9, (94, 65): 35.3, (94, 70): 32.2, (94, 75): 29.4,
    (94, 80): 26.6, (94, 84): 13.3,
    (95, 65): 35.8, (95, 70): 32.7, (95, 75): 29.9, (95, 80): 27.1,
    (95, 85): 12.8,
    (96, 66): 35.6, (96, 70): 33.2, (96, 75): 30.4, (96, 80): 27.6,
    (96, 86): 12.4,
    (97, 67): 35.4, (97, 70): 33.7, (97, 75): 30.9, (97, 80): 28.1,
    (97, 87): 11.9,
    (98, 68): 35.2, (98, 70): 34.2, (98, 75): 31.4, (98, 80): 28.6,
    (98, 88): 11.5,
    (99, 69): 35.0, (99, 70): 34.7, (99, 75): 31.9, (99, 80): 29.1,
    (99, 89): 11.1,
    (100, 70): 35.2, (100, 75): 32.4, (100, 80): 29.6, (100, 90): 10.7,
    # Owner ages 101-110
    (101, 75): 32.9, (101, 80): 30.1, (101, 91): 10.3,
    (102, 75): 33.4, (102, 80): 30.6, (102, 92): 9.9,
    (103, 75): 33.9, (103, 80): 31.1, (103, 93): 9.6,
    (104, 75): 34.4, (104, 80): 31.6, (104, 94): 9.3,
    (105, 75): 34.9, (105, 80): 32.1, (105, 95): 9.0,
    (106, 80): 32.6, (106, 96): 8.7,
    (107, 80): 33.1, (107, 97): 8.4,
    (108, 80): 33.6, (108, 98): 8.1,
    (109, 80): 34.1, (109, 99): 7.8,
    (110, 80): 34.6, (110, 100): 7.5,
}
# fmt: on


# NOTE: RMD calculations use Decimal internally for precision,
# converting to float only at the return boundary for numpy compatibility.
# This is intentional: Decimal provides accuracy, float provides performance.


def qualifies_for_spouse_exception(
    owner_age: int, spouse_age: int, beneficiary_is_spouse: bool
) -> bool:
    """Check if RMD can use Joint Life table (SECURE 2.0 spouse exception).

    Per IRS Publication 590-B, if the sole beneficiary of a traditional IRA
    is the owner's spouse AND the spouse is more than 10 years younger, the
    owner may use the Joint Life and Last Survivor Expectancy Table (Table II)
    instead of the Uniform Lifetime Table (Table III). This produces a larger
    divisor and therefore a smaller RMD.

    Args:
        owner_age: Account owner's age
        spouse_age: Spouse's age
        beneficiary_is_spouse: Whether the sole beneficiary is the spouse

    Returns:
        True if the spouse exception applies
    """
    if not beneficiary_is_spouse:
        return False
    age_difference = owner_age - spouse_age
    return age_difference > 10


def _lookup_joint_life_factor(owner_age: int, spouse_age: int) -> Optional[float]:
    """Look up the Joint Life Expectancy factor for an (owner, spouse) age pair.

    If the exact pair is not in the table, interpolates between the nearest
    available entries for the same owner age. Falls back to None if no
    suitable entries exist.

    Args:
        owner_age: Account owner's age
        spouse_age: Spouse's age

    Returns:
        The distribution period from Table II, or None if unavailable
    """
    exact = JOINT_LIFE_TABLE.get((owner_age, spouse_age))
    if exact is not None:
        return exact

    # Find entries for this owner age and interpolate
    entries = {
        s_age: factor
        for (o_age, s_age), factor in JOINT_LIFE_TABLE.items()
        if o_age == owner_age
    }
    if not entries:
        return None

    sorted_ages = sorted(entries.keys())

    if spouse_age < sorted_ages[0]:
        return entries[sorted_ages[0]]
    if spouse_age > sorted_ages[-1]:
        return entries[sorted_ages[-1]]

    # Linear interpolation between two bracketing entries
    lower_age = max(a for a in sorted_ages if a <= spouse_age)
    upper_age = min(a for a in sorted_ages if a >= spouse_age)
    if lower_age == upper_age:
        return entries[lower_age]

    fraction = (spouse_age - lower_age) / (upper_age - lower_age)
    return entries[lower_age] + fraction * (entries[upper_age] - entries[lower_age])


def get_rmd_start_age(birth_year: int) -> int:
    """Return the RMD start age based on birth year (SECURE 2.0 Act).

    - Born 1950 or earlier: age 72 (original SECURE Act)
    - Born 1951–1959: age 73 (SECURE 2.0 first phase)
    - Born 1960 or later: age 75 (SECURE 2.0 second phase)
    """
    if birth_year >= 1960:
        return 75
    elif birth_year >= 1951:
        return 73
    else:
        return 72


class RMDCalculator:
    """Calculate Required Minimum Distributions from pre-tax accounts."""

    # Default rates - used as fallback if not provided via constructor or method call
    DEFAULT_ANNUAL_RETURN = 0.05
    DEFAULT_INFLATION_RATE = 0.03

    def __init__(
        self,
        birth_year: int = 1960,
        expected_return: float = None,
        inflation_rate: float = None,
        beneficiary_is_spouse: bool = False,
        spouse_birth_year: Optional[int] = None,
    ):
        """
        Initialize RMD calculator.

        SECURE 2.0 Act changed RMD ages:
        - Born 1950 or earlier: RMDs start at 72
        - Born 1951-1959: RMDs start at 73
        - Born 1960 or later: RMDs start at 75

        Spouse exception (IRS Publication 590-B Table II):
        When the sole beneficiary is a spouse more than 10 years younger than
        the account owner, the Joint Life and Last Survivor Expectancy Table
        is used instead of the Uniform Lifetime Table, resulting in smaller RMDs.

        Args:
            birth_year: Year of birth for determining RMD start age
            expected_return: Expected annual return (used as default in projections)
            inflation_rate: Expected inflation rate (used as default in projections)
            beneficiary_is_spouse: Whether the sole beneficiary is the owner's spouse
            spouse_birth_year: Spouse's birth year (required when beneficiary_is_spouse is True)
        """
        if birth_year >= 1960:
            self.rmd_start_age = 75
        elif birth_year >= 1951:
            self.rmd_start_age = 73
        else:
            self.rmd_start_age = 72

        self.birth_year = birth_year
        # Store scenario-aware defaults if provided
        self.expected_return = expected_return
        self.inflation_rate = inflation_rate
        self.beneficiary_is_spouse = beneficiary_is_spouse
        self.spouse_birth_year = spouse_birth_year

    @classmethod
    def from_scenario(cls, scenario) -> "RMDCalculator":
        """
        Create an RMDCalculator from a Scenario object.

        This factory method automatically extracts birth_year, expected_return,
        inflation_rate, and spouse information from the scenario for
        scenario-aware calculations including the spouse exception.

        Args:
            scenario: The retirement scenario

        Returns:
            RMDCalculator configured with scenario values
        """
        from datetime import date

        current_year = date.today().year
        birth_year = current_year - scenario.primary.age

        beneficiary_is_spouse = scenario.spouse is not None
        spouse_birth_year = None
        if scenario.spouse is not None:
            spouse_birth_year = scenario.spouse.birth_date.year

        return cls(
            birth_year=birth_year,
            expected_return=scenario.expected_return,
            inflation_rate=scenario.inflation_rate,
            beneficiary_is_spouse=beneficiary_is_spouse,
            spouse_birth_year=spouse_birth_year,
        )

    def _spouse_age_for_owner_age(self, owner_age: int) -> Optional[int]:
        """Derive the spouse's age from birth years and the owner's current age.

        Args:
            owner_age: The account owner's current age

        Returns:
            The spouse's age, or None if spouse_birth_year is not set
        """
        if self.spouse_birth_year is None:
            return None
        # owner's calendar year = birth_year + owner_age
        owner_calendar_year = self.birth_year + owner_age
        return owner_calendar_year - self.spouse_birth_year

    def get_distribution_period(self, age: int) -> float:
        """
        Get the distribution period for RMD calculation.

        Uses the Joint Life and Last Survivor Expectancy Table (Table II)
        when the spouse exception applies (sole beneficiary is spouse >10
        years younger). Otherwise falls back to the Uniform Lifetime Table
        (Table III).

        Args:
            age: Current age of the account owner

        Returns:
            Distribution period (divisor for RMD calculation)
        """
        if age < self.rmd_start_age:
            return float("inf")  # No RMD required yet

        # Check spouse exception: use Joint Life table if applicable
        if self.beneficiary_is_spouse and self.spouse_birth_year is not None:
            spouse_age = self._spouse_age_for_owner_age(age)
            if spouse_age is not None and qualifies_for_spouse_exception(
                age, spouse_age, self.beneficiary_is_spouse
            ):
                joint_factor = _lookup_joint_life_factor(age, spouse_age)
                if joint_factor is not None:
                    logger.debug(
                        f"Using Joint Life table for owner age {age}, "
                        f"spouse age {spouse_age}: divisor={joint_factor}"
                    )
                    return joint_factor

        # Default: Uniform Lifetime Table
        divisor = UNIFORM_LIFETIME_TABLE.get(age)
        if divisor is None:
            logger.warning(
                f"RMD age {age} exceeds Uniform Lifetime Table range. "
                f"Using minimum divisor from table. Consider capping life expectancy."
            )
            divisor = min(UNIFORM_LIFETIME_TABLE.values())
        return divisor

    def calculate(self, age: int, pretax_balance: float) -> float:
        """
        Calculate RMD for a single year.

        RMD = Prior Year-End Balance / Distribution Period

        Args:
            age: Current age
            pretax_balance: Pre-tax account balance at end of prior year

        Returns:
            Required Minimum Distribution amount
        """
        if age < self.rmd_start_age:
            return 0.0

        divisor = self.get_distribution_period(age)
        return pretax_balance / divisor

    def calculate_vectorized(
        self,
        age: int,
        pretax_balances: NDArray[np.float64],
    ) -> NDArray[np.float64]:
        """
        Calculate RMDs for all simulations.

        Args:
            age: Current age
            pretax_balances: Array of pre-tax balances (n_simulations,)

        Returns:
            Array of RMDs (n_simulations,)
        """
        if age < self.rmd_start_age:
            return np.zeros_like(pretax_balances)

        divisor = self.get_distribution_period(age)
        return pretax_balances / divisor

    def calculate_lifetime_rmds(
        self,
        start_age: int,
        initial_balance: float,
        annual_return: float = None,
        inflation_rate: float = None,
    ) -> list[dict]:
        """
        Project RMDs over remaining lifetime.

        Useful for planning Roth conversions before RMDs start.

        Args:
            start_age: Age to start projection
            initial_balance: Starting pre-tax balance
            annual_return: Assumed annual return (uses instance value or DEFAULT_ANNUAL_RETURN)
            inflation_rate: Assumed inflation rate (uses instance value or DEFAULT_INFLATION_RATE)

        Returns:
            List of dicts with year-by-year RMD projections
        """
        # Use explicit value -> instance value -> class default
        if annual_return is None:
            annual_return = (
                self.expected_return
                if self.expected_return is not None
                else self.DEFAULT_ANNUAL_RETURN
            )
        if inflation_rate is None:
            inflation_rate = (
                self.inflation_rate
                if self.inflation_rate is not None
                else self.DEFAULT_INFLATION_RATE
            )

        from retire.utils.money import to_decimal, to_float, money_round_half_up, Decimal

        projections = []
        balance_d = to_decimal(initial_balance)
        one = Decimal("1")
        return_rate = one + to_decimal(annual_return)
        infl_rate = one + to_decimal(inflation_rate)
        cumulative_inflation_d = one

        for age in range(start_age, 121):
            balance_f = to_float(balance_d)
            rmd = self.calculate(age, balance_f)
            rmd_d = to_decimal(rmd)
            real_rmd = to_float(money_round_half_up(rmd_d / cumulative_inflation_d))

            projections.append(
                {
                    "age": age,
                    "balance": balance_f,
                    "rmd": rmd,
                    "rmd_real": real_rmd,
                    "rmd_rate": to_float(rmd_d / balance_d) if balance_d > 0 else 0,
                }
            )

            balance_d = (balance_d - rmd_d) * return_rate
            cumulative_inflation_d *= infl_rate

            if balance_d <= 0:
                break

        return projections

    def years_until_rmd(self, current_age: int) -> int:
        """Calculate years until RMDs begin."""
        return max(0, self.rmd_start_age - current_age)

    def rmd_as_percentage(self, age: int) -> float:
        """Get RMD as percentage of balance for a given age."""
        if age < self.rmd_start_age:
            return 0.0
        divisor = self.get_distribution_period(age)
        return 1.0 / divisor
