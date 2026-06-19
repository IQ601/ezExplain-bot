"""
LLM client — Groq API wrapper with fallback chain and structured output parsing.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

import groq
import structlog
from groq import AsyncGroq

from config import settings
from ezexplain.common.constants import FALLBACK_MODELS

logger = structlog.get_logger(__name__)

# ── Exceptions ──────────────────────────────────────────────────────────────


class LlmError(Exception):
    """Base for all LLM errors."""


class AllModelsExhausted(LlmError):
    """All fallback models failed."""


# ── Groq Client ─────────────────────────────────────────────────────────────


class GroqClient:
    """Thin wrapper around ``groq.AsyncGroq`` with retry logic."""

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self._client = AsyncGroq(api_key=api_key or settings.groq_api_key)
        self.default_model = model or settings.groq_model
        self.max_retries = 3

    async def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> str:
        """Send a chat completion request. Returns the response text."""
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = await self._client.chat.completions.create(
                    messages=messages,
                    model=model or self.default_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                return resp.choices[0].message.content or ""
            except Exception as exc:
                last_error = exc
                if attempt < self.max_retries:
                    wait = 1.0 * (2 ** (attempt - 1))
                    logger.warning(
                        "groq_retry",
                        attempt=attempt,
                        model=model or self.default_model,
                        error=str(exc),
                        retry_in=wait,
                    )
                    time.sleep(wait)
        raise LlmError(f"Groq request failed after {self.max_retries} retries: {last_error}") from last_error

    async def transcribe(self, audio_data: bytes, filename: str = "audio.webm") -> str:
        """Transcribe audio using Groq's Whisper model."""
        import tempfile

        with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as f:
            f.write(audio_data)
            tmp = f.name

        try:
            with open(tmp, "rb") as f:
                resp = await self._client.audio.transcriptions.create(
                    file=(filename, f),
                    model="whisper-large-v3-turbo",
                )
            return resp.text or ""
        finally:
            import os
            os.unlink(tmp)


# ── Fallback Chain ──────────────────────────────────────────────────────────


class FallbackChain:
    """Try multiple models in sequence until one succeeds."""

    def __init__(
        self, client: GroqClient | None = None, models: list[str] | None = None
    ) -> None:
        self._client = client or GroqClient()
        self._models = models or FALLBACK_MODELS

    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> str:
        for model in self._models:
            try:
                text = await self._client.chat(
                    messages=messages,
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                if text.strip():
                    return text
            except LlmError:
                logger.warning("fallback_model_failed", model=model)
                continue
        raise AllModelsExhausted("All fallback models failed to produce a response")


# ── Structured Output Parsing ───────────────────────────────────────────────


def extract_json(text: str) -> dict[str, Any] | None:
    """Extract a JSON object from LLM output (handles markdown fences)."""
    # Try direct parse
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try ```json ... ``` blocks
    m = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            pass

    # Try first { ... } block (heuristic)
    start = text.find("{")
    if start >= 0:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break
    return None


def parse_explanation(text: str) -> dict[str, Any]:
    """Parse an explanation from LLM output. Returns a dict with defaults for missing keys."""
    raw = extract_json(text) or {}
    return {
        "core_idea": raw.get("core_idea", raw.get("explanation", "")) or "",
        "explanation": raw.get("explanation", raw.get("content", text)) or text[:2000],
        "key_takeaway": raw.get("key_takeaway", "") or "",
        "analogy": raw.get("analogy", "") or "",
        "related_topics": raw.get("related_topics", []),
        "difficulty_assessment": raw.get("difficulty_assessment", ""),
    }


def parse_quiz(text: str) -> list[dict[str, Any]] | None:
    """Parse a quiz (list of questions) from LLM output."""
    raw = extract_json(text)
    if not raw:
        return None
    questions = raw.get("questions") or raw.get("quiz_questions") or []
    if not isinstance(questions, list):
        return None
    result = []
    for q in questions:
        opts = q.get("options", [])
        if len(opts) != 4:
            continue
        correct = q.get("correct_index", 0)
        if not isinstance(correct, int) or correct < 0 or correct > 3:
            correct = 0
        result.append({
            "question": q.get("question", ""),
            "options": opts,
            "correct_index": correct,
            "explanation": q.get("explanation", ""),
        })
    return result or None


def parse_comparison(text: str) -> dict[str, Any]:
    """Parse a comparison from LLM output."""
    raw = extract_json(text) or {}
    return {
        "similarities": raw.get("similarities", []),
        "differences": raw.get("differences", []),
        "connections": raw.get("connections", raw.get("relationships", [])),
    }


# ── Prompt Templates ────────────────────────────────────────────────────────

_OUTPUT_SCHEMA = """{
    "core_idea": "string",
    "explanation": "string",
    "key_takeaway": "string",
    "analogy": "string (optional)",
    "related_topics": ["string"]
}"""

_QUIZ_SCHEMA = """{
    "questions": [
        {
            "question": "string",
            "options": ["A", "B", "C", "D"],
            "correct_index": 0,
            "explanation": "string"
        }
    ]
}"""

_COMPARE_SCHEMA = """{
    "similarities": ["string"],
    "differences": [{"aspect": "string", "a": "string", "b": "string"}],
    "connections": ["string"]
}"""


def explain_prompt(topic: str, level: str, language: str = "en") -> list[dict[str, str]]:
    """Build the system + user prompt for an explanation."""
    level_labels = {
        "eli5": "ELI5 (explain like I'm 5 — very simple, lots of analogies, max 100 words)",
        "eli10": "ELI10 (explain like I'm 10 — simple but more detail, max 200 words)",
        "high_school": "High School (proper terminology, one real-world example, max 500 words)",
        "university": "University (deep dive, edge cases, open research questions, max 1500 words)",
    }
    label = level_labels.get(level, "High School")

    return [
        {
            "role": "system",
            "content": (
                f"You are explaining '{topic}' at {label} level.\n"
                f"Respond in {language}.\n\n"
                "Rules:\n"
                "- BE ACCURATE. If unsure, say so.\n"
                "- If the topic is unclear or nonsensical, set core_idea to 'UNCLEAR'.\n"
                "- Include a key takeaway and at least one analogy when appropriate.\n"
                "- List 2-4 related topics.\n\n"
                f"Output JSON matching this schema:\n{_OUTPUT_SCHEMA}"
            ),
        },
        {
            "role": "user",
            "content": f"Explain {topic} at {level} level in {language}. Return ONLY valid JSON.",
        },
    ]


def quiz_prompt(topic: str, level: str, explanation_text: str) -> list[dict[str, str]]:
    """Build the prompt for quiz generation."""
    return [
        {
            "role": "system",
            "content": (
                f"Based on the explanation of '{topic}' below, generate exactly 5 "
                f"multiple-choice questions. Each has 4 options (A-D). "
                f"Questions must test understanding, not trivia. "
                f"Make them progressively harder.\n\n"
                f"Output JSON matching this schema:\n{_QUIZ_SCHEMA}"
            ),
        },
        {
            "role": "user",
            "content": f"Explanation:\n{explanation_text[:3000]}\n\nGenerate 5 quiz questions as JSON.",
        },
    ]


def compare_prompt(topics: list[str], level: str) -> list[dict[str, str]]:
    """Build the prompt for topic comparison."""
    topic_list = ", ".join(topics)
    return [
        {
            "role": "system",
            "content": (
                f"Compare these topics: {topic_list}\n"
                f"Level: {level}\n\n"
                f"Provide similarities, differences (per aspect), and "
                f"conceptual connections between them.\n\n"
                f"Output JSON matching this schema:\n{_COMPARE_SCHEMA}"
            ),
        },
        {
            "role": "user",
            "content": f"Compare {topic_list} at {level} level. Return ONLY valid JSON.",
        },
    ]
