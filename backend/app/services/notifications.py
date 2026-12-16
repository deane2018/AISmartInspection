import base64
import hashlib
import hmac
import time
import urllib.parse
from datetime import timedelta

import httpx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.db.base import utcnow
from app.db.session import SessionLocal
from app.models.entities import (
    DeliveryStatus,
    InspectionRun,
    NotificationChannel,
    NotificationDelivery,
    NotificationType,
    RunStatus,
)
from app.services.connectors import decrypt_secret


def _event_for_status(status: RunStatus) -> str | None:
    if status == RunStatus.WARNING:
        return "warning"
    if status == RunStatus.CRITICAL:
        return "critical"
    if status in {RunStatus.FAILED, RunStatus.PARTIAL}:
        return "failed"
    return None


async def enqueue_run_notifications(session: AsyncSession, run_id: int, status: RunStatus) -> None:
    event_type = _event_for_status(status)
    if event_type is None:
        return
    channels = (
        await session.scalars(select(NotificationChannel).where(NotificationChannel.enabled))
    ).all()
    for channel in channels:
        should_send = (
            event_type == "warning"
            and channel.notify_on_warning
            or event_type == "critical"
            and channel.notify_on_critical
            or event_type == "failed"
            and channel.notify_on_failed
        )
        if not should_send:
            continue
        exists = await session.scalar(
            select(NotificationDelivery.id).where(
                NotificationDelivery.run_id == run_id,
                NotificationDelivery.channel_id == channel.id,
            )
        )
        if exists is None:
            session.add(
                NotificationDelivery(
                    run_id=run_id,
                    channel_id=channel.id,
                    event_type=event_type,
                    status=DeliveryStatus.PENDING,
                )
            )


def _run_status_text(run: object) -> str:
    return {
        "warning": "风险",
        "critical": "严重",
        "failed": "失败",
        "partial": "部分完成",
    }.get(run.status.value, run.status.value)


def _markdown_message(run: object, run_url: str) -> str:
    status_text = _run_status_text(run)
    blocks = [
        f"### 运维巡检{status_text}通知",
        f"**巡检编号**\n\n`{run.run_no}`",
        f"**巡检模板**\n\n{run.template.name}",
        f"**风险评分**\n\n**{run.risk_score} / 100**",
        "**规则结果**\n\n"
        + "\n".join(
            [
                f"- 严重：**{run.critical_rules}**",
                f"- 风险：**{run.warning_rules}**",
                f"- 执行失败：**{run.error_rules}**",
                f"- 通过：**{run.passed_rules}**",
            ]
        ),
    ]
    result_labels = {"critical": "严重", "warning": "风险", "error": "执行失败"}
    result_rank = {"critical": 0, "warning": 1, "error": 2}
    abnormal = [
        item
        for item in getattr(run, "results", [])
        if getattr(item.status, "value", "") in result_labels
    ]
    abnormal.sort(key=lambda item: result_rank[item.status.value])
    if abnormal:
        shown = [
            f"- **{result_labels[item.status.value]}** {item.rule_name}"
            for item in abnormal[:5]
        ]
        if len(abnormal) > 5:
            shown.append(f"- 其余 **{len(abnormal) - 5}** 项请在详情中查看")
        blocks.append("**异常规则**\n\n" + "\n".join(shown))
    if run.summary:
        blocks.append(f"**巡检结论**\n\n{run.summary}")
    blocks.append(f"[查看巡检详情]({run_url})")
    return "\n\n".join(blocks)


def _dingtalk_url(webhook_url: str, secret: str | None) -> str:
    if not secret:
        return webhook_url
    timestamp = str(round(time.time() * 1000))
    signature = hmac.new(
        secret.encode(), f"{timestamp}\n{secret}".encode(), hashlib.sha256
    ).digest()
    sign = urllib.parse.quote_plus(base64.b64encode(signature))
    separator = "&" if "?" in webhook_url else "?"
    return f"{webhook_url}{separator}timestamp={timestamp}&sign={sign}"


async def _send_channel_message(
    channel: NotificationChannel, message: str, title: str
) -> None:
    webhook_url = decrypt_secret(channel.webhook_ciphertext)
    async with httpx.AsyncClient(timeout=settings.integration_timeout_seconds) as client:
        if channel.type == NotificationType.WECOM:
            response = await client.post(
                webhook_url,
                json={"msgtype": "markdown", "markdown": {"content": message}},
            )
        else:
            secret = (
                decrypt_secret(channel.secret_ciphertext)
                if channel.secret_ciphertext
                else None
            )
            keyword = (channel.dingtalk_keyword or "").strip()
            message_text = message
            message_title = title
            if keyword:
                if keyword not in message_title:
                    message_title = f"{keyword} | {title}"
                if keyword not in message_text:
                    message_text = f"{keyword}\n\n{message}"
            response = await client.post(
                _dingtalk_url(webhook_url, secret),
                json={
                    "msgtype": "markdown",
                    "markdown": {"title": message_title, "text": message_text},
                },
            )
        response.raise_for_status()
        payload = response.json()
    if int(payload.get("errcode", 0)) != 0:
        raise RuntimeError(payload.get("errmsg", "webhook 返回失败"))


async def send_test_message(channel: NotificationChannel) -> None:
    await _send_channel_message(
        channel,
        "### 运维巡检通知测试\n> 通知渠道配置有效，消息发送成功。",
        "运维巡检通知测试",
    )


async def send_delivery(delivery_id: int) -> None:
    async with SessionLocal() as session:
        delivery = await session.get(NotificationDelivery, delivery_id)
        if delivery is None or delivery.status == DeliveryStatus.SENT:
            return
        channel = await session.get(NotificationChannel, delivery.channel_id)
        run = await session.scalar(
            select(InspectionRun)
            .options(
                selectinload(InspectionRun.template),
                selectinload(InspectionRun.results),
            )
            .where(InspectionRun.id == delivery.run_id)
        )
        if channel is None or run is None:
            delivery.status = DeliveryStatus.FAILED
            delivery.last_error = "通知渠道或巡检记录不存在"
            await session.commit()
            return

        message = _markdown_message(
            run, f"{settings.frontend_base_url}/runs/{run.id}"
        )
        try:
            await _send_channel_message(
                channel, message, f"运维巡检{_run_status_text(run)}通知"
            )
            delivery.status = DeliveryStatus.SENT
            delivery.sent_at = utcnow()
            delivery.last_error = None
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            delivery.attempt_count += 1
            delivery.last_error = f"{type(exc).__name__}: {exc}"[:2000]
            if delivery.attempt_count >= settings.notification_max_attempts:
                delivery.status = DeliveryStatus.FAILED
            else:
                delay_minutes = min(30, 2 ** (delivery.attempt_count - 1))
                delivery.next_retry_at = utcnow() + timedelta(minutes=delay_minutes)
        await session.commit()


async def process_pending_deliveries(limit: int = 20) -> int:
    now = utcnow()
    async with SessionLocal() as session:
        ids = (
            await session.scalars(
                select(NotificationDelivery.id)
                .where(
                    NotificationDelivery.status == DeliveryStatus.PENDING,
                    or_(
                        NotificationDelivery.next_retry_at.is_(None),
                        NotificationDelivery.next_retry_at <= now,
                    ),
                )
                .order_by(NotificationDelivery.id)
                .limit(limit)
            )
        ).all()
    for delivery_id in ids:
        await send_delivery(delivery_id)
    return len(ids)

