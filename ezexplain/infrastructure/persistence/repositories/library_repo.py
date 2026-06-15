"""
SQL implementation of the ``LibraryRepository`` port.

Manages bookmarks (the user's "library") with full CRUD, pagination,
and tag-based search.
"""

from __future__ import annotations

from uuid import UUID

import structlog
from sqlalchemy import func, select

from ezexplain.domain.entities import Bookmark
from ezexplain.domain.ports import LibraryRepository

from ..database import get_session
from ..models import BookmarkModel

logger = structlog.get_logger()


class SqlLibraryRepository(LibraryRepository):
    """Bookmark / library repository backed by SQLAlchemy async sessions.

    Each method creates its own database session via ``get_session()``.
    """

    # ------------------------------------------------------------------
    # Mapping helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _to_domain(orm: BookmarkModel) -> Bookmark:
        """Convert an ORM ``BookmarkModel`` to a domain ``Bookmark``."""
        return Bookmark(
            id=orm.id,
            user_id=orm.user_id,
            explanation_id=orm.explanation_id,
            tags=list(orm.tags or []),
            notes=orm.notes,
            created_at=orm.created_at,
        )

    @staticmethod
    def _from_domain(
        entity: Bookmark,
        orm: BookmarkModel | None = None,
    ) -> BookmarkModel:
        """Populate (or create) an ORM model from a domain entity."""
        if orm is None:
            orm = BookmarkModel(id=entity.id)

        orm.user_id = entity.user_id
        orm.explanation_id = entity.explanation_id
        orm.tags = entity.tags
        orm.notes = entity.notes
        orm.created_at = entity.created_at
        return orm

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def add_bookmark(self, bookmark: Bookmark) -> Bookmark:
        """Save a new bookmark."""
        log = logger.bind(
            user_id=str(bookmark.user_id),
            explanation_id=str(bookmark.explanation_id),
        )
        async with get_session() as session:
            try:
                orm = self._from_domain(bookmark)
                session.add(orm)
                await session.flush()
                await session.refresh(orm)
                log.info("bookmark_added")
                return self._to_domain(orm)
            except Exception as exc:
                log.error("bookmark_add_error", error=str(exc))
                raise

    async def remove_bookmark(
        self, user_id: UUID, explanation_id: UUID
    ) -> None:
        """Delete a bookmark by user and explanation."""
        log = logger.bind(
            user_id=str(user_id), explanation_id=str(explanation_id)
        )
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(BookmarkModel).where(
                        BookmarkModel.user_id == user_id,
                        BookmarkModel.explanation_id == explanation_id,
                    )
                )
                orm = result.scalar_one_or_none()
                if orm is not None:
                    await session.delete(orm)
                    log.info("bookmark_removed")
                else:
                    log.warning("bookmark_not_found_for_removal")
            except Exception as exc:
                log.error("bookmark_remove_error", error=str(exc))
                raise

    async def get_user_bookmarks(
        self, user_id: UUID, page: int, per_page: int
    ) -> list[Bookmark]:
        """Return a paginated list of bookmarks for a user, newest first."""
        log = logger.bind(
            user_id=str(user_id), page=page, per_page=per_page
        )
        async with get_session() as session:
            try:
                offset = (page - 1) * per_page
                if offset < 0:
                    offset = 0

                result = await session.execute(
                    select(BookmarkModel)
                    .where(BookmarkModel.user_id == user_id)
                    .order_by(BookmarkModel.created_at.desc())
                    .offset(offset)
                    .limit(per_page)
                )
                orms = result.scalars().all()
                log.debug("bookmarks_fetched", count=len(orms))
                return [self._to_domain(o) for o in orms]
            except Exception as exc:
                log.error("bookmarks_get_error", error=str(exc))
                raise

    async def search_bookmarks(
        self, user_id: UUID, tag: str
    ) -> list[Bookmark]:
        """Return all of a user's bookmarks that carry the given tag.

        Uses the JSON ``contains`` operator, which works on both SQLite
        (JSON1) and PostgreSQL.
        """
        log = logger.bind(user_id=str(user_id), tag=tag)
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(BookmarkModel)
                    .where(
                        BookmarkModel.user_id == user_id,
                        BookmarkModel.tags.contains(tag),
                    )
                    .order_by(BookmarkModel.created_at.desc())
                )
                orms = result.scalars().all()
                log.debug("bookmarks_searched", count=len(orms))
                return [self._to_domain(o) for o in orms]
            except Exception as exc:
                log.error("bookmarks_search_error", error=str(exc))
                raise

    async def count_bookmarks(self, user_id: UUID) -> int:
        """Return the total number of bookmarks for a user."""
        log = logger.bind(user_id=str(user_id))
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(func.count(BookmarkModel.id)).where(
                        BookmarkModel.user_id == user_id
                    )
                )
                count = result.scalar() or 0
                log.debug("bookmarks_counted", count=count)
                return count
            except Exception as exc:
                log.error("bookmarks_count_error", error=str(exc))
                raise
