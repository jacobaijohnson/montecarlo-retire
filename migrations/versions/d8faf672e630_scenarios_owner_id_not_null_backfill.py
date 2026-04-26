"""scenarios.owner_id NOT NULL + backfill

Revision ID: d8faf672e630
Revises: c1c2c126e975
Create Date: 2026-04-25 17:18:39.442726

Strategy
--------
1. Backfill: any scenario row whose owner_id IS NULL is assigned to the
   earliest-created user in the users table.  If there is more than one
   orphaned row a WARNING is logged so operators can review ownership manually.
2. Add NOT NULL constraint on scenarios.owner_id.
3. Add index ix_scenarios_owner_id if it is not already present (the model
   has index=True; this migration makes the index explicit for databases that
   don't derive it from the ForeignKey alone).

Downgrade
---------
Drops the NOT NULL constraint (sets nullable=True) and drops the index.
"""

from typing import Sequence, Union
import logging

from alembic import op
import sqlalchemy as sa


logger = logging.getLogger("alembic.env")

# revision identifiers, used by Alembic.
revision: str = "d8faf672e630"
down_revision: Union[str, Sequence[str], None] = "c1c2c126e975"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    conn = op.get_bind()

    # ------------------------------------------------------------------
    # Step 1: Backfill orphaned scenarios (owner_id IS NULL)
    # ------------------------------------------------------------------
    # Find the first (earliest-created) user to receive orphaned scenarios.
    first_user = conn.execute(
        sa.text("SELECT id FROM users ORDER BY created_at ASC, id ASC LIMIT 1")
    ).fetchone()

    if first_user is not None:
        first_user_id = first_user[0]

        # Count orphaned rows so we can warn operators.
        orphan_count = conn.execute(
            sa.text("SELECT COUNT(*) FROM scenarios WHERE owner_id IS NULL")
        ).scalar()

        if orphan_count and orphan_count > 0:
            if orphan_count > 1:
                logger.warning(
                    "OWNER-BACKFILL: %d scenario row(s) have NULL owner_id. "
                    "Assigning all to first user '%s'. "
                    "Review original ownership manually if needed.",
                    orphan_count,
                    first_user_id,
                )
            conn.execute(
                sa.text("UPDATE scenarios SET owner_id = :uid WHERE owner_id IS NULL"),
                {"uid": first_user_id},
            )
    else:
        # No users exist — if there are orphaned scenarios we cannot backfill.
        # Delete them rather than violating the NOT NULL constraint.
        orphan_count = conn.execute(
            sa.text("SELECT COUNT(*) FROM scenarios WHERE owner_id IS NULL")
        ).scalar()
        if orphan_count and orphan_count > 0:
            logger.warning(
                "OWNER-BACKFILL: %d orphaned scenario(s) found but no users exist. "
                "Deleting orphaned rows to allow NOT NULL constraint.",
                orphan_count,
            )
            conn.execute(sa.text("DELETE FROM scenarios WHERE owner_id IS NULL"))

    # ------------------------------------------------------------------
    # Step 2: Enforce NOT NULL on scenarios.owner_id
    # ------------------------------------------------------------------
    with op.batch_alter_table("scenarios") as batch_op:
        batch_op.alter_column(
            "owner_id",
            existing_type=sa.String(36),
            nullable=False,
        )

    # ------------------------------------------------------------------
    # Step 3: Add index ix_scenarios_owner_id (skip if already present)
    # ------------------------------------------------------------------
    inspector = sa.inspect(conn)
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("scenarios")}
    if "ix_scenarios_owner_id" not in existing_indexes:
        with op.batch_alter_table("scenarios") as batch_op:
            batch_op.create_index("ix_scenarios_owner_id", ["owner_id"])


def downgrade() -> None:
    """Downgrade schema."""
    # Drop index if present
    inspector = sa.inspect(op.get_bind())
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("scenarios")}
    if "ix_scenarios_owner_id" in existing_indexes:
        with op.batch_alter_table("scenarios") as batch_op:
            batch_op.drop_index("ix_scenarios_owner_id")

    # Restore nullable=True
    with op.batch_alter_table("scenarios") as batch_op:
        batch_op.alter_column(
            "owner_id",
            existing_type=sa.String(36),
            nullable=True,
        )
