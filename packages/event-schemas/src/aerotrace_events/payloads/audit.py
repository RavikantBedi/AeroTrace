"""Payload models for audit-domain events."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AuditEventRecordedPayloadV1(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audit_event_id: uuid.UUID
    source_event_type: str = Field(min_length=1, max_length=120)
    actor_id: uuid.UUID | None = None
    actor_email: str | None = Field(default=None, max_length=320)
    action: str = Field(min_length=1, max_length=120)
    resource_type: str = Field(min_length=1, max_length=80)
    resource_id: str | None = Field(default=None, max_length=120)
    occurred_at: datetime
