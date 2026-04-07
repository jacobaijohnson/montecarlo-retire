"""
Application-wide constants for the Monte Carlo Retire.

Includes SEC/FINRA-compliant disclaimer text (REQ-015) and other
shared constants that do not belong in configuration.
"""

# ---------------------------------------------------------------------------
# REQ-015: SEC / FINRA Compliance Disclaimer
# ---------------------------------------------------------------------------
# This disclaimer must appear on every page that displays financial
# projections, simulation results, or investment-related recommendations.
# It satisfies the "not financial advice" and "no guarantee" requirements
# per SEC Rule 206(4)-1 and FINRA Rule 2210.
# ---------------------------------------------------------------------------

DISCLAIMER_TEXT = (
    "IMPORTANT DISCLOSURE: This retirement planning tool is provided for "
    "educational and informational purposes only and does not constitute "
    "financial advice, investment advice, tax advice, or legal advice. "
    "The projections, simulations, and analyses presented are based on "
    "mathematical models and historical data, and there is no guarantee "
    "that actual results will match the projections shown. Past performance "
    "does not guarantee future results. All investments involve risk, "
    "including the possible loss of principal. The tool does not take into "
    "account your complete financial situation and should not be relied upon "
    "as a primary basis for investment decisions. You should consult with a "
    "qualified financial advisor, tax professional, or legal counsel before "
    "making any financial decisions. The creators and operators of this tool "
    "are not registered investment advisors, broker-dealers, or financial "
    "planners, and assume no liability for financial decisions made based on "
    "the information provided herein."
)

# Short version for inline use (e.g., chart footers)
DISCLAIMER_SHORT = (
    "For educational purposes only. Not financial advice. "
    "No guarantee of results. Consult a qualified financial advisor."
)
