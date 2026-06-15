"""
SQL implementation of the ``ExplanationRepository`` port.

Maps between ``ExplanationModel`` (ORM) and ``Explanation`` (domain entity).
Supports LIKE-based topic search, paginated listing, and user-scoped counts.
"""

from __future__ import annotations

from uuid import UUID

import structlog
from sqlalchemy import func, select

from ezexplain.domain.entities import Explanation
from ezexplain.domain.ports import ExplanationRepository
from ezexplain.domain.value_objects import DifficultyLevel

from ..database import get_session
from ..models import ExplanationModel

logger = structlog.get_logger()


class SqlExplanationRepository(ExplanationRepository):
    """Explanation repository backed by SQLAlchemy async sessions.

    Each method creates its own database session via ``get_session()``.
    """

    # ------------------------------------------------------------------
    # Mapping helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _to_domain(orm: ExplanationModel) -> Explanation:
        """Convert an ORM ``ExplanationModel`` to a domain ``Explanation``."""
        return Explanation(
            id=orm.id,
            user_id=orm.user_id,
            topic=orm.topic,
            topic_language=orm.topic_language,
            level=DifficultyLevel(orm.level),
            content=orm.content,
            core_idea=orm.core_idea,
            key_takeaway=orm.key_takeaway,
            analogy=orm.analogy,
            related_topics=list(orm.related_topics or []),
            groq_model=orm.groq_model,
            latency_ms=orm.latency_ms,
            tokens_used=orm.tokens_used,
            feedback_score=orm.feedback_score,
            created_at=orm.created_at,
        )

    @staticmethod
    def _from_domain(
        entity: Explanation,
        orm: ExplanationModel | None = None,
    ) -> ExplanationModel:
        """Populate (or create) an ORM model from a domain entity."""
        if orm is None:
            orm = ExplanationModel(id=entity.id)

        orm.user_id = entity.user_id
        orm.topic = entity.topic
        orm.topic_language = entity.topic_language
        orm.level = entity.level.value
        orm.content = entity.content
        orm.core_idea = entity.core_idea
        orm.key_takeaway = entity.key_takeaway
        orm.analogy = entity.analogy
        orm.related_topics = entity.related_topics
        orm.groq_model = entity.groq_model
        orm.latency_ms = entity.latency_ms
        orm.tokens_used = entity.tokens_used
        orm.feedback_score = entity.feedback_score
        orm.created_at = entity.created_at
        return orm

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def save(self, explanation: Explanation) -> Explanation:
        """Persist a new explanation."""
        log = logger.bind(
            explanation_id=str(explanation.id),
            user_id=str(explanation.user_id),
            topic=explanation.topic,
        )
        async with get_session() as session:
            try:
                orm = self._from_domain(explanation)
                session.add(orm)
                await session.flush()
                await session.refresh(orm)
                log.info("explanation_saved")
                return self._to_domain(orm)
            except Exception as exc:
                log.error("explanation_save_error", error=str(exc))
                raise

    async def get_by_id(self, id: UUID) -> Explanation | None:
        """Retrieve an explanation by its unique ID."""
        log = logger.bind(explanation_id=str(id))
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(ExplanationModel).where(ExplanationModel.id == id)
                )
                orm = result.scalar_one_or_none()
                if orm is None:
                    log.debug("explanation_not_found")
                    return None
                log.debug("explanation_fetched")
                return self._to_domain(orm)
            except Exception as exc:
                log.error("explanation_get_by_id_error", error=str(exc))
                raise

    async def get_by_user(
        self, user_id: UUID, limit: int, offset: int
    ) -> list[Explanation]:
        """Return paginated explanations for a given user, newest first."""
        log = logger.bind(
            user_id=str(user_id), limit=limit, offset=offset
        )
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(ExplanationModel)
                    .where(ExplanationModel.user_id == user_id)
                    .order_by(ExplanationModel.created_at.desc())
                    .offset(offset)
                    .limit(limit)
                )
                orms = result.scalars().all()
                log.debug("explanations_fetched", count=len(orms))
                return [self._to_domain(o) for o in orms]
            except Exception as exc:
                log.error("explanations_get_by_user_error", error=str(exc))
                raise

    async def search_by_topic(
        self, user_id: UUID, query: str
    ) -> list[Explanation]:
        """Search a user's explanations by topic text (case-insensitive LIKE)."""
        log = logger.bind(user_id=str(user_id), query=query)
        async with get_session() as session:
            try:
                pattern = f"%{query}%"
                result = await session.execute(
                    select(ExplanationModel)
                    .where(
                        ExplanationModel.user_id == user_id,
                        ExplanationModel.topic.ilike(pattern),
                    )
                    .order_by(ExplanationModel.created_at.desc())
                )
                orms = result.scalars().all()
                log.debug("explanations_searched", count=len(orms))
                return [self._to_domain(o) for o in orms]
            except Exception as exc:
                log.error("explanations_search_error", error=str(exc))
                raise

    async def count_by_user(self, user_id: UUID) -> int:
        """Return the total number of explanations a user has."""
        log = logger.bind(user_id=str(user_id))
        async with get_session() as session:
            try:
                result = await session.execute(
                    select(func.count(ExplanationModel.id)).where(
                        ExplanationModel.user_id == user_id
                    )
                )
                count = result.scalar() or 0
                log.debug("explanations_counted", count=count)
                return count
            except Exception as exc:
                log.error("explanations_count_error", error=str(exc))
                raise
