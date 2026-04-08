"""
Admin Account Seeding

Automatically creates and promotes the admin account on first boot
using ADMIN_EMAIL and ADMIN_PASSWORD environment variables.

This follows the same pattern as Gitea, Portainer, and Nextcloud:
the container reads env vars and seeds the admin so users can log in
immediately without a manual signup step.

Idempotent: safe to call on every startup. If the admin already exists,
this is a no-op.
"""

from __future__ import annotations

import logging
import os

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from retire.db.models import UserORM

logger = logging.getLogger(__name__)


async def seed_admin(session: AsyncSession) -> None:
    """
    Seed the admin account from environment variables.

    Behavior:
    - If ADMIN_EMAIL or ADMIN_PASSWORD are not set, skip silently.
    - If a user with ADMIN_EMAIL already exists, ensure they have
      owner/admin role (in case they were downgraded).
    - If no users exist at all, create the admin as "owner".
    - If other users exist but no admin email match, create the
      admin as "admin".
    - Idempotent: safe to run on every startup.
    """
    admin_email = os.environ.get("ADMIN_EMAIL", "").strip()
    admin_password = os.environ.get("ADMIN_PASSWORD", "").strip()

    if not admin_email or not admin_password:
        logger.debug("[seed-admin] ADMIN_EMAIL or ADMIN_PASSWORD not set, skipping seed")
        return

    admin_email = admin_email.lower()

    # Check if admin account already exists
    result = await session.execute(
        select(UserORM).where(UserORM.email == admin_email)
    )
    existing_user = result.scalar_one_or_none()

    if existing_user:
        # Ensure the admin has the right role (owner or admin)
        if existing_user.role not in ("owner", "admin"):
            logger.info(f"[seed-admin] Promoting existing user {admin_email} to admin")
            existing_user.role = "admin"
            existing_user.is_active = True
            await session.flush()
        else:
            logger.info(f"[seed-admin] Admin account already exists: {admin_email} (role={existing_user.role})")
        return

    # Check if this is the very first user (becomes owner)
    user_count = await session.execute(select(func.count()).select_from(UserORM))
    count = user_count.scalar() or 0
    role = "owner" if count == 0 else "admin"

    # Hash the password using the auth service
    from retire.auth.service import get_auth_service
    auth_service = get_auth_service()
    hashed_password = auth_service.hash_password(admin_password)

    # Create the admin user
    admin_user = UserORM(
        email=admin_email,
        display_name=os.environ.get("ADMIN_NAME", "Admin"),
        hashed_password=hashed_password,
        role=role,
        provider="local",
        is_active=True,
        is_verified=True,  # Admin is pre-verified
    )

    session.add(admin_user)
    await session.flush()
    await session.refresh(admin_user)

    logger.info(f"[seed-admin] Created admin account: {admin_email} (id={admin_user.id}, role={role})")
