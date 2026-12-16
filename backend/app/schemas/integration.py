from datetime import datetime

from pydantic import BaseModel, Field

from app.models.entities import DataSource, IntegrationAuthType
from app.schemas.common import ORMModel


class IntegrationConfigUpdate(BaseModel):
    base_url: str = Field(default="", max_length=2048)
    auth_type: IntegrationAuthType = IntegrationAuthType.NONE
    username: str | None = Field(default=None, max_length=255)
    credential: str | None = Field(default=None, max_length=4096)
    enabled: bool = False
    verify_tls: bool = True
    timeout_seconds: int = Field(default=8, ge=1, le=60)


class IntegrationConfigOut(ORMModel):
    id: int
    source: DataSource
    name: str
    base_url: str
    enabled: bool
    auth_type: IntegrationAuthType
    username: str | None
    credential_configured: bool
    verify_tls: bool
    timeout_seconds: int
    last_test_at: datetime | None
    last_test_ok: bool | None
    last_test_latency_ms: int | None
    last_test_message: str | None
    updated_by_id: int | None
    created_at: datetime
    updated_at: datetime


class IntegrationTestResult(BaseModel):
    source: DataSource
    reachable: bool
    latency_ms: int
    message: str
    tested_at: datetime


class IntegrationStatus(ORMModel):
    source: DataSource
    name: str
    enabled: bool
    configured: bool
    reachable: bool
    latency_ms: int | None = None
    message: str
    tested_at: datetime | None = None
