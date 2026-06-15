"""
ExplainOrchestrator — coordinates the "explain this topic" use case.

Handles cache lookups, LLM calls with fallback, structured output parsing,
user lookup/creation, and persistence of Explanation entities.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

import structlog

from ezexplain.common.constants import CACHE_TTL_EXPLAIN
from ezexplain.domain import (
    DifficultyLevel,
    Explanation,
    Language,
    TopicTooLongError,
    TopicUnclearError,
    User,
)

if TYPE_CHECKING:
    from ezexplain.domain import (
        CacheService,
        ExplanationRepository,
        LlmService,
        UserRepository,
    )
    from ezexplain.infrastructure.llm.fallback_chain import FallbackChain
    from ezexplain.infrastructure.llm.prompt_builder import PromptBuilder
    from ezexplain.infrastructure.llm.structured_output import (
        StructuredOutputParser,
    )

logger = structlog.get_logger()


class ExplainOrchestrator:
    """Coordinates the full "explain a topic" workflow.

    Parameters
    ----------
    llm:
        Either a raw :class:`LlmService` adapter or a :class:`FallbackChain`
        that tries multiple models.  Both expose an ``async chat()`` method
        with the same signature.
    user_repo:
        Repository for persisting and retrieving :class:`User` entities.
    explanation_repo:
        Repository for persisting and retrieving :class:`Explanation` entities.
    cache:
        Cache service used to short-circuit repeated identical requests.
    """

    def __init__(
        self,
        llm: LlmService | FallbackChain,
        user_repo: UserRepository,
        explanation_repo: ExplanationRepository,
        cache: CacheService,
    ) -> None:
        self._llm = llm
        self._user_repo = user_repo
        self._explanation_repo = explanation_repo
        self._cache = cache

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def explain(
        self,
        telegram_id: int,
        topic: str,
        level: DifficultyLevel,
        language: str = "en",
    ) -> Explanation:
        """Explain *topic* at the given difficulty *level*.

        The method follows these steps:

        1.  Check the cache for a previously generated response.
        2.  If cached — deserialise and create a new :class:`Explanation` with
            the cached content (no LLM call).
        3.  If not cached — build a prompt, call the LLM (with fallback chain),
            measure latency, parse the structured response.
        4.  Validate the ``core_idea`` — if it equals ``"UNCLEAR"`` raise
            :class:`TopicUnclearError`.
        5.  Look up or create the :class:`User`.
        6.  Update user activity counters.
        7.  Persist a new :class:`Explanation` entity.
        8.  Cache the parsed response and return the entity.

        Parameters
        ----------
        telegram_id:
            The numeric Telegram ID of the requesting user.
        topic:
            The topic to explain.  Must be non-empty and at most
            ``MAX_TOPIC_LENGTH`` characters.
        level:
            The target difficulty level.
        language:
            ISO 639-1 code for the explanation language (default ``"en"``).

        Returns
        -------
        Explanation
            The newly created and persisted explanation entity.

        Raises
        ------
        TopicTooLongError
            If the topic exceeds the maximum allowed length.
        TopicUnclearError
            If the LLM indicates the topic is not a real / clear concept.
        """
        log = logger.bind(telegram_id=telegram_id, topic=topic, level=level.value)

        # --- Input validation ------------------------------------------------
        topic = topic.strip()
        if not topic:
            raise TopicUnclearError("Topic must be non-empty.")

        from ezexplain.common.constants import MAX_TOPIC_LENGTH

        if len(topic) > MAX_TOPIC_LENGTH:
            raise TopicTooLongError(
                f"Topic exceeds {MAX_TOPIC_LENGTH} characters "
                f"(got {len(topic)})."
            )

        # --- Cache lookup ----------------------------------------------------
        cache_key = f"explain:{hash(topic)}:{level.value}"
        cached_raw: str | None = None
        try:
            cached_raw = await self._cache.get(cache_key)
        except Exception:
            log.warning("cache_get_failed", exc_info=True)

        if cached_raw is not None:
            try:
                parsed = json.loads(cached_raw)
                log.info("cache_hit", key=cache_key)
                # Create a new Explanation from cached content so each request
                # gets its own entity (different user / id / timestamps).
                return await self._build_explanation(
                    telegram_id=telegram_id,
                    topic=topic,
                    level=level,
                    language=language,
                    parsed=parsed,
                    latency_ms=0,
                    tokens_used=0,
                    groq_model="(cache)",
                )
            except (json.JSONDecodeError, KeyError) as exc:
                log.warning("cache_corrupted", error=str(exc))

        # --- LLM call --------------------------------------------------------
        log.info("cache_miss", key=cache_key)

        # Lazy imports to avoid circular dependency at module level; the prompt
        # builder and parser live in the infra layer.
        from ezexplain.infrastructure.llm.prompt_builder import PromptBuilder
        from ezexplain.infrastructure.llm.structured_output import (
            StructuredOutputParser,
        )

        messages = PromptBuilder.build_explain_prompt(
            topic=topic, level=level, language=language
        )

        latency_ms = 0
        tokens_used = 0
        groq_model = ""
        start = time.monotonic()

        try:
            response_text = await self._llm.chat(
                messages,
                temperature=0.7,
                max_tokens=2048,
            )
        except Exception:
            log.exception("llm_chat_failed")
            raise

        latency_ms = int((time.monotonic() - start) * 1000)
        log = log.bind(latency_ms=latency_ms)

        # --- Parse response --------------------------------------------------
        parsed = StructuredOutputParser.parse_explanation(response_text)
        core_idea = (parsed.get("core_idea") or "").strip()

        # --- Validate clarity ------------------------------------------------
        if core_idea.upper() == "UNCLEAR":
            raise TopicUnclearError(
                f"The topic {topic!r} could not be understood clearly "
                f"by the model. Please try rephrasing."
            )

        # --- Persist user ----------------------------------------------------
        explanation = await self._build_explanation(
            telegram_id=telegram_id,
            topic=topic,
            level=level,
            language=language,
            parsed=parsed,
            latency_ms=latency_ms,
            tokens_used=tokens_used,
            groq_model=groq_model,
        )

        # --- Cache the parsed response (not the full entity) -----------------
        try:
            await self._cache.set(cache_key, json.dumps(parsed), ttl=CACHE_TTL_EXPLAIN)
        except Exception:
            log.warning("cache_set_failed", exc_info=True)

        log.info(
            "explain_complete",
            explanation_id=str(explanation.id),
            latency_ms=latency_ms,
        )
        return explanation

    async def get_history(
        self, telegram_id: int, limit: int = 10
    ) -> list[Explanation]:
        """Return the most recent explanations for a user.

        Parameters
        ----------
        telegram_id:
            The numeric Telegram ID.
        limit:
            Maximum number of explanations to return (default 10).

        Returns
        -------
        list[Explanation]
            The user's explanation history, newest first.
        """
        log = logger.bind(telegram_id=telegram_id, limit=limit)

        try:
            user = await self._user_repo.get_by_telegram_id(telegram_id)
        except Exception:
            log.exception("user_lookup_failed")
            return []

        if user is None:
            log.info("user_not_found_returning_empty_history")
            return []

        try:
            explanations = await self._explanation_repo.get_by_user(
                user_id=user.id, limit=limit, offset=0
            )
        except Exception:
            log.exception("history_fetch_failed")
            return []

        return explanations

    async def get_explanation(
        self, explanation_id: UUID
    ) -> Explanation | None:
        """Retrieve a single explanation by its ID.

        Parameters
        ----------
        explanation_id:
            The UUID of the explanation.

        Returns
        -------
        Explanation | None
            The explanation if found, else ``None``.
        """
        log = logger.bind(explanation_id=str(explanation_id))
        try:
            return await self._explanation_repo.get_by_id(explanation_id)
        except Exception:
            log.exception("explanation_fetch_failed")
            return None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _build_explanation(
        self,
        telegram_id: int,
        topic: str,
        level: DifficultyLevel,
        language: str,
        parsed: dict,
        latency_ms: int,
        tokens_used: int,
        groq_model: str,
    ) -> Explanation:
        """Look up / create the user, build an :class:`Explanation`, save it."""
        log = logger.bind(telegram_id=telegram_id)

        # Get or create User ------------------------------------------------
        user = await self._user_repo.get_by_telegram_id(telegram_id)
        if user is None:
            user = User(
                id=uuid4(),
                telegram_id=telegram_id,
                language=Language.from_telegram_code(language),
                created_at=datetime.now(timezone.utc),
                last_active=datetime.now(timezone.utc),
            )
            try:
                user = await self._user_repo.create(user)
                log.info("user_created", user_id=str(user.id))
            except Exception:
                log.exception("user_creation_failed")
                raise
        else:
            # Update active counters
            try:
                user.total_queries += 1
                user.level_pref = level
                user.last_active = datetime.now(timezone.utc)
                user = await self._user_repo.update(user)
            except Exception:
                log.warning("user_update_failed", exc_info=True)

        # Build and persist Explanation -------------------------------------
        now = datetime.now(timezone.utc)
        explanation = Explanation(
            id=uuid4(),
            user_id=user.id,
            topic=topic,
            topic_language=language,
            level=level,
            content=parsed.get("explanation", ""),
            core_idea=parsed.get("core_idea", ""),
            key_takeaway=parsed.get("key_takeaway", ""),
            analogy=parsed.get("analogy"),
            related_topics=parsed.get("related_topics", []),
            groq_model=groq_model,
            latency_ms=latency_ms,
            tokens_used=tokens_used,
            created_at=now,
        )

        try:
            explanation = await self._explanation_repo.save(explanation)
        except Exception:
            log.exception("explanation_save_failed")
            raise

        return explanation
