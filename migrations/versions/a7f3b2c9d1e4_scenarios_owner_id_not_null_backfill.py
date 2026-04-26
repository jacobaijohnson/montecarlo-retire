"""scenarios owner_id NOT NULL backfill

Backfill NULL owner_id values to the first user in the database, then
enforce a NOT NULL constraint. A standalone ix_scenarios_owner_id index is
added for queries that filter on owner only (the composite
ix_scenarios_owner_updated already covers owner+updated_at).

Revision ID: a7f3b2c9d1e4
Revises: c1c2c126e975
Create Date: 2026-04-26 05:30:00.000000

"""

from __future__ import annotations

import logging
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7f3b2c9d1e4"
down_revision: str | Sequence[str] | None = "c1c2c126e975"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

logger = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    conn = op.get_bind()

    # 1. Find orphan rows (owner_id IS NULL).
    orphan_result = conn.execute(sa.text("SELECT id FROM scenarios WHERE owner_id IS NULL"))
    orphan_ids = [row[0] for row in orphan_result]

    if orphan_ids:
        # Pick the first user as the fallback owner.
        first_user = conn.execute(
            sa.text("SELECT id FROM users ORDER BY created_at ASC LIMIT 1")
        ).fetchone()

        if first_user is None:
            raise RuntimeError(
                "Cannot backfill scenarios.owner_id: no users exist in the database. "
                "Create at least one user before running this migration."
            )

        fallback_user_id = first_user[0]

        if len(orphan_ids) > 1:
            logger.warning(
                "Backfilling %d orphan scenario(s) (owner_id IS NULL) to user %s. "
                "Review these scenarios manually to confirm correct ownership.",
                len(orphan_ids),
                fallback_user_id,
            )

        conn.execute(
            sa.text("UPDATE scenarios SET owner_id = :uid WHERE owner_id IS NULL"),
            {"uid": fallback_user_id},
        )

    # 2. Enforce NOT NULL constraint.
    #    SQLite does not support ALTER COLUMN directly; we use batch mode.
    with op.batch_alter_table("scenarios", schema=None) as batch_op:
        batch_op.alter_column(
            "owner_id",
            existing_type=sa.String(36),
            nullable=False,
        )

    # 3. Add a standalone index for owner-only queries.
    #    The composite ix_scenarios_owner_updated covers (owner_id, updated_at);
    #    this single-column index supports bare WHERE owner_id = ? lookups.
    op.create_index(
        "ix_scenarios_owner_id",
        "scenarios",
        ["owner_id"],
        unique=False,
    )


def downgrade() -> None:
    # Remove the standalone owner index.
    op.drop_index("ix_scenarios_owner_id", table_name="scenarios")

    # Revert NOT NULL → nullable.
    with op.batch_alter_table("scenarios", schema=None) as batch_op:
        batch_op.alter_column(
            "owner_id",
            existing_type=sa.String(36),
            nullable=True,
        )
