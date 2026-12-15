"""Payload models for identity-domain events.

Emails are typed as plain (length-bounded) strings rather than ``EmailStr``: these are
internal event projections, and synthetic development accounts use reserved addresses
such as ``admin@aerotrace.local``. Public API input validation still applies its own
rules at the edge.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class _IdentityPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserCreatedPayloadV1(_IdentityPayload):
    user_id: uuid.UUID
    email: str = Field(min_length=3, max_length=320)
    full_name: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=40)
    created_at: datetime


class UserLoginSucceededPayloadV1(_IdentityPayload):
    user_id: uuid.UUID
    email: str = Field(min_length=3, max_length=320)
    role: str
    login_at: datetime
    ip_address: str | None = Field(default=None, max_length=64)
    user_agent: str | None = Field(default=None, max_length=256)


class UserLoginFailedPayloadV1(_IdentityPayload):
    email_attempted: str = Field(min_length=3, max_length=320)
    reason: str = Field(min_length=1, max_length=120)
    failed_at: datetime
    ip_address: str | None = Field(default=None, max_length=64)


class UserRoleChangedPayloadV1(_IdentityPayload):
    user_id: uuid.UUID
    previous_role: str
    new_role: str
    changed_by: uuid.UUID | None = None
    changed_at: datetime