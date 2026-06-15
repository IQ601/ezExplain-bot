"""
FeedbackOrchestrator — handles user ratings and comments on explanations.

Manages submission of feedback scores, computes average ratings, and
tracks per-user feedback counts.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

import structlog

from ezexplain.domain import Feedback, UserNotFoundError

if TYPE_CHECKING:
    from ezexplain.domain import (
        ExplanationRepository,
        FeedbackRepository,
        UserRepository,
    )

logger = structlog.get_logger()


class FeedbackOrchestrator:
    """Coordinates user feedback on explanations.

    Parameters
    ----------
    feedback_repo:
        Repository for persisting and querying :class:`Feedback` entities.
    explanation_repo:
        Repository used to verify that explanations exist and to update
        their aggregated feedback score.
    user_repo:
        Repository used to look up users by Telegram ID.
    """

    def __init__(
        self,
        feedback_repo: FeedbackRepository,
        explanation_repo: ExplanationRepository,
        user_repo: UserRepository,
    ) -> None:
        self._feedback_repo = feedback_repo
        self._explanation_repo = explanation_repo
        self._user_repo = user_repo

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def submit_feedback(
        self,
        telegram_id: int,
        explanation_id: UUID,
        score: int,
        comment: str | None = None,
    ) -> Feedback:
        """Submit a rating for an explanation.

        Parameters
        ----------
        telegram_id:
            The Telegram user ID.
        explanation_id:
            UUID of the explanation being rated.
        score:
            Rating from 1 to 5 inclusive.
        comment:
            Optional free-text comment.

        Returns
        -------
        Feedback
            The persisted feedback entity.

        Raises
        ------
        UserNotFoundError
            If the user does not exist.
        ValueError
            If the explanation does not exist or the score is out of range.
        """
        log = logger.bind(
            telegram_id=telegram_id,
            explanation_id=str(explanation_id),
            score=score,
        )
        log.info("submit_feedback")

        # --- Validate score range -------------------------------------------
        if not (1 <= score <= 5):
            raise ValueError(
                f"Feedback score must be between 1 and 5, got {score}."
            )

        # --- Resolve user ---------------------------------------------------
        try:
            user = await self._user_repo.get_by_telegram_id(telegram_id)
        except Exception:
            log.exception("user_lookup_failed")
            raise

        if user is None:
            raise UserNotFoundError(
                f"User with telegram_id={telegram_id} not found."
            )

        # --- Verify explanation exists --------------------------------------
        try:
            explanation = await self._explanation_repo.get_by_id(explanation_id)
        except Exception:
            log.exception("explanation_lookup_failed")
            raise

        if explanation is None:
            raise ValueError(
                f"Explanation {explanation_id} does not exist."
            )

        # --- Persist feedback -----------------------------------------------
        feedback = Feedback(
            id=uuid4(),
            explanation_id=explanation_id,
            user_id=user.id,
            score=score,
            comment=comment,
            created_at=datetime.now(timezone.utc),
        )

        try:
            feedback = await self._feedback_repo.save(feedback)
        except Exception:
            log.exception("feedback_save_failed")
            raise

        # --- Update explanation aggregated score -----------------------------
        try:
            avg = await self._feedback_repo.get_average_score(explanation_id)
            explanation.feedback_score = avg
            await self._explanation_repo.save(explanation)
        except Exception:
            log.warning("explanation_score_update_failed", exc_info=True)

        log.info(
            "feedback_submitted",
            feedback_id=str(feedback.id),
        )
        return feedback

    async def get_explanation_rating(
        self, explanation_id: UUID
    ) -> float | None:
        """Return the average rating for an explanation.

        Parameters
        ----------
        explanation_id:
            UUID of the explanation.

        Returns
        -------
        float | None
            The average score across all feedback submissions, or ``None``
            if no feedback exists yet.
        """
        log = logger.bind(explanation_id=str(explanation_id))

        try:
            avg = await self._feedback_repo.get_average_score(explanation_id)
        except Exception:
            log.exception("rating_fetch_failed")
            return None

        log.info("rating_fetched", average=avg)
        return avg

    async def get_user_feedback_count(self, telegram_id: int) -> int:
        """Return the total number of feedback submissions by a user.

        Parameters
        ----------
        telegram_id:
            The Telegram user ID.

        Returns
        -------
        int
            The feedback count (0 if the user does not exist).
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
            feedbacks = await self._feedback_repo.get_by_user(user.id)
            return len(feedbacks)
        except Exception:
            log.exception("feedback_count_fetch_failed")
            return 0
