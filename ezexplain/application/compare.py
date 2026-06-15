"""
CompareOrchestrator — generates a structured comparison between two or
more topics at a given difficulty level.

Uses caching to avoid redundant LLM calls for identical compare requests.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import structlog

from ezexplain.common.constants import CACHE_TTL_COMPARE
from ezexplain.domain import DifficultyLevel, TopicTooLongError

if TYPE_CHECKING:
    from ezexplain.common.constants import MAX_TOPIC_LENGTH
    from ezexplain.domain import CacheService
    from ezexplain.infrastructure.llm.fallback_chain import FallbackChain

logger = structlog.get_logger()


class CompareOrchestrator:
    """Generates structured comparisons between multiple topics.

    Parameters
    ----------
    llm:
        FallbackChain (or compatible LLM service) for generation.
    cache:
        Cache service to short-circuit repeated comparison requests.
    """

    def __init__(
        self,
        llm: FallbackChain,
        cache: CacheService,
    ) -> None:
        self._llm = llm
        self._cache = cache

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def compare(
        self,
        topics: list[str],
        level: DifficultyLevel,
        language: str = "en",
    ) -> dict:
        """Compare two or more topics at the given difficulty level.

        The result is a dictionary with three top-level keys:

        - ``similarities`` (list[str])
        - ``differences`` (list[dict]) — each dict has ``topic``,
          ``points`` (list[str])
        - ``connections`` (list[str])

        Parameters
        ----------
        topics:
            Two or more topic strings to compare.
        level:
            The difficulty level at which to frame the comparison.
        language:
            ISO 639-1 language code for the response (default ``"en"``).

        Returns
        -------
        dict
            The structured comparison result.

        Raises
        ------
        ValueError
            If fewer than two topics are provided.
        TopicTooLongError
            If any topic exceeds the maximum allowed length.
        """
        log = logger.bind(
            topics=topics, level=level.value, language=language
        )
        log.info("compare_requested")

        # --- Input validation ------------------------------------------------
        cleaned = [t.strip() for t in topics if t.strip()]
        if len(cleaned) < 2:
            raise ValueError(
                "At least two non-empty topics are required for comparison."
            )

        from ezexplain.common.constants import MAX_TOPIC_LENGTH

        for t in cleaned:
            if len(t) > MAX_TOPIC_LENGTH:
                raise TopicTooLongError(
                    f"Topic {t!r} exceeds {MAX_TOPIC_LENGTH} characters "
                    f"(got {len(t)})."
                )

        # --- Cache lookup ----------------------------------------------------
        # Use a deterministic key based on sorted topic hashes.
        topic_hash = ":".join(str(hash(t)) for t in sorted(cleaned))
        cache_key = f"compare:{topic_hash}:{level.value}:{language}"
        cached_raw: str | None = None

        try:
            cached_raw = await self._cache.get(cache_key)
        except Exception:
            log.warning("cache_get_failed", exc_info=True)

        if cached_raw is not None:
            try:
                result = json.loads(cached_raw)
                log.info("compare_cache_hit", key=cache_key)
                return result
            except (json.JSONDecodeError, TypeError):
                log.warning("compare_cache_corrupted")

        # --- LLM call --------------------------------------------------------
        from ezexplain.infrastructure.llm.prompt_builder import PromptBuilder
        from ezexplain.infrastructure.llm.structured_output import (
            StructuredOutputParser,
        )

        messages = PromptBuilder.build_compare_prompt(
            topics=cleaned, level=level
        )

        try:
            response_text = await self._llm.chat(
                messages, temperature=0.7, max_tokens=2048
            )
        except Exception:
            log.exception("llm_compare_failed")
            raise

        # --- Parse response --------------------------------------------------
        parsed = StructuredOutputParser.extract_json(response_text)
        if parsed is None:
            log.warning(
                "compare_parse_failed_using_fallback",
                preview=response_text[:200],
            )
            parsed = {
                "similarities": [],
                "differences": [],
                "connections": [],
            }

        # Normalise the response shape.
        result = {
            "similarities": parsed.get("similarities", []),
            "differences": parsed.get("differences", []),
            "connections": parsed.get("connections", parsed.get("relationships", [])),
        }

        # --- Cache result ----------------------------------------------------
        try:
            await self._cache.set(
                cache_key, json.dumps(result), ttl=CACHE_TTL_COMPARE
            )
        except Exception:
            log.warning("cache_set_failed", exc_info=True)

        log.info(
            "compare_complete",
            similarity_count=len(result["similarities"]),
            difference_count=len(result["differences"]),
        )
        return result
