"""
SQL implementation of the ``QuizRepository`` port.

Handles persistence of quizzes (including JSON-serialised questions),
retrieval by explanation, and aggregate user statistics.
"""

from __future__ import annotations

from uuid import UUID

import structlog
from sqlalchemy import func, select

from ezexplain.domain.entities import Quiz, QuizQuestion
from ezexplain.domain.ports import QuizRepository

from ..database import get_session
from ..models import ExplanationModel, QuizModel

logger = structlog.get_logger()


class SqlQuizRepository(QuizRepository):
    """Quiz repository backed by SQLAlchemy async sessions.

    Each method creates its own database session via ``get_session()``.
    """

    # ------------------------------------------------------------------
    # Mapping helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _to_domain(orm: QuizModel) -> Quiz:
        """Convert an ORM ``QuizModel`` to a domain ``Quiz``."""
        questions = []
        for q_data in orm.questions or []:
            try:
                questions.append(QuizQuestion(**q_data))
            except (TypeError, ValueError) as exc:
                logger.warning(
                    "quiz_question_deserialisation_skipped",
                    error=str(exc),
                    data=q_data,
                )
        return Quiz(
            id=orm.id,
            explanation_id=orm.explanation_id,
            questions=questions,
            score=orm.score,
            total=orm.total,
            completed=orm.completed,
            created_at=orm.created_at,
        )

    @staticmethod
    def _from_domain(
        entity: Quiz,
        orm: QuizModel | None = None,
    ) -> QuizModel:
        """Populate (or create) an ORM model from a domain entity."""
        if orm is None:
            orm = QuizModel(id=entity.id)

        orm.explanation_id = entity.explanation_id
        orm.questions = [q.model_dump() for q in entity.questions]
        orm.score = entity.score
        orm.total = entity.total
        orm.completed = entity.completed
        orm.created_at = entity.created_at
        return orm

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def save(self, quiz: Quiz) -> Quiz:
        """Persist a new quiz."""
        log = logger.bind(
            quiz_id=str(quiz.id),
            explanation_id=str(quiz.explanation_id),
        )
        async with get_session() as session:
            try:
                orm = self._from_domain(quiz)
                session.add(orm)
                await session.flush()
                await session.refresh(orm)
                log.info("quiz_saved", total_questions=len(quiz.questions))
                return self._to_domain(orm)
            except Exception as exc:
                log.error("quiz_save_error", error=str(exc))
                raise

    async def get_by_id(self, id: UUID) -> Quiz | None:
        """Retrieve a quiz by its unique ID."""
        log = logger.bind(quiz_id=str(id))
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(QuizModel).where(QuizModel.id == id)
                )
                orm = result.scalar_one_or_none()
                if orm is None:
                    log.debug("quiz_not_found")
                    return None
                log.debug("quiz_fetched")
                return self._to_domain(orm)
            except Exception as exc:
                log.error("quiz_get_by_id_error", error=str(exc))
                raise

    async def get_by_explanation(
        self, explanation_id: UUID
    ) -> list[Quiz]:
        """Retrieve all quizzes associated with a given explanation."""
        log = logger.bind(explanation_id=str(explanation_id))
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(QuizModel)
                    .where(QuizModel.explanation_id == explanation_id)
                    .order_by(QuizModel.created_at.desc())
                )
                orms = result.scalars().all()
                log.debug("quizzes_fetched", count=len(orms))
                return [self._to_domain(o) for o in orms]
            except Exception as exc:
                log.error("quizzes_get_by_explanation_error", error=str(exc))
                raise

    async def get_user_stats(self, user_id: UUID) -> dict:
        """Return aggregate quiz statistics for a user.

        The returned dict contains: ``total_quizzes``, ``total_score``,
        ``total_questions``, ``average_score``, and ``accuracy_pct``.
        """
        log = logger.bind(user_id=str(user_id))
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(
                        func.count(QuizModel.id).label("total_quizzes"),
                        func.coalesce(func.sum(QuizModel.score), 0).label(
                            "total_score"
                        ),
                        func.coalesce(func.sum(QuizModel.total), 0).label(
                            "total_questions"
                        ),
                    )
                    .select_from(QuizModel)
                    .join(
                        ExplanationModel,
                        QuizModel.explanation_id == ExplanationModel.id,
                    )
                    .where(ExplanationModel.user_id == user_id)
                )
                row = result.one()

                total_quizzes = row.total_quizzes or 0
                total_score = row.total_score or 0
                total_questions = row.total_questions or 0

                if total_questions > 0:
                    average_score = round(total_score / total_questions, 2)
                    accuracy_pct = round(
                        (total_score / total_questions) * 100, 1
                    )
                else:
                    average_score = 0.0
                    accuracy_pct = 0.0

                stats = {
                    "total_quizzes": total_quizzes,
                    "total_score": total_score,
                    "total_questions": total_questions,
                    "average_score": average_score,
                    "accuracy_pct": accuracy_pct,
                }
                log.debug("user_quiz_stats", **stats)
                return stats
            except Exception as exc:
                log.error("quiz_stats_error", error=str(exc))
                raise
