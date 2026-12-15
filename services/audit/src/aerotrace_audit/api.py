"""Audit HTTP surface (``/api/v1/audit``)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from aerotrace_shared.db import clamp_pagination
from aerotrace_shared.security import AccessTokenClaims, require_permissions

from . import repository as repo
from .models import AuditEvent

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory = request.app.state.session_factory
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


class AuditEventResponse(BaseModel):
    id: str
    source_event_id: str
    source_event_type: str
    action: str
    resource_type: str
    resource_id: str | None
    actor_id: str | None
    actor_email: str | None
    correlation_id: str | None
    occurred_at: datetime

    @classmethod
    def from_model(cls, event: AuditEvent) -> AuditEventResponse:
        return cls(
            id=str(event.id),
            source_event_id=str(event.source_event_id),
            source_event_type=event.source_event_type,
            action=event.action,
            resource_type=event.resource_type,
            resource_id=event.resource_id,
            actor_id=str(event.actor_id) if event.actor_id else None,
            actor_email=event.actor_email,
            correlation_id=event.correlation_id,
            occurred_at=event.occurred_at,
        )


class AuditEventPage(BaseModel):
    items: list[AuditEventResponse]
    total: int
    limit: int
    offset: int


@router.get("/events", response_model=AuditEventPage)
async def list_events(
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[AccessTokenClaims, Depends(require_permissions("audit:read"))],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    event_type: Annotated[str | None, Query(max_length=120)] = None,
) -> AuditEventPage:
    safe_limit, safe_offset = clamp_pagination(limit, offset)
    events, total = await repo.list_events(
        session, limit=safe_limit, offset=safe_offset, event_type=event_type
    )
    return AuditEventPage(
        items=[AuditEventResponse.from_model(event) for event in events],
        total=total,
        limit=safe_limit,
        offset=safe_offset,
    )
