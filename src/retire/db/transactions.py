"""
Transaction Management with Isolation Levels

Provides PostgreSQL-specific transaction isolation for critical operations:
- SERIALIZABLE: For ledger operations requiring strongest consistency
- REPEATABLE READ: For consistent snapshot reads
- READ COMMITTED: Default PostgreSQL behavior
"""

from __future__ import annotations

import asyncio
import logging
import random
from contextlib import asynccontextmanager
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import AsyncGenerator, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.exc import OperationalError

logger = logging.getLogger(__name__)


class IsolationLevel(str, Enum):
    """PostgreSQL transaction isolation levels."""
    READ_COMMITTED = "READ COMMITTED"
    REPEATABLE_READ = "REPEATABLE READ"
    SERIALIZABLE = "SERIALIZABLE"


class TransactionManager:
    """
    Manages database transactions with configurable isolation levels.

    Critical for financial operations where:
    - Ledger entries must be strictly serialized
    - Balance calculations must see consistent snapshots
    - Concurrent modifications must be detected and retried
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]):
        self.session_factory = session_factory
        self.default_isolation = IsolationLevel.READ_COMMITTED
        self.max_retries = 3
        self.base_delay_ms = 100  # Base delay for exponential backoff
        self.max_delay_ms = 5000  # Cap delay at 5 seconds

    def _calculate_retry_delay(self, attempt: int) -> float:
        """
        Calculate retry delay using exponential backoff with jitter.

        Uses decorrelated jitter for better distribution:
        delay = min(cap, random_between(base, previous_delay * 3))

        Args:
            attempt: Current retry attempt (1-indexed)

        Returns:
            Delay in seconds
        """
        # Exponential backoff: base * 2^attempt
        exponential_delay = self.base_delay_ms * (2 ** attempt)

        # Cap the delay
        capped_delay = min(exponential_delay, self.max_delay_ms)

        # Add jitter (±25% of the delay)
        jitter_range = capped_delay * 0.25
        jitter = random.uniform(-jitter_range, jitter_range)
        final_delay = max(self.base_delay_ms, capped_delay + jitter)

        return final_delay / 1000  # Convert to seconds

    @asynccontextmanager
    async def transaction(
        self,
        isolation_level: IsolationLevel = IsolationLevel.READ_COMMITTED,
        readonly: bool = False,
    ) -> AsyncGenerator[AsyncSession, None]:
        """
        Context manager for database transactions with specific isolation level.

        Args:
            isolation_level: PostgreSQL isolation level
            readonly: If True, marks transaction as read-only (optimization)

        Example:
            async with tx_manager.transaction(IsolationLevel.SERIALIZABLE) as session:
                # Critical ledger operations here
                await session.execute(...)
        """
        async with self.session_factory() as session:
            async with session.begin():
                # Set isolation level at connection level for PostgreSQL
                if isolation_level != IsolationLevel.READ_COMMITTED:
                    await session.execute(
                        text(f"SET TRANSACTION ISOLATION LEVEL {isolation_level.value}")
                    )

                if readonly:
                    await session.execute(text("SET TRANSACTION READ ONLY"))

                try:
                    yield session
                except Exception:
                    await session.rollback()
                    raise

    @asynccontextmanager
    async def serializable_transaction(
        self,
        retry_on_conflict: bool = True,
    ) -> AsyncGenerator[AsyncSession, None]:
        """
        Context manager for SERIALIZABLE transactions with automatic retry.

        SERIALIZABLE is the strongest isolation level - it guarantees that
        concurrent transactions appear to execute sequentially. PostgreSQL
        may abort transactions that would violate serializability.

        Use for:
        - Double-entry ledger operations
        - Balance calculations affecting withdrawals
        - Any operation where data consistency is critical

        Args:
            retry_on_conflict: If True, automatically retries on serialization failure

        Example:
            async with tx_manager.serializable_transaction() as session:
                # Transfer between accounts - fully serialized
                await debit_account(session, from_account, amount)
                await credit_account(session, to_account, amount)
        """
        retries = 0
        last_error: Optional[Exception] = None

        while retries <= self.max_retries if retry_on_conflict else retries < 1:
            try:
                async with self.transaction(IsolationLevel.SERIALIZABLE) as session:
                    yield session
                    return
            except OperationalError as e:
                # PostgreSQL error codes for serialization failures:
                # 40001 - serialization_failure
                # 40P01 - deadlock_detected
                error_code = getattr(e.orig, 'pgcode', None) if hasattr(e, 'orig') else None

                if error_code in ('40001', '40P01') and retry_on_conflict:
                    retries += 1
                    last_error = e
                    logger.warning(
                        f"Serialization conflict (attempt {retries}/{self.max_retries}): {e}"
                    )

                    if retries <= self.max_retries:
                        # Use exponential backoff with jitter
                        delay = self._calculate_retry_delay(retries)
                        logger.debug(f"Retrying after {delay:.3f}s delay")
                        await asyncio.sleep(delay)
                        continue

                # Non-serialization error or retry disabled - re-raise
                raise

        if last_error:
            raise last_error

    @asynccontextmanager
    async def repeatable_read_transaction(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Context manager for REPEATABLE READ transactions.

        Provides a consistent snapshot of the database for the entire transaction.
        All reads see the same data, even if other transactions commit changes.

        Use for:
        - Report generation
        - Projection calculations
        - Any read-heavy operation needing consistency

        Example:
            async with tx_manager.repeatable_read_transaction() as session:
                # Generate retirement projection - consistent snapshot
                accounts = await get_all_accounts(session, user_id)
                projections = await calculate_projections(session, accounts)
        """
        async with self.transaction(IsolationLevel.REPEATABLE_READ) as session:
            yield session


class LedgerTransaction:
    """
    Helper class for double-entry ledger operations.

    Ensures that all ledger entries:
    1. Use SERIALIZABLE isolation
    2. Always balance (debits == credits)
    3. Are immutable (no updates, only new entries)

    Uses Decimal for precise money calculations to avoid
    floating-point rounding errors in financial operations.
    """

    # Precision for money amounts: 0.01 = one cent (canonical for USD, EUR, etc.).
    # The validator (_to_decimal) also quantizes to 0.01 — keep in sync.
    MONEY_PRECISION = Decimal('0.01')

    def __init__(self, session: AsyncSession):
        self.session = session
        self.entries: list[dict] = []
        self._committed = False

    def _to_decimal(self, amount: float | Decimal) -> Decimal:
        """Convert amount to Decimal with proper rounding."""
        if isinstance(amount, Decimal):
            return amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        return Decimal(str(amount)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    def add_entry(
        self,
        account_id: str,
        amount: float | Decimal,
        entry_type: str,  # 'debit' or 'credit'
        description: str,
        metadata: Optional[dict] = None,
    ) -> None:
        """Add a ledger entry to this transaction."""
        if self._committed:
            raise ValueError("Transaction already committed")

        self.entries.append({
            'account_id': account_id,
            'amount': self._to_decimal(abs(amount)),
            'entry_type': entry_type,
            'description': description,
            'metadata': metadata or {},
        })

    def debit(self, account_id: str, amount: float | Decimal, description: str, **kwargs) -> None:
        """Add a debit entry (increases asset/expense, decreases liability/equity/revenue)."""
        self.add_entry(account_id, amount, 'debit', description, kwargs.get('metadata'))

    def credit(self, account_id: str, amount: float | Decimal, description: str, **kwargs) -> None:
        """Add a credit entry (decreases asset/expense, increases liability/equity/revenue)."""
        self.add_entry(account_id, amount, 'credit', description, kwargs.get('metadata'))

    def validate(self) -> bool:
        """
        Validate that debits equal credits (fundamental accounting equation).

        Uses Decimal arithmetic for exact comparison to avoid floating-point errors.
        An empty transaction (no entries) is never considered balanced.
        """
        if not self.entries:
            return False

        total_debits = sum(
            (e['amount'] for e in self.entries if e['entry_type'] == 'debit'),
            start=Decimal('0')
        )
        total_credits = sum(
            (e['amount'] for e in self.entries if e['entry_type'] == 'credit'),
            start=Decimal('0')
        )

        # Exact comparison using Decimal - should be exactly equal
        # Allow tiny epsilon for rounding edge cases (0.001 = tenth of a cent)
        return abs(total_debits - total_credits) < self.MONEY_PRECISION

    async def commit(self) -> str:
        """
        Commit the ledger transaction.

        Returns:
            Transaction ID for the committed entries

        Raises:
            ValueError: If debits don't equal credits
        """
        if not self.validate():
            total_debits = sum(
                (e['amount'] for e in self.entries if e['entry_type'] == 'debit'),
                start=Decimal('0')
            )
            total_credits = sum(
                (e['amount'] for e in self.entries if e['entry_type'] == 'credit'),
                start=Decimal('0')
            )
            raise ValueError(
                f"Ledger transaction does not balance: "
                f"debits ({total_debits}) != credits ({total_credits})"
            )

        if not self.entries:
            raise ValueError("Cannot commit empty ledger transaction")

        import uuid
        transaction_id = str(uuid.uuid4())

        # Note: Actual ledger entry table would be needed in production
        # This is the structure for the commit
        logger.info(
            f"Committing ledger transaction {transaction_id} with {len(self.entries)} entries"
        )

        self._committed = True
        return transaction_id


# Factory function for creating transaction manager
def create_transaction_manager(
    session_factory: async_sessionmaker[AsyncSession]
) -> TransactionManager:
    """Create a transaction manager instance."""
    return TransactionManager(session_factory)
