"""
Async SQLAlchemy engine, session factory, and lifecycle helpers.

Typical usage::

    from ezexplain.infrastructure.persistence.database import (
        init_db, get_session, close_db, Base,
    )

    # On startup:
    await init_db()

    # In a request handler:
    async with get_session() as session:
        result = await session.execute(select(...))

    # On shutdown:
    await close_db()
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from config import settings

logger = structlog.get_logger()

# ---------------------------------------------------------------------------
# Module-level state — set once by init_db()
# ---------------------------------------------------------------------------

_engine = None
_async_session_factory = None


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------


async def init_db() -> None:
    """Create the async engine, session factory, and all database tables.

    Must be called exactly once at application startup, before any
    ``get_session()`` call.
    """
    global _engine, _async_session_factory

    logger.info("database_initializing", url=settings.database_url)

    _engine = create_async_engine(
        settings.database_url,
        echo=False,
        pool_pre_ping=True,
        # SQLite-specific: enable WAL mode for better concurrency
        connect_args={"check_same_thread": False}
        if settings.database_url.startswith("sqlite")
        else {},
    )

    _async_session_factory = async_sessionmaker(
        _engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    # Import models so they register on Base.metadata
    from . import models  # noqa: F401

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    logger.info("database_initialized")


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session inside a context manager.

    The session is automatically committed on success or rolled back on
    exception.

    Usage::

        async with get_session() as session:
            result = await session.execute(select(...))
    """
    if _async_session_factory is None:
        raise RuntimeError(
            "Database not initialised. Call init_db() before get_session()."
        )

    session = _async_session_factory()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def close_db() -> None:
    """Dispose of the engine connection pool.

    Must be called at application shutdown to release all connections.
    """
    global _engine, _async_session_factory

    logger.info("database_shutting_down")

    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _async_session_factory = None
        logger.info("database_disposed")
