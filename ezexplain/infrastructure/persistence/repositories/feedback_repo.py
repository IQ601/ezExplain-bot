"""
SQL implementation of the ``FeedbackRepository`` port.

Handles persistence of user feedback / ratings on explanations,
including aggregate score computation.
"""

from __future__ import annotations

from uuid import UUID

import structlog
from sqlalchemy import func, select

from ezexplain.domain.entities import Feedback
from ezexplain.domain.ports import FeedbackRepository

from ..database import get_session
from ..models import FeedbackModel

logger = structlog.get_logger()


class SqlFeedbackRepository(FeedbackRepository):
    """Feedback repository backed by SQLAlchemy async sessions.

    Each method creates its own database session via ``get_session()``.
    """

    # ------------------------------------------------------------------
    # Mapping helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _to_domain(orm: FeedbackModel) -> Feedback:
        """Convert an ORM ``FeedbackModel`` to a domain ``Feedback``."""
        return Feedback(
            id=orm.id,
            explanation_id=orm.explanation_id,
            user_id=orm.user_id,
            score=orm.score,
            comment=orm.comment,
            created_at=orm.created_at,
        )

    @staticmethod
    def _from_domain(
        entity: Feedback,
        orm: FeedbackModel | None = None,
    ) -> FeedbackModel:
        """Populate (or create) an ORM model from a domain entity."""
        if orm is None:
            orm = FeedbackModel(id=entity.id)

        orm.explanation_id = entity.explanation_id
        orm.user_id = entity.user_id
        orm.score = entity.score
        orm.comment = entity.comment
        orm.created_at = entity.created_at
        return orm

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def save(self, feedback: Feedback) -> Feedback:
        """Persist a new feedback entry."""
        log = logger.bind(
            explanation_id=str(feedback.explanation_id),
            user_id=str(feedback.user_id),
            score=feedback.score,
        )
        async with get_session() as session:
            try:
                orm = self._from_domain(feedback)
                session.add(orm)
                await session.flush()
                await session.refresh(orm)
                log.info("feedback_saved")
                return self._to_domain(orm)
            except Exception as exc:
                log.error("feedback_save_error", error=str(exc))
                raise

    async def get_by_explanation(
        self, explanation_id: UUID
    ) -> list[Feedback]:
        """Retrieve all feedback entries for a given explanation."""
        log = logger.bind(explanation_id=str(explanation_id))
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(FeedbackModel)
                    .where(FeedbackModel.explanation_id == explanation_id)
                    .order_by(FeedbackModel.created_at.desc())
                )
                orms = result.scalars().all()
                log.debug("feedback_fetched", count=len(orms))
                return [self._to_domain(o) for o in orms]
            except Exception as exc:
                log.error("feedback_get_by_explanation_error", error=str(exc))
                raise

    async def get_by_user(self, user_id: UUID) -> list[Feedback]:
        """Retrieve all feedback entries submitted by a given user."""
        log = logger.bind(user_id=str(user_id))
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(FeedbackModel)
                    .where(FeedbackModel.user_id == user_id)
                    .order_by(FeedbackModel.created_at.desc())
                )
                orms = result.scalars().all()
                log.debug("feedback_fetched_by_user", count=len(orms))
                return [self._to_domain(o) for o in orms]
            except Exception as exc:
                log.error("feedback_get_by_user_error", error=str(exc))
                raise

    async def get_average_score(self, explanation_id: UUID) -> float | None:
        """Return the average feedback score for an explanation, or None."""
        log = logger.bind(explanation_id=str(explanation_id))
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(func.avg(FeedbackModel.score)).where(
                        FeedbackModel.explanation_id == explanation_id
                    )
                )
                avg = result.scalar()
                if avg is not None:
                    avg = round(float(avg), 2)
                log.debug("average_score", score=avg)
                return avg
            except Exception as exc:
                log.error("feedback_average_error", error=str(exc))
                raise

    async def count_by_user(self, user_id: UUID) -> int:
        """Return the total number of feedback entries a user has submitted."""
        log = logger.bind(user_id=str(user_id))
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(func.count(FeedbackModel.id)).where(
                        FeedbackModel.user_id == user_id
                    )
                )
                count = result.scalar() or 0
                log.debug("feedback_counted", count=count)
                return count
            except Exception as exc:
                log.error("feedback_count_error", error=str(exc))
                raise
