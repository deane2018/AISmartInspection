from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings


def mysql_connect_args(database_url: str) -> dict[str, str]:
    if database_url.startswith("mysql"):
        return {"init_command": "SET time_zone = '+00:00'"}
    return {}


engine = create_async_engine(
    settings.database_url,
    connect_args=mysql_connect_args(settings.database_url),
    pool_pre_ping=True,
    echo=settings.debug,
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session

