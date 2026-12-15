"""Per-domain repositories. Each unit of work owns one database and its outbox."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal
from uuid import uuid4

from dotenv import dotenv_values
from fastapi import Depends, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import Index, UniqueConstraint, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from aerotrace_events import new_event, topic_for
from aerotrace_events.registry import ENGINEERING_EVENTS
from aerotrace_shared.config import ServiceSettings
from aerotrace_shared.db import Base, JsonType, TimestampMixin, build_engine, build_session_factory
from aerotrace_shared.errors import ConflictError, ForbiddenError, NotFoundError
from aerotrace_shared.outbox import add_event
from aerotrace_shared.security import AccessTokenClaims, get_current_claims

Data = dict[str, Any]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Actor = Annotated[AccessTokenClaims, Depends(get_current_claims)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


class Settings(ServiceSettings):
    service_name: str = "operations"
    operations_db_pool_size: int = Field(default=2, ge=1, le=100)
    operations_db_max_overflow: int = Field(default=1, ge=0, le=100)
    storage_backend: Literal["local", "minio"] = "local"
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    embedding_base_url: str = ""
    embedding_model: str = ""


settings = Settings()
env = {**dotenv_values(".env"), **os.environ}


def database_url(domain: str) -> str:
    explicit = env.get(f"{domain.upper()}_DATABASE_URL")
    if explicit:
        if settings.is_production and "aerotrace_dev_password" in explicit:
            raise ValueError("Development database credentials prohibited in production")
        return explicit
    if settings.is_production:
        raise RuntimeError(f"Missing database URL for {domain}")
    base = make_url(env["VEHICLE_DATABASE_URL"] or "")
    return base.set(database=f"{domain}_db").render_as_string(hide_password=False)


class Record(TimestampMixin, Base):
    __tablename__ = "engineering_records"
    __table_args__ = (
        UniqueConstraint("kind", "natural_key"),
        Index("ix_engineering_query", "kind", "parent", "created_at"),
        Index("ix_engineering_queue", "state", "created_at"),
    )
    id: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str]
    parent: Mapped[str | None]
    natural_key: Mapped[str | None]
    revision: Mapped[int]
    state: Mapped[str]
    actor: Mapped[str]
    data: Mapped[Data] = mapped_column(JsonType)

    def view(self) -> Data:
        return {
            **self.data,
            "id": self.id,
            "kind": self.kind,
            "state": self.state,
            "revision": self.revision,
            "actor": self.actor,
            "created_at": self.created_at.isoformat(),
        }


class Database:
    def __init__(self, domain: str):
        self.domain = domain
        self.settings = settings.model_copy(
            update={
                "database_url": database_url(domain),
                "service_name": domain,
                "db_pool_size": settings.operations_db_pool_size,
                "db_max_overflow": settings.operations_db_max_overflow,
            }
        )
        self.engine = build_engine(self.settings)
        self.sessions = build_session_factory(self.engine)

    @asynccontextmanager
    async def write(self) -> AsyncIterator[AsyncSession]:
        try:
            async with self.sessions.begin() as session:
                yield session
        except IntegrityError as exc:
            raise ConflictError("A record with this identifier already exists") from exc

    async def get(self, kind: str, key: str) -> Data:
        async with self.sessions() as session:
            return (await fetch(session, kind, key)).view()

    async def list(self, kind: str, parent: str | None = None, limit: int | None = 100, offset: int = 0) -> list[Data]:
        query = select(Record).where(Record.kind == kind)
        if parent:
            query = query.where(Record.parent == parent)
        async with self.sessions() as session:
            rows = await session.scalars(
                query.order_by(Record.created_at.desc(), Record.id).limit(limit).offset(offset)
            )
            return [row.view() for row in rows]

    async def save(self, session: AsyncSession, row: Record, action: str, actor: str) -> Data:
        row.actor = actor
        row.revision += 1
        session.add(row)
        await session.flush()
        data = row.view()
        projection = {
            k: data[k] for k in ("state", "parent", "flight_id", "name", "status", "sha256", "reason") if k in data
        }
        projection["parent"] = row.parent
        event = new_event(
            event_type=f"{self.domain}.{action}",
            producer=self.domain,
            payload={
                "resource_id": row.id,
                "kind": row.kind,
                "updated_by": actor,
                "revision": row.revision,
                "data": projection,
            },
        )
        add_event(session, event, topic=topic_for(self.domain), partition_key=row.id)
        return data

    async def create(self, row: Record, action: str, actor: str) -> Data:
        async with self.write() as session:
            return await self.save(session, row, action, actor)


def record(kind: str, data: Data, state: str = "CREATED", parent: str | None = None, key: str | None = None) -> Record:
    return Record(id=str(uuid4()), kind=kind, data=data, parent=parent, natural_key=key, state=state, revision=0)


async def fetch(session: AsyncSession, kind: str, key: str, lock: bool = False) -> Record:
    row = await session.get(Record, key, with_for_update=lock)
    if not row or row.kind != kind:
        raise NotFoundError(f"{kind} not found")
    return row


def require(actor: AccessTokenClaims, permission: str) -> None:
    if not {"*", permission}.intersection(actor.permissions):
        raise ForbiddenError("This action requires additional permissions")


async def authorize(request: Request, actor: Actor) -> None:
    route = request.url.path.split("/")[3]
    domain = {"test-campaigns": "test", "reports": "report", "flights": "flight", "issues": "issue"}.get(route, route)
    if request.method == "GET" or request.url.path == "/api/v1/ai/ask":
        require(actor, "engineering:read")
    elif request.url.path.endswith("/approve"):
        require(actor, "engineering:approve")
    else:
        require(actor, f"{domain}:manage")


databases: dict[str, Database] = {}


def initialize() -> None:
    if settings.is_production and (settings.storage_backend != "minio" or not settings.minio_secure):
        raise RuntimeError("Production storage requires TLS and MinIO")
    if not databases:
        databases.update({domain.value: Database(domain.value) for domain in ENGINEERING_EVENTS})


def db(domain: str) -> Database:
    return databases[domain]
