"""
LibraryOrchestrator — manages a user's personal library of bookmarked
explanations.

Supports adding / removing bookmarks, paginated listing, search by tag,
and retrieving bookmark counts.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

import structlog

from ezexplain.domain import Bookmark, UserNotFoundError

if TYPE_CHECKING:
    from ezexplain.domain import (
        ExplanationRepository,
        LibraryRepository,
        UserRepository,
    )

logger = structlog.get_logger()


class LibraryOrchestrator:
    """Coordinates bookmark / library operations for a user.

    Parameters
    ----------
    library_repo:
        Repository for :class:`Bookmark` persistence.
    explanation_repo:
        Repository used to verify that explanations exist before bookmarking.
    user_repo:
        Repository used to update the user's cached bookmark count.
    """

    def __init__(
        self,
        library_repo: LibraryRepository,
        explanation_repo: ExplanationRepository,
        user_repo: UserRepository,
    ) -> None:
        self._library_repo = library_repo
        self._explanation_repo = explanation_repo
        self._user_repo = user_repo

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def add_bookmark(
        self,
        telegram_id: int,
        explanation_id: UUID,
        tags: list[str] | None = None,
    ) -> Bookmark:
        """Add an explanation to the user's library.

        Parameters
        ----------
        telegram_id:
            The Telegram user ID.
        explanation_id:
            UUID of the explanation to bookmark.
        tags:
            Optional list of user-defined tags.

        Returns
        -------
        Bookmark
            The newly created bookmark.

        Raises
        ------
        UserNotFoundError
            If the user does not exist.
        ValueError
            If the explanation does not exist or is already bookmarked.
        """
        log = logger.bind(
            telegram_id=telegram_id,
            explanation_id=str(explanation_id),
            tags=tags,
        )
        log.info("add_bookmark")

        # Resolve user
        try:
            user = await self._user_repo.get_by_telegram_id(telegram_id)
        except Exception:
            log.exception("user_lookup_failed")
            raise

        if user is None:
            raise UserNotFoundError(
                f"User with telegram_id={telegram_id} not found."
            )

        # Verify explanation exists
        try:
            explanation = await self._explanation_repo.get_by_id(explanation_id)
        except Exception:
            log.exception("explanation_lookup_failed")
            raise

        if explanation is None:
            raise ValueError(
                f"Explanation {explanation_id} does not exist."
            )

        # Create and persist bookmark
        bookmark = Bookmark(
            id=uuid4(),
            user_id=user.id,
            explanation_id=explanation_id,
            tags=tags or [],
            created_at=datetime.now(timezone.utc),
        )

        try:
            bookmark = await self._library_repo.add_bookmark(bookmark)
        except Exception:
            log.exception("bookmark_save_failed")
            raise

        # Update cached count on the user
        user.bookmarks_count += 1
        try:
            await self._user_repo.update(user)
        except Exception:
            log.warning("user_bookmark_count_update_failed", exc_info=True)

        log.info(
            "bookmark_added",
            bookmark_id=str(bookmark.id),
        )
        return bookmark

    async def remove_bookmark(
        self, telegram_id: int, explanation_id: UUID
    ) -> None:
        """Remove a bookmark from the user's library.

        Parameters
        ----------
        telegram_id:
            The Telegram user ID.
        explanation_id:
            UUID of the explanation to un-bookmark.

        Raises
        ------
        UserNotFoundError
            If the user does not exist.
        """
        log = logger.bind(
            telegram_id=telegram_id,
            explanation_id=str(explanation_id),
        )
        log.info("remove_bookmark")

        try:
            user = await self._user_repo.get_by_telegram_id(telegram_id)
        except Exception:
            log.exception("user_lookup_failed")
            raise

        if user is None:
            raise UserNotFoundError(
                f"User with telegram_id={telegram_id} not found."
            )

        try:
            await self._library_repo.remove_bookmark(
                user_id=user.id, explanation_id=explanation_id
            )
        except Exception:
            log.exception("bookmark_removal_failed")
            raise

        # Decrement cached count (floor at 0)
        if user.bookmarks_count > 0:
            user.bookmarks_count -= 1
            try:
                await self._user_repo.update(user)
            except Exception:
                log.warning("user_bookmark_count_update_failed", exc_info=True)

        log.info("bookmark_removed")

    async def get_library(
        self,
        telegram_id: int,
        page: int = 1,
        per_page: int = 5,
    ) -> tuple[list[Bookmark], int]:
        """Return a paginated list of the user's bookmarks plus total count.

        Parameters
        ----------
        telegram_id:
            The Telegram user ID.
        page:
            1-indexed page number (default 1).
        per_page:
            Number of bookmarks per page (default 5).

        Returns
        -------
        tuple[list[Bookmark], int]
            A tuple of ``(bookmarks, total_count)``.

        Raises
        ------
        UserNotFoundError
            If the user does not exist.
        """
        log = logger.bind(
            telegram_id=telegram_id, page=page, per_page=per_page
        )

        try:
            user = await self._user_repo.get_by_telegram_id(telegram_id)
        except Exception:
            log.exception("user_lookup_failed")
            raise

        if user is None:
            raise UserNotFoundError(
                f"User with telegram_id={telegram_id} not found."
            )

        page = max(1, page)
        per_page = max(1, min(per_page, 100))

        try:
            bookmarks = await self._library_repo.get_user_bookmarks(
                user_id=user.id, page=page, per_page=per_page
            )
            total = await self._library_repo.count_bookmarks(user_id=user.id)
        except Exception:
            log.exception("library_fetch_failed")
            raise

        log.info(
            "library_fetched",
            bookmark_count=len(bookmarks),
            total=total,
        )
        return bookmarks, total

    async def search_library(
        self, telegram_id: int, query: str
    ) -> list[Bookmark]:
        """Search the user's bookmarks by tag.

        Parameters
        ----------
        telegram_id:
            The Telegram user ID.
        query:
            The tag string to search for.

        Returns
        -------
        list[Bookmark]
            Matching bookmarks.

        Raises
        ------
        UserNotFoundError
            If the user does not exist.
        """
        log = logger.bind(telegram_id=telegram_id, query=query)

        try:
            user = await self._user_repo.get_by_telegram_id(telegram_id)
        except Exception:
            log.exception("user_lookup_failed")
            raise

        if user is None:
            raise UserNotFoundError(
                f"User with telegram_id={telegram_id} not found."
            )

        if not query.strip():
            return []

        try:
            results = await self._library_repo.search_bookmarks(
                user_id=user.id, tag=query.strip()
            )
        except Exception:
            log.exception("bookmark_search_failed")
            raise

        log.info("library_search_complete", result_count=len(results))
        return results

    async def get_bookmark_count(self, telegram_id: int) -> int:
        """Return the total number of bookmarks for a user.

        Parameters
        ----------
        telegram_id:
            The Telegram user ID.

        Returns
        -------
        int
            Bookmark count (0 if the user does not exist).
        """
        log = logger.bind(telegram_id=telegram_id)

        try:
            user = await self._user_repo.get_by_telegram_id(telegram_id)
        except Exception:
            log.exception("user_lookup_failed")
            return 0

        if user is None:
            return 0

        try:
            return await self._library_repo.count_bookmarks(user_id=user.id)
        except Exception:
            log.exception("bookmark_count_fetch_failed")
            return 0
