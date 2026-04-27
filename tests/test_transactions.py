"""
Transaction Management Tests

Tests for the transactions module covering:
- Isolation level handling
- Serializable transaction retry logic
- Exponential backoff with jitter
- Ledger transaction validation (Decimal precision)
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from retire.adapters.outbound.postgres.transactions import (
    IsolationLevel,
    LedgerTransaction,
    TransactionManager,
)


@pytest.fixture
def mock_session_factory():
    """Create a mock session factory."""
    session = AsyncMock(spec=AsyncSession)
    session.begin = MagicMock(return_value=AsyncMock())
    session.execute = AsyncMock()
    session.rollback = AsyncMock()

    factory = MagicMock(spec=async_sessionmaker)

    # Make factory callable and return async context manager
    async def create_session():
        return session

    # Setup as async context manager
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = session
    mock_cm.__aexit__.return_value = None
    factory.return_value = mock_cm

    return factory, session


@pytest.fixture
def transaction_manager(mock_session_factory):
    """Create a transaction manager with mock session factory."""
    factory, _ = mock_session_factory
    return TransactionManager(factory)


# TRANSACTION MANAGER TESTS


class TestTransactionManager:
    """Test TransactionManager functionality."""

    def test_initialization(self, transaction_manager):
        """Test TransactionManager initialization."""
        assert transaction_manager.default_isolation == IsolationLevel.READ_COMMITTED
        assert transaction_manager.max_retries == 3
        assert transaction_manager.base_delay_ms == 100
        assert transaction_manager.max_delay_ms == 5000

    def test_calculate_retry_delay_exponential(self, transaction_manager):
        """Test that retry delay increases exponentially on average."""
        # Run multiple times and check the average trend
        delays_1 = [transaction_manager._calculate_retry_delay(1) for _ in range(20)]
        delays_2 = [transaction_manager._calculate_retry_delay(2) for _ in range(20)]
        delays_3 = [transaction_manager._calculate_retry_delay(3) for _ in range(20)]

        avg_1 = sum(delays_1) / len(delays_1)
        avg_2 = sum(delays_2) / len(delays_2)
        avg_3 = sum(delays_3) / len(delays_3)

        # Average delays should follow exponential pattern
        assert avg_1 > 0.1  # At least 100ms base
        assert avg_2 > avg_1  # Delay 2 should be larger on average
        assert avg_3 > avg_2  # Delay 3 should be even larger

    def test_calculate_retry_delay_capped(self, transaction_manager):
        """Test that retry delay is capped at max_delay_ms."""
        # Very high attempt number should still be capped
        delay = transaction_manager._calculate_retry_delay(100)

        # Should be close to max_delay_ms (5 seconds) with jitter
        assert delay <= 6.5  # 5s + 25% jitter
        assert delay >= 3.75  # 5s - 25% jitter (or base)

    def test_calculate_retry_delay_has_jitter(self, transaction_manager):
        """Test that retry delay includes jitter."""
        delays = [transaction_manager._calculate_retry_delay(2) for _ in range(10)]

        # Not all delays should be exactly the same due to jitter
        unique_delays = set(round(d, 6) for d in delays)
        assert len(unique_delays) > 1


class TestSerializableTransaction:
    """Test serializable transaction with retry logic."""

    @pytest.mark.asyncio
    async def test_serializable_transaction_success(self, mock_session_factory):
        """Test successful serializable transaction."""
        factory, session = mock_session_factory

        # Setup proper async context managers
        begin_cm = AsyncMock()
        begin_cm.__aenter__.return_value = None
        begin_cm.__aexit__.return_value = None
        session.begin.return_value = begin_cm

        tx_manager = TransactionManager(factory)

        # The context manager should work
        executed = False
        async with tx_manager.serializable_transaction() as sess:
            executed = True
            assert sess is session

        assert executed

    @pytest.mark.asyncio
    async def test_serializable_transaction_retry_on_conflict(self, mock_session_factory):
        """Test retry on serialization conflict."""
        factory, session = mock_session_factory

        # Create a mock PostgreSQL error
        pg_error = MagicMock()
        pg_error.pgcode = "40001"  # serialization_failure

        op_error = OperationalError("serialization failure", None, pg_error)
        op_error.orig = pg_error

        # Track call count
        call_count = 0

        # Create context managers that fail first two times, then succeed
        def create_begin_cm():
            nonlocal call_count
            call_count += 1

            cm = MagicMock()
            if call_count <= 2:
                # Use a sync MagicMock that raises on __aenter__
                async def raise_error(self):
                    raise op_error

                cm.__aenter__ = raise_error
            else:

                async def success(self):
                    return None

                cm.__aenter__ = success

            async def exit_ok(self, *args):
                return None

            cm.__aexit__ = exit_ok
            return cm

        session.begin = create_begin_cm

        tx_manager = TransactionManager(factory)
        tx_manager.base_delay_ms = 1  # Speed up test

        # Should succeed after retries
        async with tx_manager.serializable_transaction() as sess:
            pass

        assert call_count == 3  # Two failures + one success

    @pytest.mark.asyncio
    async def test_serializable_transaction_max_retries_exceeded(self, mock_session_factory):
        """Test that we raise after max retries."""
        factory, session = mock_session_factory

        # Create a mock PostgreSQL error
        pg_error = MagicMock()
        pg_error.pgcode = "40001"  # serialization_failure

        op_error = OperationalError("serialization failure", None, pg_error)
        op_error.orig = pg_error

        # Create context manager that always fails
        def create_begin_cm():
            cm = MagicMock()

            async def raise_error(self):
                raise op_error

            cm.__aenter__ = raise_error

            async def exit_ok(self, *args):
                return None

            cm.__aexit__ = exit_ok
            return cm

        session.begin = create_begin_cm

        tx_manager = TransactionManager(factory)
        tx_manager.base_delay_ms = 1  # Speed up test

        with pytest.raises(OperationalError):
            async with tx_manager.serializable_transaction() as sess:
                pass

    @pytest.mark.asyncio
    async def test_serializable_transaction_non_serialization_error(self, mock_session_factory):
        """Test that non-serialization errors are not retried."""
        factory, session = mock_session_factory

        # Create a different PostgreSQL error
        pg_error = MagicMock()
        pg_error.pgcode = "23505"  # unique_violation (not a serialization error)

        op_error = OperationalError("unique violation", None, pg_error)
        op_error.orig = pg_error

        call_count = 0

        def create_begin_cm():
            nonlocal call_count
            call_count += 1

            cm = MagicMock()

            async def raise_error(self):
                raise op_error

            cm.__aenter__ = raise_error

            async def exit_ok(self, *args):
                return None

            cm.__aexit__ = exit_ok
            return cm

        session.begin = create_begin_cm

        tx_manager = TransactionManager(factory)

        with pytest.raises(OperationalError):
            async with tx_manager.serializable_transaction() as sess:
                pass

        # Should only try once for non-serialization errors
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_serializable_transaction_retry_disabled(self, mock_session_factory):
        """Test with retry disabled."""
        factory, session = mock_session_factory

        # Create a serialization error
        pg_error = MagicMock()
        pg_error.pgcode = "40001"

        op_error = OperationalError("serialization failure", None, pg_error)
        op_error.orig = pg_error

        call_count = 0

        def create_begin_cm():
            nonlocal call_count
            call_count += 1

            cm = MagicMock()

            async def raise_error(self):
                raise op_error

            cm.__aenter__ = raise_error

            async def exit_ok(self, *args):
                return None

            cm.__aexit__ = exit_ok
            return cm

        session.begin = create_begin_cm

        tx_manager = TransactionManager(factory)

        with pytest.raises(OperationalError):
            async with tx_manager.serializable_transaction(retry_on_conflict=False) as sess:
                pass

        # Should only try once when retry is disabled
        assert call_count == 1


# LEDGER TRANSACTION TESTS


class TestLedgerTransaction:
    """Test LedgerTransaction with Decimal precision."""

    @pytest.fixture
    def mock_session(self):
        """Create a mock session."""
        return AsyncMock(spec=AsyncSession)

    def test_ledger_add_entry(self, mock_session):
        """Test adding entries to ledger transaction."""
        ledger = LedgerTransaction(mock_session)

        ledger.add_entry("acc1", 100.00, "debit", "Test debit")
        ledger.add_entry("acc2", 100.00, "credit", "Test credit")

        assert len(ledger.entries) == 2
        assert ledger.entries[0]["amount"] == Decimal("100.00")
        assert ledger.entries[1]["amount"] == Decimal("100.00")

    def test_ledger_debit_credit_helpers(self, mock_session):
        """Test debit() and credit() helper methods."""
        ledger = LedgerTransaction(mock_session)

        ledger.debit("acc1", 50.00, "Debit entry")
        ledger.credit("acc2", 50.00, "Credit entry")

        assert ledger.entries[0]["entry_type"] == "debit"
        assert ledger.entries[1]["entry_type"] == "credit"

    def test_ledger_validate_balanced(self, mock_session):
        """Test validation passes for balanced ledger."""
        ledger = LedgerTransaction(mock_session)

        ledger.debit("acc1", 100.00, "Debit")
        ledger.credit("acc2", 100.00, "Credit")

        assert ledger.validate() is True

    def test_ledger_validate_unbalanced(self, mock_session):
        """Test validation fails for unbalanced ledger."""
        ledger = LedgerTransaction(mock_session)

        ledger.debit("acc1", 100.00, "Debit")
        ledger.credit("acc2", 50.00, "Credit")  # Doesn't match!

        assert ledger.validate() is False

    def test_ledger_decimal_precision(self, mock_session):
        """Test that Decimal precision handles currency correctly."""
        ledger = LedgerTransaction(mock_session)

        # These floats are problematic in binary: 0.1 + 0.2 != 0.3
        ledger.debit("acc1", 0.10, "Part 1")
        ledger.debit("acc1", 0.20, "Part 2")
        ledger.credit("acc2", 0.30, "Total")

        # With Decimal, this should be exactly balanced
        assert ledger.validate() is True

    def test_ledger_negative_amounts_converted(self, mock_session):
        """Test that negative amounts are converted to absolute values."""
        ledger = LedgerTransaction(mock_session)

        ledger.add_entry("acc1", -100.00, "debit", "Negative input")

        assert ledger.entries[0]["amount"] == Decimal("100.00")

    def test_ledger_validate_multiple_entries(self, mock_session):
        """Test validation with multiple entries."""
        ledger = LedgerTransaction(mock_session)

        ledger.debit("acc1", 50.00, "Debit 1")
        ledger.debit("acc2", 30.00, "Debit 2")
        ledger.debit("acc3", 20.00, "Debit 3")
        ledger.credit("acc4", 100.00, "Credit total")

        assert ledger.validate() is True

    def test_ledger_already_committed(self, mock_session):
        """Test that entries cannot be added after commit."""
        ledger = LedgerTransaction(mock_session)
        ledger._committed = True

        with pytest.raises(ValueError, match="already committed"):
            ledger.add_entry("acc1", 100.00, "debit", "Test")

    @pytest.mark.asyncio
    async def test_ledger_commit_unbalanced_fails(self, mock_session):
        """Test that commit fails for unbalanced ledger."""
        ledger = LedgerTransaction(mock_session)

        ledger.debit("acc1", 100.00, "Debit")
        ledger.credit("acc2", 50.00, "Credit")  # Unbalanced

        with pytest.raises(ValueError, match="does not balance"):
            await ledger.commit()

    @pytest.mark.asyncio
    @pytest.mark.xfail(
        reason="Ledger persistence not implemented; commit() raises NotImplementedError",
        strict=False,
    )
    async def test_ledger_commit_empty_fails(self, mock_session):
        """Test that commit fails for empty ledger."""
        ledger = LedgerTransaction(mock_session)

        with pytest.raises(ValueError, match="Cannot commit empty"):
            await ledger.commit()

    @pytest.mark.asyncio
    @pytest.mark.xfail(
        reason="Ledger persistence not implemented; commit() raises NotImplementedError",
        strict=False,
    )
    async def test_ledger_commit_success(self, mock_session):
        """Test successful ledger commit."""
        ledger = LedgerTransaction(mock_session)

        ledger.debit("acc1", 100.00, "Debit")
        ledger.credit("acc2", 100.00, "Credit")

        tx_id = await ledger.commit()

        assert tx_id is not None
        assert ledger._committed is True

    def test_ledger_to_decimal_float(self, mock_session):
        """Test _to_decimal with float input."""
        ledger = LedgerTransaction(mock_session)

        result = ledger._to_decimal(123.456)

        assert result == Decimal("123.46")  # Rounded to 2 decimal places

    def test_ledger_to_decimal_decimal(self, mock_session):
        """Test _to_decimal with Decimal input."""
        ledger = LedgerTransaction(mock_session)

        result = ledger._to_decimal(Decimal("123.456789"))

        assert result == Decimal("123.46")  # Rounded to 2 decimal places

    def test_ledger_money_precision_constant(self, mock_session):
        """Test MONEY_PRECISION constant."""
        assert Decimal("0.01") == LedgerTransaction.MONEY_PRECISION


# ISOLATION LEVEL TESTS


class TestIsolationLevel:
    """Test IsolationLevel enum."""

    def test_isolation_level_values(self):
        """Test isolation level enum values."""
        assert IsolationLevel.READ_COMMITTED.value == "READ COMMITTED"
        assert IsolationLevel.REPEATABLE_READ.value == "REPEATABLE READ"
        assert IsolationLevel.SERIALIZABLE.value == "SERIALIZABLE"

    def test_isolation_level_is_string(self):
        """Test that isolation levels are strings (inherit from str)."""
        assert isinstance(IsolationLevel.READ_COMMITTED, str)
        # The value is what we use for SQL, which is accessible via .value
        assert IsolationLevel.SERIALIZABLE.value == "SERIALIZABLE"
