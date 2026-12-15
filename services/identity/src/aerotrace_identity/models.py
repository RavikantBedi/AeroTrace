"""Identity-service persistence models.

Own database (``identity_db``). No table here is read or written by another service.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aerotrace_shared.db import (
    Base,
    JsonType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Role(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A named role (ADMIN, ENGINEER, VIEWER, ...)."""

    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(200), nullable=False, default="")


class UserRole(UUIDPrimaryKeyMixin, Base):
    """Association between a user and a role (many-to-many)."""

    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role_id", name="uq_user_roles_user_role"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True
    )


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A user account with an Argon2 password hash and one or more roles."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(256), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_superuser: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    roles: Mapped[list[Role]] = relationship(secondary="user_roles", lazy="selectin")

    @property
    def role_names(self) -> list[str]:
        return sorted({role.name for role in self.roles})


class RefreshToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A hashed, rotating opaque refresh token."""

    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)


class ServiceClient(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A machine client used for the client_credentials grant."""

    __tablename__ = "service_clients"

    client_id: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    hashed_secret: Mapped[str] = mapped_column(String(256), nullable=False)
    roles: Mapped[list[str]] = mapped_column(JsonType, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


__all__ = ["RefreshToken", "Role", "ServiceClient", "User", "UserRole"]


def model_metadata() -> Any:
    """Return the metadata holding every identity table (for Alembic)."""
    return Base.metadata
