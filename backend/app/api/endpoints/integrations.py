from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import admin_user, get_current_user, get_request_meta, operator_user
from app.db.base import utcnow
from app.db.session import get_db
from app.models.entities import (
    DataSource,
    IntegrationAuthType,
    IntegrationConfig,
    NotificationChannel,
    NotificationDelivery,
    User,
)
from app.schemas.common import Message, Page
from app.schemas.integration import (
    IntegrationConfigOut,
    IntegrationConfigUpdate,
    IntegrationStatus,
    IntegrationTestResult,
)
from app.schemas.notification import (
    ChannelCreate,
    ChannelOut,
    ChannelUpdate,
    DeliveryOut,
)
from app.services.audit import add_audit_log
from app.services.connectors import (
    check_integration,
    encrypt_secret,
)
from app.services.integration_health import live_integration_statuses
from app.services.notifications import send_test_message

router = APIRouter(prefix="/integrations", tags=["系统管理"])


@router.get("/status", response_model=list[IntegrationStatus])
async def integration_status(
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[IntegrationStatus]:
    return await live_integration_statuses(session)


def _config_out(config: IntegrationConfig) -> IntegrationConfigOut:
    return IntegrationConfigOut(
        id=config.id,
        source=config.source,
        name=config.name,
        base_url=config.base_url,
        enabled=config.enabled,
        auth_type=config.auth_type,
        username=config.username,
        credential_configured=bool(config.credential_ciphertext),
        verify_tls=config.verify_tls,
        timeout_seconds=config.timeout_seconds,
        last_test_at=config.last_test_at,
        last_test_ok=config.last_test_ok,
        last_test_latency_ms=config.last_test_latency_ms,
        last_test_message=config.last_test_message,
        updated_by_id=config.updated_by_id,
        created_at=config.created_at,
        updated_at=config.updated_at,
    )


async def _integration_config(
    session: AsyncSession, source: DataSource
) -> IntegrationConfig:
    config = await session.scalar(
        select(IntegrationConfig).where(IntegrationConfig.source == source)
    )
    if config is None:
        raise HTTPException(status_code=404, detail="数据源配置不存在")
    return config


def _validate_integration_update(
    source: DataSource,
    payload: IntegrationConfigUpdate,
    existing: IntegrationConfig,
) -> str:
    base_url = payload.base_url.strip().rstrip("/")
    if base_url:
        parsed = urlparse(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise HTTPException(
                status_code=422, detail="数据源地址必须是有效的 HTTP 或 HTTPS URL"
            )
        if parsed.username or parsed.password:
            raise HTTPException(
                status_code=422, detail="请勿在地址中包含凭据，应使用认证配置"
            )
    allowed_auth = {
        DataSource.PROMETHEUS: {
            IntegrationAuthType.NONE,
            IntegrationAuthType.BEARER,
        },
        DataSource.ALERTMANAGER: {
            IntegrationAuthType.NONE,
            IntegrationAuthType.BEARER,
        },
        DataSource.ELASTICSEARCH: {
            IntegrationAuthType.NONE,
            IntegrationAuthType.BASIC,
            IntegrationAuthType.API_KEY,
        },
    }
    if payload.auth_type not in allowed_auth[source]:
        raise HTTPException(status_code=422, detail="当前数据源不支持所选认证方式")
    credential = (payload.credential or "").strip()
    requires_credential = payload.auth_type != IntegrationAuthType.NONE
    auth_changed = payload.auth_type != existing.auth_type
    if requires_credential and not credential and (
        auth_changed or not existing.credential_ciphertext
    ):
        raise HTTPException(status_code=422, detail="所选认证方式需要填写凭据")
    if payload.auth_type == IntegrationAuthType.BASIC and not (payload.username or "").strip():
        raise HTTPException(status_code=422, detail="Basic 认证必须填写用户名")
    return base_url


@router.get("/configs", response_model=list[IntegrationConfigOut])
async def list_configs(
    _: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> list[IntegrationConfigOut]:
    configs = (
        await session.scalars(select(IntegrationConfig).order_by(IntegrationConfig.id))
    ).all()
    return [_config_out(config) for config in configs]


@router.put("/configs/{source}", response_model=IntegrationConfigOut)
async def update_config(
    source: DataSource,
    payload: IntegrationConfigUpdate,
    request: Request,
    current_user: User = Depends(admin_user),
    session: AsyncSession = Depends(get_db),
) -> IntegrationConfigOut:
    config = await _integration_config(session, source)
    base_url = _validate_integration_update(source, payload, config)
    credential = (payload.credential or "").strip()
    connection_changed = any(
        [
            config.base_url != base_url,
            config.auth_type != payload.auth_type,
            config.username != (
                payload.username.strip()
                if payload.auth_type == IntegrationAuthType.BASIC
                else None
            ),
            config.verify_tls != payload.verify_tls,
            config.timeout_seconds != payload.timeout_seconds,
            bool(credential),
        ]
    )
    config.base_url = base_url
    config.enabled = payload.enabled
    config.auth_type = payload.auth_type
    config.username = (
        payload.username.strip()
        if payload.auth_type == IntegrationAuthType.BASIC and payload.username
        else None
    )
    if payload.auth_type == IntegrationAuthType.NONE:
        config.username = None
        config.credential_ciphertext = None
    elif credential:
        config.credential_ciphertext = encrypt_secret(credential)
    config.verify_tls = payload.verify_tls
    config.timeout_seconds = payload.timeout_seconds
    config.updated_by_id = current_user.id
    if connection_changed:
        config.last_test_at = None
        config.last_test_ok = None
        config.last_test_latency_ms = None
        config.last_test_message = None

    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "update",
        "integration_config",
        config.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={
            "source": source.value,
            "base_url": base_url,
            "auth_type": payload.auth_type.value,
            "enabled": payload.enabled,
            "credential_changed": bool(credential),
            "verify_tls": payload.verify_tls,
        },
    )
    await session.commit()
    await session.refresh(config)
    return _config_out(config)


@router.post("/configs/{source}/test", response_model=IntegrationTestResult)
async def test_config(
    source: DataSource,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> IntegrationTestResult:
    config = await _integration_config(session, source)
    if not config.base_url:
        raise HTTPException(status_code=422, detail="请先保存数据源地址")
    check = await check_integration(config, force=True)
    tested_at = utcnow()
    config.last_test_at = tested_at
    config.last_test_ok = bool(check["reachable"])
    config.last_test_latency_ms = int(check["latency_ms"] or 0)
    config.last_test_message = str(check["message"])[:2000]
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "test",
        "integration_config",
        config.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={
            "source": source.value,
            "reachable": config.last_test_ok,
            "latency_ms": config.last_test_latency_ms,
        },
    )
    await session.commit()
    return IntegrationTestResult(
        source=source,
        reachable=config.last_test_ok,
        latency_ms=config.last_test_latency_ms,
        message=config.last_test_message or "",
        tested_at=tested_at,
    )


@router.get("/channels", response_model=Page[ChannelOut])
async def list_channels(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> Page[ChannelOut]:
    total = await session.scalar(select(func.count(NotificationChannel.id)))
    channels = (
        await session.scalars(
            select(NotificationChannel)
            .order_by(NotificationChannel.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return Page(
        items=[ChannelOut.model_validate(item) for item in channels],
        total=total or 0,
        page=page,
        page_size=page_size,
    )


@router.post("/channels", response_model=ChannelOut, status_code=201)
async def create_channel(
    payload: ChannelCreate,
    request: Request,
    current_user: User = Depends(admin_user),
    session: AsyncSession = Depends(get_db),
) -> NotificationChannel:
    if not payload.webhook_url.startswith(("https://", "http://")):
        raise HTTPException(status_code=422, detail="Webhook 地址格式不正确")
    channel = NotificationChannel(
        name=payload.name,
        type=payload.type,
        webhook_ciphertext=encrypt_secret(payload.webhook_url),
        secret_ciphertext=encrypt_secret(payload.secret) if payload.secret else None,
        dingtalk_keyword=(
            (payload.dingtalk_keyword or "").strip() or None
            if payload.type.value == "dingtalk"
            else None
        ),
        enabled=payload.enabled,
        notify_on_warning=payload.notify_on_warning,
        notify_on_critical=payload.notify_on_critical,
        notify_on_failed=payload.notify_on_failed,
    )
    session.add(channel)
    await session.flush()
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "create",
        "notification_channel",
        channel.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={"name": channel.name, "type": channel.type.value},
    )
    await session.commit()
    await session.refresh(channel)
    return channel


@router.patch("/channels/{channel_id}", response_model=ChannelOut)
async def update_channel(
    channel_id: int,
    payload: ChannelUpdate,
    request: Request,
    current_user: User = Depends(admin_user),
    session: AsyncSession = Depends(get_db),
) -> NotificationChannel:
    channel = await session.get(NotificationChannel, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail="通知渠道不存在")
    data = payload.model_dump(exclude_unset=True)
    webhook_url = data.pop("webhook_url", None)
    secret = data.pop("secret", None)
    if webhook_url:
        if not webhook_url.startswith(("https://", "http://")):
            raise HTTPException(status_code=422, detail="Webhook 地址格式不正确")
        channel.webhook_ciphertext = encrypt_secret(webhook_url)
    if secret is not None:
        channel.secret_ciphertext = encrypt_secret(secret) if secret else None
    if "dingtalk_keyword" in data:
        data["dingtalk_keyword"] = (data["dingtalk_keyword"] or "").strip() or None
    for key, value in data.items():
        setattr(channel, key, value)
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "update",
        "notification_channel",
        channel.id,
        request_id=request_id,
        ip_address=ip_address,
    )
    await session.commit()
    await session.refresh(channel)
    return channel


@router.post("/channels/{channel_id}/test", response_model=Message)
async def test_channel(
    channel_id: int,
    current_user: User = Depends(admin_user),
    session: AsyncSession = Depends(get_db),
) -> Message:
    channel = await session.get(NotificationChannel, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail="通知渠道不存在")
    try:
        await send_test_message(channel)
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"测试消息发送失败: {type(exc).__name__}: {exc}"
        ) from exc
    return Message(message="测试消息已发送")


@router.delete("/channels/{channel_id}", response_model=Message)
async def disable_channel(
    channel_id: int,
    request: Request,
    current_user: User = Depends(admin_user),
    session: AsyncSession = Depends(get_db),
) -> Message:
    channel = await session.get(NotificationChannel, channel_id)
    if channel is None:
        raise HTTPException(status_code=404, detail="通知渠道不存在")
    channel.enabled = False
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "disable",
        "notification_channel",
        channel.id,
        request_id=request_id,
        ip_address=ip_address,
    )
    await session.commit()
    return Message(message="通知渠道已停用")


@router.get("/deliveries", response_model=Page[DeliveryOut])
async def list_deliveries(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    run_id: int | None = None,
    _: User = Depends(admin_user),
    session: AsyncSession = Depends(get_db),
) -> Page[DeliveryOut]:
    conditions = []
    if run_id:
        conditions.append(NotificationDelivery.run_id == run_id)
    total = await session.scalar(
        select(func.count(NotificationDelivery.id)).where(*conditions)
    )
    deliveries = (
        await session.scalars(
            select(NotificationDelivery)
            .where(*conditions)
            .order_by(NotificationDelivery.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return Page(
        items=[DeliveryOut.model_validate(item) for item in deliveries],
        total=total or 0,
        page=page,
        page_size=page_size,
    )

