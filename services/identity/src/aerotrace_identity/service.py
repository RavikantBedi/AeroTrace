"""Identity business logic: authentication, token issuance, refresh, bootstrap."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from aerotrace_events import Domain, EventEnvelope, new_event, topic_for
from aerotrace_shared.outbox import add_event
from aerotrace_shared.security import encode_access_token, permissions_for_roles

from . import repository as repo
from . import security
from .models import User
from .settings import IdentitySettings

ADMIN_ROLE = "ADMIN"
DEFAULT_ROLE = "VIEWER"

ALL_ROLES: tuple[tuple[str, str], ...] = (
    ("ADMIN", "Full administrative access"),
    ("ENGINEER", "Engineering: vehicles and configurations"),
    ("TEST_ENGINEER", "Test campaigns and flight logs"),
    ("PILOT", "Flight operations"),
    ("PRODUCTION", "Production and BOM"),
    ("QUALITY", "Quality and NCR/CAPA"),
    ("MANAGER", "Programme management"),
    ("ANALYST", "Data analysis and reporting"),
    ("VIEWER", "Read-only access"),
)


def _aware(value: datetime | None) -> datetime | None:
    """Return a timezone-aware datetime. Postgres stores tz-aware; SQLite (tests) does not."""
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


@dataclass(slots=True)
class TokenPair:
    """An access token plus (optionally) a rotating refresh token."""

    access_token: str
    refresh_token: str | None
    expires_in: int
    scope: str


class AuthService:
    """Coordinates authentication and token lifecycle for the identity service."""

    def __init__(self, settings: IdentitySettings) -> None:
        self._settings = settings
        self._private_key: bytes | None = None

    def _load_private_key(self) -> bytes:
        if self._private_key is None:
            path = Path(self._settings.jwt_private_key_path)
            if not path.is_file():
                raise RuntimeError(
                    f"JWT private key not found at {path}. Run scripts/gen_dev_keys.py first."
                )
            self._private_key = path.read_bytes()
        return self._private_key

    # --- helpers -----------------------------------------------------------

    def _stage_event(
        self,
        session: AsyncSession,
        *,
        event_type: str,
        payload: dict[str, Any],
        partition_key: str | None = None,
    ) -> EventEnvelope:
        """Write an event to the transactional outbox inside the caller's transaction."""
        envelope = new_event(
            event_type=event_type,
            producer=self._settings.service_name,
            payload=payload,
        )
        add_event(
            session,
            envelope,
            topic=topic_for(Domain.IDENTITY),
            partition_key=partition_key,
        )
        return envelope

    def _access_token(self, *, subject: str, roles: list[str], email: str | None) -> tuple[str, int]:
        permissions = permissions_for_roles(roles)
        token = encode_access_token(
            private_key_pem=self._load_private_key(),
            issuer=self._settings.jwt_issuer,
            audience=self._settings.jwt_audience,
            subject=subject,
            roles=roles,
            permissions=permissions,
            ttl_seconds=self._settings.access_token_ttl_seconds,
            key_id=self._settings.jwt_key_id,
            email=email,
        )
        return token, self._settings.access_token_ttl_seconds

    # --- authentication ----------------------------------------------------

    async def authenticate(
        self,
        session: AsyncSession,
        *,
        email: str,
        password: str,
        ip_address: str | None = None,
    ) -> User | None:
        user = await repo.get_user_by_email(session, email)
        if user is None or not user.is_active or not security.verify_password(
            user.hashed_password, password
        ):
            self._stage_event(
                session,
                event_type="identity.user.login_failed",
                payload={
                    "email_attempted": email,
                    "reason": "invalid_credentials",
                    "failed_at": datetime.now(UTC).isoformat(),
                    "ip_address": ip_address,
                },
            )
            await session.commit()
            return None
        user.last_login_at = datetime.now(UTC)
        self._stage_event(
            session,
            event_type="identity.user.login_succeeded",
            payload={
                "user_id": str(user.id),
                "email": user.email,
                "role": (user.role_names or [DEFAULT_ROLE])[0],
                "login_at": datetime.now(UTC).isoformat(),
                "ip_address": ip_address,
            },
            partition_key=str(user.id),
        )
        await session.commit()
        return user

    # --- tokens ------------------------------------------------------------

    async def issue_tokens(self, session: AsyncSession, user: User) -> TokenPair:
        roles = user.role_names or [DEFAULT_ROLE]
        access, expires_in = self._access_token(subject=str(user.id), roles=roles, email=user.email)
        refresh = security.generate_refresh_token()
        await repo.create_refresh_token(
            session,
            user_id=user.id,
            token_hash=security.hash_token(refresh),
            expires_at=datetime.now(UTC) + timedelta(seconds=self._settings.refresh_token_ttl_seconds),
        )
        await session.commit()
        return TokenPair(
            access_token=access,
            refresh_token=refresh,
            expires_in=expires_in,
            scope=" ".join(permissions_for_roles(roles)),
        )

    async def refresh(self, session: AsyncSession, *, refresh_token: str) -> TokenPair:
        record = await repo.get_refresh_token(session, security.hash_token(refresh_token))
        now = datetime.now(UTC)
        expires_at = _aware(record.expires_at) if record is not None else None
        if record is None or record.revoked_at is not None or expires_at is None or expires_at <= now:
            raise ValueError("invalid_refresh_token")
        user = await repo.get_user_by_id(session, record.user_id)
        if user is None or not user.is_active:
            raise ValueError("invalid_refresh_token")
        # Rotate: revoke the presented token, issue a fresh pair.
        roles = user.role_names or [DEFAULT_ROLE]
        access, expires_in = self._access_token(subject=str(user.id), roles=roles, email=user.email)
        new_refresh = security.generate_refresh_token()
        new_hash = security.hash_token(new_refresh)
        record.revoked_at = now
        record.replaced_by_hash = new_hash
        await repo.create_refresh_token(
            session,
            user_id=user.id,
            token_hash=new_hash,
            expires_at=now + timedelta(seconds=self._settings.refresh_token_ttl_seconds),
        )
        await session.commit()
        return TokenPair(
            access_token=access,
            refresh_token=new_refresh,
            expires_in=expires_in,
            scope=" ".join(permissions_for_roles(roles)),
        )

    async def revoke(self, session: AsyncSession, *, refresh_token: str) -> None:
        record = await repo.get_refresh_token(session, security.hash_token(refresh_token))
        if record is not None and record.revoked_at is None:
            record.revoked_at = datetime.now(UTC)
            await session.commit()

    async def client_credentials(
        self, session: AsyncSession, *, client_id: str, client_secret: str
    ) -> TokenPair:
        client = await repo.get_service_client(session, client_id)
        if (
            client is None
            or not client.is_active
            or not security.verify_password(client.hashed_secret, client_secret)
        ):
            raise ValueError("invalid_client")
        roles = list(client.roles) or [DEFAULT_ROLE]
        access, expires_in = self._access_token(subject=client_id, roles=roles, email=None)
        return TokenPair(
            access_token=access,
            refresh_token=None,
            expires_in=expires_in,
            scope=" ".join(permissions_for_roles(roles)),
        )

    async def change_password(
        self, session: AsyncSession, *, user: User, current_password: str, new_password: str
    ) -> None:
        if not security.verify_password(user.hashed_password, current_password):
            raise ValueError("invalid_credentials")
        user.hashed_password = security.hash_password(new_password)
        await session.commit()

    async def create_user(
        self,
        session: AsyncSession,
        *,
        email: str,
        full_name: str,
        password: str,
        role_names: list[str],
    ) -> User:
        if await repo.get_user_by_email(session, email) is not None:
            raise ValueError("user_exists")
        user = await repo.create_user(
            session,
            email=email,
            full_name=full_name,
            hashed_password=security.hash_password(password),
            role_names=role_names or [DEFAULT_ROLE],
        )
        self._stage_event(
            session,
            event_type="identity.user.created",
            payload={
                "user_id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "role": (user.role_names or [DEFAULT_ROLE])[0],
                "created_at": datetime.now(UTC).isoformat(),
            },
            partition_key=str(user.id),
        )
        await session.commit()
        return user

    # --- bootstrap ---------------------------------------------------------

    async def bootstrap(self, session: AsyncSession) -> None:
        """Idempotently seed roles, the bootstrap admin, and the internal service client."""
        for name, description in ALL_ROLES:
            await repo.ensure_role(session, name, description)

        admin_email = self._settings.bootstrap_admin_email
        admin = await repo.get_user_by_email(session, admin_email)
        if admin is None:
            await repo.create_user(
                session,
                email=admin_email,
                full_name="Bootstrap Administrator",
                hashed_password=security.hash_password(
                    self._settings.bootstrap_admin_password.get_secret_value()
                ),
                role_names=[ADMIN_ROLE],
                is_superuser=True,
            )

        await repo.upsert_service_client(
            session,
            client_id=self._settings.bootstrap_service_client_id,
            hashed_secret=security.hash_password(
                self._settings.bootstrap_service_client_secret.get_secret_value()
            ),
            roles=["ADMIN"],
        )
        await session.commit()


__all__ = ["ADMIN_ROLE", "DEFAULT_ROLE", "AuthService", "TokenPair"]
