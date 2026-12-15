from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.entities import (
    DataSource,
    IntegrationAuthType,
    IntegrationConfig,
)
from app.services.connectors import encrypt_secret

DATA_SOURCE_NAMES = {
    DataSource.PROMETHEUS: "Prometheus",
    DataSource.ALERTMANAGER: "Alertmanager",
    DataSource.ELASTICSEARCH: "Elasticsearch",
}


def _environment_defaults() -> list[IntegrationConfig]:
    prometheus_auth = (
        IntegrationAuthType.BEARER
        if settings.prometheus_bearer_token
        else IntegrationAuthType.NONE
    )
    alertmanager_auth = (
        IntegrationAuthType.BEARER
        if settings.alertmanager_bearer_token
        else IntegrationAuthType.NONE
    )
    if settings.elasticsearch_api_key:
        elasticsearch_auth = IntegrationAuthType.API_KEY
        elasticsearch_credential = settings.elasticsearch_api_key
    elif settings.elasticsearch_username:
        elasticsearch_auth = IntegrationAuthType.BASIC
        elasticsearch_credential = settings.elasticsearch_password
    else:
        elasticsearch_auth = IntegrationAuthType.NONE
        elasticsearch_credential = ""

    return [
        IntegrationConfig(
            source=DataSource.PROMETHEUS,
            name=DATA_SOURCE_NAMES[DataSource.PROMETHEUS],
            base_url=settings.prometheus_url,
            enabled=bool(settings.prometheus_url),
            auth_type=prometheus_auth,
            credential_ciphertext=(
                encrypt_secret(settings.prometheus_bearer_token)
                if settings.prometheus_bearer_token
                else None
            ),
        ),
        IntegrationConfig(
            source=DataSource.ALERTMANAGER,
            name=DATA_SOURCE_NAMES[DataSource.ALERTMANAGER],
            base_url=settings.alertmanager_url,
            enabled=bool(settings.alertmanager_url),
            auth_type=alertmanager_auth,
            credential_ciphertext=(
                encrypt_secret(settings.alertmanager_bearer_token)
                if settings.alertmanager_bearer_token
                else None
            ),
        ),
        IntegrationConfig(
            source=DataSource.ELASTICSEARCH,
            name=DATA_SOURCE_NAMES[DataSource.ELASTICSEARCH],
            base_url=settings.elasticsearch_url,
            enabled=bool(settings.elasticsearch_url),
            auth_type=elasticsearch_auth,
            username=(
                settings.elasticsearch_username
                if elasticsearch_auth == IntegrationAuthType.BASIC
                else None
            ),
            credential_ciphertext=(
                encrypt_secret(elasticsearch_credential)
                if elasticsearch_credential
                else None
            ),
        ),
    ]


async def ensure_integration_configs(session: AsyncSession) -> None:
    existing = set(
        (await session.scalars(select(IntegrationConfig.source))).all()
    )
    for config in _environment_defaults():
        if config.source not in existing:
            session.add(config)
    await session.flush()


async def list_integration_configs(
    session: AsyncSession,
) -> list[IntegrationConfig]:
    configs = (
        await session.scalars(select(IntegrationConfig).order_by(IntegrationConfig.id))
    ).all()
    return list(configs)


async def enabled_integration_configs(
    session: AsyncSession,
) -> dict[DataSource, IntegrationConfig]:
    configs = (
        await session.scalars(
            select(IntegrationConfig).where(IntegrationConfig.enabled)
        )
    ).all()
    return {config.source: config for config in configs}
