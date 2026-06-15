"""
SQL implementation of the ``UserRepository`` port.

Maps between ``UserModel`` (ORM) and ``User`` (domain entity) using
``_to_domain`` / ``_from_domain`` helpers.  All public methods are async
and use SQLAlchemy 2.0 ``select()`` style queries.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

import structlog
from sqlalchemy import select, update

from ezexplain.domain.entities import User
from ezexplain.domain.errors import UserNotFoundError
from ezexplain.domain.ports import UserRepository
from ezexplain.domain.value_objects import DifficultyLevel, Language

from ..database import get_session
from ..models import UserModel

logger = structlog.get_logger()


class SqlUserRepository(UserRepository):
    """User repository backed by SQLAlchemy async sessions.

    Each method creates its own database session via ``get_session()``,
    avoiding the need for external session management.
    """

    # ------------------------------------------------------------------
    # Mapping helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _to_domain(orm: UserModel) -> User:
        """Convert an ORM ``UserModel`` to a domain ``User`` entity."""
        return User(
            id=orm.id,
            telegram_id=orm.telegram_id,
            username=orm.username,
            first_name=orm.first_name,
            language=Language(orm.language) if orm.language else Language.EN,
            level_pref=(
                DifficultyLevel(orm.level_pref) if orm.level_pref else None
            ),
            created_at=orm.created_at,
            last_active=orm.last_active,
            streak=orm.streak,
            total_queries=orm.total_queries,
            achievements=list(orm.achievements or []),
            bookmarks_count=orm.bookmarks_count,
        )

    @staticmethod
    def _from_domain(
        entity: User,
        orm: UserModel | None = None,
    ) -> UserModel:
        """Populate (or create) an ORM ``UserModel`` from a domain ``User``."""
        if orm is None:
            orm = UserModel(id=entity.id)

        orm.telegram_id = entity.telegram_id
        orm.username = entity.username
        orm.first_name = entity.first_name
        orm.language = entity.language.value
        orm.level_pref = (
            entity.level_pref.value if entity.level_pref else None
        )
        orm.created_at = entity.created_at
        orm.last_active = entity.last_active
        orm.streak = entity.streak
        orm.total_queries = entity.total_queries
        orm.achievements = entity.achievements
        orm.bookmarks_count = entity.bookmarks_count
        return orm

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        """Look up a user by their Telegram ID."""
        log = logger.bind(telegram_id=telegram_id)
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(UserModel).where(UserModel.telegram_id == telegram_id)
                )
                orm = result.scalar_one_or_none()
                if orm is None:
                    log.debug("user_not_found")
                    return None
                log.debug("user_fetched")
                return self._to_domain(orm)
            except Exception as exc:
                log.error("user_get_by_telegram_error", error=str(exc))
                raise

    async def create(self, user: User) -> User:
        """Persist a new user."""
        log = logger.bind(
            telegram_id=user.telegram_id, user_id=str(user.id)
        )
        async with get_session() as session:
            try:
                orm = self._from_domain(user)
                session.add(orm)
                await session.flush()
                await session.refresh(orm)
                log.info("user_created")
                return self._to_domain(orm)
            except Exception as exc:
                log.error("user_create_error", error=str(exc))
                raise

    async def update(self, user: User) -> User:
        """Update an existing user."""
        log = logger.bind(
            user_id=str(user.id), telegram_id=user.telegram_id
        )
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(UserModel).where(UserModel.id == user.id)
                )
                orm = result.scalar_one_or_none()
                if orm is None:
                    raise UserNotFoundError(
                        f"User {user.id} not found for update"
                    )
                self._from_domain(user, orm)
                await session.flush()
                await session.refresh(orm)
                log.info("user_updated")
                return self._to_domain(orm)
            except UserNotFoundError:
                raise
            except Exception as exc:
                log.error("user_update_error", error=str(exc))
                raise

    async def update_last_active(self, telegram_id: int) -> None:
        """Touch the ``last_active`` timestamp for the given user."""
        log = logger.bind(telegram_id=telegram_id)
        async with get_session() as session:
            try:
                await session.execute(
                    update(UserModel)
                    .where(UserModel.telegram_id == telegram_id)
                    .values(last_active=datetime.now())
                )
                log.debug("last_active_updated")
            except Exception as exc:
                log.error("update_last_active_error", error=str(exc))
                raise

    async def increment_queries(self, telegram_id: int) -> None:
        """Atomically increment the user's lifetime query counter."""
        log = logger.bind(telegram_id=telegram_id)
        async with get_session() as session:
            try:
                await session.execute(
                    update(UserModel)
                    .where(UserModel.telegram_id == telegram_id)
                    .values(total_queries=UserModel.total_queries + 1)
                )
                log.debug("queries_incremented")
            except Exception as exc:
                log.error("increment_queries_error", error=str(exc))
                raise

    async def get_top_active(self, limit: int = 10) -> list[User]:
        """Return the most active users, ordered by total_queries descending."""
        log = logger.bind(limit=limit)
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(UserModel)
                    .order_by(UserModel.total_queries.desc())
                    .limit(limit)
                )
                orms = result.scalars().all()
                log.debug("top_active_fetched", count=len(orms))
                return [self._to_domain(o) for o in orms]
            except Exception as exc:
                log.error("get_top_active_error", error=str(exc))
                raise
