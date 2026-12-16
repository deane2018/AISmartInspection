from datetime import datetime

from pydantic import BaseModel, Field

from app.models.entities import NotificationType
from app.schemas.common import ORMModel


class ChannelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    type: NotificationType
    webhook_url: str = Field(min_length=10, max_length=2048)
    secret: str | None = Field(default=None, max_length=512)
    dingtalk_keyword: str | None = Field(default=None, max_length=100)
    enabled: bool = True
    notify_on_warning: bool = False
    notify_on_critical: bool = True
    notify_on_failed: bool = True


class ChannelUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    webhook_url: str | None = Field(default=None, min_length=10, max_length=2048)
    secret: str | None = Field(default=None, max_length=512)
    dingtalk_keyword: str | None = Field(default=None, max_length=100)
    enabled: bool | None = None
    notify_on_warning: bool | None = None
    notify_on_critical: bool | None = None
    notify_on_failed: bool | None = None


class ChannelOut(ORMModel):
    id: int
    name: str
    type: NotificationType
    dingtalk_keyword: str | None
    enabled: bool
    notify_on_warning: bool
    notify_on_critical: bool
    notify_on_failed: bool
    created_at: datetime
    updated_at: datetime


class DeliveryOut(ORMModel):
    id: int
    run_id: int
    channel_id: int
    event_type: str
    status: str
    attempt_count: int
    last_error: str | None
    sent_at: datetime | None
    created_at: datetime

