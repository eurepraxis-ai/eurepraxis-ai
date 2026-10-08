"""Account request and response models."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class AccountOut(BaseModel):
    id: str
    name: str
    email: str
    plan: str
    token_allowance: int
    tokens_used: int
    tokens_remaining: int


class SessionOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    account: AccountOut


class SignUpIn(BaseModel):
    name: str = ""
    email: str = ""
    password: str = ""


class SignInIn(BaseModel):
    email: str = ""
    password: str = ""


class ForgotIn(BaseModel):
    email: str = ""


class ForgotOut(BaseModel):
    status: str
    message: str
    reset_token: str | None = None


class ResetIn(BaseModel):
    token: str = ""
    password: str = ""
