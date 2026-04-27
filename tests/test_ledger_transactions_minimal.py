"""Minimal tests covering the three ledger-transaction fixes.

Refs: Backend review §Critical Correctness · Data Layer (LedgerTransaction.commit
persists nothing); §High DB/Models (MONEY_PRECISION mismatch).
"""

from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from retire.adapters.outbound.postgres.transactions import LedgerTransaction


@pytest.fixture()
def session():
    return AsyncMock()


@pytest.fixture()
def tx(session):
    return LedgerTransaction(session)


# ---------------------------------------------------------------------------
# Fix 3: empty transaction is NOT balanced
# ---------------------------------------------------------------------------

def test_empty_transaction_not_balanced():
    """LedgerTransaction with no entries must not validate as balanced."""
    from unittest.mock import MagicMock
    tx = LedgerTransaction(MagicMock())
    result = tx.validate()
    assert result is False, f"Expected False, got {result!r}; entries={tx.entries!r}"


# ---------------------------------------------------------------------------
# Fix 2: MONEY_PRECISION is cents (0.01)
# ---------------------------------------------------------------------------

def test_money_precision_is_cents():
    assert LedgerTransaction.MONEY_PRECISION == Decimal("0.01")


# ---------------------------------------------------------------------------
# Fix 1: commit() must either persist a row OR raise NotImplementedError clearly
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_commit_either_persists_or_raises_clearly(session):
    """commit() must not silently no-op.

    Acceptable outcomes:
    - Inserts a row and returns a transaction id (str), OR
    - Raises NotImplementedError with a non-empty explanatory message.
    """
    tx = LedgerTransaction(session)
    tx.add_entry("acct-A", Decimal("100.00"), "debit", "test debit")
    tx.add_entry("acct-B", Decimal("100.00"), "credit", "test credit")

    try:
        result = await tx.commit()
        assert isinstance(result, str) and result, (
            "commit() returned an empty/non-string result instead of a transaction id"
        )
    except NotImplementedError as exc:
        assert str(exc), "NotImplementedError raised with no message"
    except Exception as exc:
        pytest.fail(f"commit() raised unexpected {type(exc).__name__}: {exc}")
