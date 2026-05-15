from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RoleEnum(str, Enum):
    admin = "admin"
    user = "user"


class NotificationTypeEnum(str, Enum):
    email = "email"
    sms = "sms"
    in_app = "in_app"


class ScheduledStatusEnum(str, Enum):
    pending = "pending"
    sent = "sent"
    failed = "failed"
    cancelled = "cancelled"


class LogLevelEnum(str, Enum):
    info = "info"
    warning = "warning"
    error = "error"


class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    role: RoleEnum


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TemplateCreate(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1)
    notification_type: NotificationTypeEnum


class TemplateUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    body: str | None = Field(default=None, min_length=1)
    notification_type: NotificationTypeEnum | None = None


class TemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    body: str
    notification_type: NotificationTypeEnum
    created_at: datetime
    updated_at: datetime


class ScheduleCreate(BaseModel):
    template_id: int = Field(
        ge=1,
        description="ID of an existing template from GET /templates (integer ≥ 1; 0 is not valid).",
        examples=[1],
    )
    scheduled_at: datetime = Field(
        description="UTC instant when the notification should be sent. Must be in the future unless ALLOW_PAST_SCHEDULING=true in .env.",
    )
    recipient: str = Field(min_length=1, max_length=512)


class ScheduledOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    template_id: int
    scheduled_at: datetime
    recipient: str
    status: ScheduledStatusEnum
    created_at: datetime
    updated_at: datetime
    processed_at: datetime | None
    last_error: str | None


class NotificationLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    level: LogLevelEnum
    message: str
    created_at: datetime


class HistoryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    template_id: int
    scheduled_at: datetime
    recipient: str
    status: ScheduledStatusEnum
    processed_at: datetime | None
    last_error: str | None
    logs: list[NotificationLogOut]
