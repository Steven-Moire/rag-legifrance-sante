from collections.abc import AsyncGenerator
from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from src.core.config import settings


class Base(DeclarativeBase):
    pass


@lru_cache(maxsize=1)
def _get_engine() -> AsyncEngine:
    """Creates the DB engine on first use — not at import time.

    DATABASE_URL is optional (see config.py): routes that never touch the
    database must stay importable/runnable without it. Only routes that
    actually call get_db() (e.g. via Depends) need it configured.
    """
    if settings.database_url is None:
        raise RuntimeError(
            "DATABASE_URL is not configured. "
            "Set it in .env, or don't use routes that depend on get_db()."
        )
    return create_async_engine(
        settings.database_url,
        echo=(settings.app_env == "dev"),
        pool_pre_ping=True,
    )


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    session_factory = async_sessionmaker(
        _get_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
