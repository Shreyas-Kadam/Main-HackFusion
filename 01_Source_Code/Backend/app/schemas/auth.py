"""Authentication-related Pydantic schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class UserProfile(BaseModel):
    id: str
    email: EmailStr
    display_name: str | None = None
    role: Literal["citizen", "officer", "admin"] = "citizen"
    email_verified_at: datetime | None = None
    created_at: datetime


class PhoneVerificationRequest(BaseModel):
    phone_e164: str = Field(pattern=r"^\+[1-9]\d{1,14}$")


class PhoneVerificationStart(BaseModel):
    phone_e164: str = Field(pattern=r"^\+[1-9]\d{1,14}$")


class PhoneVerificationVerify(BaseModel):
    phone_e164: str = Field(pattern=r"^\+[1-9]\d{1,14}$")
    otp: str = Field(min_length=4, max_length=10)


class MeResponse(BaseModel):
    profile: UserProfile
    needs_phone_verification: bool = False


class AdminUserRoleUpdate(BaseModel):
    """Payload for admin role promotion/demotion and officer scoping."""

    role: Literal["citizen", "officer", "admin"]
    department_id: str | None = None
    officer_level: Literal["duty", "supervisor", "senior"] | None = None
    can_review_sensitive: bool | None = None
    is_department_head: bool | None = None
    reason: str | None = Field(default=None, max_length=500)
