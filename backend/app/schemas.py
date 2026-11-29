from datetime import datetime
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class SubmissionOut(BaseModel):
    id: str
    user_id: str
    owner_email: str | None = None
    filename: str
    content_type: str
    size_bytes: int
    width: int
    height: int
    consent_given: bool
    consent_timestamp: datetime | None
    submitter_note: str
    status: str
    pneumonia_probability: float | None
    threshold_used: float
    predicted_class: str | None
    model_version: str | None
    duration_ms: int | None
    error_message: str | None
    created_at: datetime
    analyzed_at: datetime | None

    model_config = {"from_attributes": True}


class PredictRequest(BaseModel):
    threshold: float = Field(default=0.5, ge=0.05, le=0.95)


class ModelStatusOut(BaseModel):
    configured: bool
    model_version: str
    architecture: str | None = None
    message: str
    disclaimer: str = "For educational and research exploration only. Not for medical diagnosis."
