"""
Parser that extracts structured JSON from free-form LLM responses.

The LLM is instructed to output JSON, but in practice the response may be
wrapped in markdown code fences, preceded by commentary, or contain trailing
text.  ``StructuredOutputParser`` tries multiple extraction strategies and
falls back gracefully.
"""

from __future__ import annotations

import json
import re

import structlog

logger = structlog.get_logger()


class StructuredOutputParser:
    """Extract and parse structured JSON from raw LLM output."""

    @staticmethod
    def extract_json(text: str) -> dict | None:
        """Attempt to extract a JSON object from arbitrary text.

        Strategies tried in order:
        1. Direct ``json.loads`` on the full text.
        2. First `````json````` (or ````` `````) code block.
        3. First ``{`` … ``}`` group via regex.

        Args:
            text: The raw LLM response.

        Returns:
            A parsed ``dict``, or ``None`` if no valid JSON could be extracted.
        """
        text = text.strip()
        if not text:
            logger.warning("json_parse_empty_input")
            return None

        # Strategy 1: direct parse
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # Strategy 2: markdown code block (with or without language hint)
        match = re.search(
            r"```(?:json)?\s*\n?(.*?)\n?```",
            text,
            re.DOTALL,
        )
        if match:
            candidate = match.group(1).strip()
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                pass

        # Strategy 3: first { ... } block
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            candidate = match.group(0)
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                pass

        logger.error(
            "json_parse_failed_all_strategies",
            preview=text[:300],
        )
        return None

    @staticmethod
    def parse_explanation(text: str) -> dict:
        """Parse an LLM explanation response into a structured dict.

        This method is opinionated — it expects the JSON to contain the keys
        ``core_idea``, ``explanation``, ``key_takeaway``, ``analogy``,
        ``related_topics``, and ``difficulty_assessment``.  If parsing fails
        entirely, the raw text is returned as the ``explanation`` value.

        Args:
            text: Raw LLM output.

        Returns:
            A dict with at least the keys listed above — missing keys
            default to sensible empty values.
        """
        parsed = StructuredOutputParser.extract_json(text)

        if parsed is not None:
            return {
                "core_idea": parsed.get("core_idea", ""),
                "explanation": parsed.get("explanation", text),
                "key_takeaway": parsed.get("key_takeaway", ""),
                "analogy": parsed.get("analogy"),
                "related_topics": parsed.get("related_topics", []),
                "difficulty_assessment": parsed.get(
                    "difficulty_assessment", "just_right"
                ),
            }

        # Fallback: wrap the raw text as-is
        logger.warning("explanation_parse_fallback_raw_text")
        return {
            "core_idea": "",
            "explanation": text,
            "key_takeaway": "",
            "analogy": None,
            "related_topics": [],
            "difficulty_assessment": "just_right",
        }

    @staticmethod
    def parse_quiz(text: str) -> list[dict] | None:
        """Parse an LLM quiz response into a list of question dicts.

        Expects the JSON to contain a ``"questions"`` array.  Returns
        ``None`` if parsing fails entirely.

        Args:
            text: Raw LLM output.

        Returns:
            A list of question dicts, or ``None``.
        """
        parsed = StructuredOutputParser.extract_json(text)
        if parsed is None:
            return None

        questions = parsed.get("questions", [])
        if not isinstance(questions, list):
            logger.warning("quiz_parse_questions_not_a_list")
            return None

        validated = []
        for idx, q in enumerate(questions):
            if not isinstance(q, dict):
                continue
            if not all(k in q for k in ("question", "options", "correct_index")):
                logger.warning("quiz_question_missing_keys", index=idx)
                continue
            validated.append(q)

        if not validated:
            logger.warning("quiz_parse_no_valid_questions")
            return None

        return validated
