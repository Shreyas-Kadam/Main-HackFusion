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
