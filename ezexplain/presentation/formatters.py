"""
Message formatting utilities and i18n helper for the presentation layer.

All public functions that produce user-facing text accept an optional *lang*
parameter so they can be wired to a per-user language preference later.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from telegram.constants import ParseMode

from ezexplain.domain.value_objects import DifficultyLevel

# ---------------------------------------------------------------------------
# i18n — minimal JSON-based translation loader
# ---------------------------------------------------------------------------

_I18N_DIR: Path = Path(__file__).resolve().parent.parent.parent / "i18n"
_TRANSLATIONS: dict[str, dict[str, Any]] = {}


def _load_translations() -> None:
    """Load all translation JSON files from the i18n directory."""
    if not _I18N_DIR.is_dir():
        _TRANSLATIONS["en"] = {}
        return
    for path in sorted(_I18N_DIR.glob("*.json")):
        lang = path.stem
        try:
            with open(path, encoding="utf-8") as fh:
                _TRANSLATIONS[lang] = json.load(fh)
        except (json.JSONDecodeError, OSError):
            _TRANSLATIONS[lang] = {}


def get_text(key: str, lang: str = "en", **fmt_kwargs: Any) -> str:
    """Resolve a dot-notation key from the translation files.

    Falls back to ``key`` when the translation is missing.

    Args:
        key: Dot-separated path into the JSON structure
            (e.g. ``"start.welcome"``).
        lang: ISO 639-1 language code (default ``"en"``).
        **fmt_kwargs: Optional format arguments for ``str.format()``.

    Returns:
        The translated and formatted string.
    """
    if not _TRANSLATIONS:
        _load_translations()

    value: Any = _TRANSLATIONS.get(lang, _TRANSLATIONS.get("en", {}))
    for part in key.split("."):
        if isinstance(value, dict):
            value = value.get(part, "")
        else:
            return key

    if not isinstance(value, str):
        return key

    if fmt_kwargs:
        try:
            value = value.format(**fmt_kwargs)
        except (KeyError, ValueError):
            pass

    return value


# ---------------------------------------------------------------------------
# Markdown escaping (Telegram MarkdownV2)
# ---------------------------------------------------------------------------

_MARKDOWN_ESCAPE_RE: re.Pattern[str] = re.compile(r"([_*\[\]()~`>#+\-=\|{}\.!])")


def escape_markdown(text: str) -> str:
    """Escape Telegram MarkdownV2 special characters.

    Args:
        text: Raw text that may contain Markdown special characters.

    Returns:
        Escaped text safe for use with ``parse_mode="MarkdownV2"``.
    """
    return _MARKDOWN_ESCAPE_RE.sub(r"\\\1", text)


# ---------------------------------------------------------------------------
# Message splitting
# ---------------------------------------------------------------------------


def split_message(
    text: str,
    max_len: int = 4096,
) -> list[str]:
    """Split a long message on paragraph breaks, respecting *max_len*.

    Each chunk is guaranteed to be at most ``max_len`` characters.
    Paragraphs that are themselves longer than ``max_len`` are hard-split.

    Args:
        text: The full message text.
        max_len: Maximum allowed length per chunk (Telegram limit is 4096).

    Returns:
        A list of message chunks ready to be sent separately.
    """
    if len(text) <= max_len:
        return [text]

    chunks: list[str] = []
    paragraphs: list[str] = text.split("\n\n")

    current: list[str] = []
    current_len: int = 0

    for para in paragraphs:
        para_len: int = len(para) + 2  # +2 for "\n\n" separator
        if current_len + para_len <= max_len:
            current.append(para)
            current_len += para_len
        else:
            if current:
                chunks.append("\n\n".join(current))
            # If the paragraph alone exceeds max_len, hard-split it
            if para_len - 2 > max_len:
                for i in range(0, len(para), max_len):
                    chunks.append(para[i : i + max_len])
                current = []
                current_len = 0
            else:
                current = [para]
                current_len = para_len

    if current:
        chunks.append("\n\n".join(current))

    return chunks


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------


def format_topic_header(topic: str, level: DifficultyLevel) -> str:
    """Build a short header with the level icon and topic name.

    Args:
        topic: The requested topic.
        level: The chosen difficulty level.

    Returns:
        A Markdown-formatted header string.
    """
    escaped: str = escape_markdown(topic)
    return f"{level.icon()} *{escaped}* — {escape_markdown(level.label())}"


def format_explanation(
    explanation: Any,
    level: DifficultyLevel,
    lang: str = "en",
) -> str:
    """Build the full explanation message body.

    Args:
        explanation: An object (or dict-like) with attributes ``core_idea``,
            ``content``, ``key_takeaway``, ``analogy``, and ``related_topics``.
        level: The difficulty level used for this explanation.
        lang: Language code for UI strings.

    Returns:
        A fully formatted Markdown string.
    """
    parts: list[str] = []

    # Header
    header: str = format_topic_header(
        getattr(explanation, "topic", "Topic"),
        level,
    )
    parts.append(header)
    parts.append("")

    # Core idea
    core: str = getattr(explanation, "core_idea", "") or ""
    if core:
        parts.append(get_text("explanation.core_idea", lang, text=escape_markdown(core)))
        parts.append("")

    # Main content
    content: str = getattr(explanation, "content", "") or ""
    if content:
        parts.append(escape_markdown(content))
        parts.append("")

    # Key takeaway
    takeaway: str = getattr(explanation, "key_takeaway", "") or ""
    if takeaway:
        parts.append(f"*{get_text('explanation.takeaway', lang, text='')}*")
        parts.append(escape_markdown(takeaway))
        parts.append("")

    # Analogy
    analogy: str | None = getattr(explanation, "analogy", None)
    if analogy:
        parts.append(f"\U0001f9e0 *Analogy:* {escape_markdown(analogy)}")
        parts.append("")

    return "\n".join(parts)


def format_quiz_question(question: Any, num: int, lang: str = "en") -> str:
    """Format a quiz question as Markdown text.

    Args:
        question: An object with ``question`` and ``options`` attributes.
        num: The 1-indexed question number.
        lang: Language code for UI strings.

    Returns:
        A formatted question string (without the option buttons).
    """
    q_text: str = getattr(question, "question", "Question")
    labels: tuple[str, ...] = ("A", "B", "C", "D")
    lines: list[str] = [
        f"*{get_text('quiz.question', lang, number=num, text=escape_markdown(q_text))}*",
        "",
    ]
    options: list[str] = getattr(question, "options", [])
    for i, opt in enumerate(options[:4]):
        lines.append(f"  {labels[i]}: {escape_markdown(opt)}")
    lines.append("")
    lines.append("_Tap your answer above._")
    return "\n".join(lines)


def format_quiz_result(
    correct: bool,
    correct_answer: str,
    explanation: str,
    lang: str = "en",
) -> str:
    """Format the correct/wrong answer feedback.

    Args:
        correct: Whether the user answered correctly.
        correct_answer: The text of the correct answer.
        explanation: Explanation of why the answer is correct.
        lang: Language code for UI strings.

    Returns:
        A formatted Markdown string.
    """
    if correct:
        heading: str = get_text("quiz.correct", lang, answer="", explanation="")
        icon: str = "✅"
    else:
        heading = get_text(
            "quiz.wrong", lang, answer=escape_markdown(correct_answer), explanation=""
        )
        icon = "❌"

    lines: list[str] = [
        f"{icon} *{heading}*",
        "",
    ]
    if not correct:
        lines.append(f"*Correct answer:* {escape_markdown(correct_answer)}")
        lines.append("")
    lines.append(escape_markdown(explanation))
    return "\n".join(lines)


def format_quiz_score(
    correct: int,
    total: int,
    lang: str = "en",
) -> str:
    """Format the final quiz score.

    Args:
        correct: Number of correct answers.
        total: Total number of questions.
        lang: Language code for UI strings.

    Returns:
        A formatted Markdown string.
    """
    percent: float = (correct / total * 100) if total > 0 else 0
    score_text: str = get_text(
        "quiz.score", lang, correct=correct, total=total, percent=f"{percent:.0f}"
    )
    perfect_text: str = get_text("quiz.perfect", lang) if percent == 100 else ""
    icon: str = "\U0001f3c6" if percent >= 80 else "\U0001f4aa" if percent >= 50 else "\U0001f4da"

    lines: list[str] = [
        f"{icon} *{score_text}*",
    ]
    if perfect_text:
        lines.append("")
        lines.append(f"✨ {perfect_text}")
    return "\n".join(lines)


def format_stats(
    total_queries: int = 0,
    streak: int = 0,
    bookmarks: int = 0,
    achievements: int = 0,
    lang: str = "en",
) -> str:
    """Format user statistics as a Markdown message.

    Args:
        total_queries: Lifetime explanation request count.
        streak: Current daily streak.
        bookmarks: Number of saved bookmarks.
        achievements: Number of unlocked achievements.
        lang: Language code for UI strings.

    Returns:
        A formatted Markdown string.
    """
    parts: list[str] = [
        f"\U0001f4ca *{get_text('stats.title', lang)}*",
        "",
        f"\U0001f4ac {get_text('stats.total_queries', lang, count=total_queries)}",
        f"\U0001f525 {get_text('stats.streak', lang, days=streak)}",
        f"\U0001f516 {get_text('stats.bookmarks', lang, count=bookmarks)}",
        f"\U0001f3c6 {get_text('stats.achievements', lang, count=achievements)}",
    ]
    return "\n".join(parts)


def format_compare_result(
    topic_a: str,
    topic_b: str,
    result: Any,
    level: DifficultyLevel,
    lang: str = "en",
) -> str:
    """Format a compare result as Markdown.

    Args:
        topic_a: First topic name.
        topic_b: Second topic name.
        result: An object with attributes ``similarities``, ``differences``,
            and ``connection``.
        level: The difficulty level used for comparison.
        lang: Language code for UI strings.

    Returns:
        A formatted Markdown string.
    """
    parts: list[str] = [
        f"\U0001f504 *{get_text('compare.title', lang, a=escape_markdown(topic_a), b=escape_markdown(topic_b))}*",
        f"{level.icon()} {escape_markdown(level.label())}",
        "",
        f"\U0001f91d *{get_text('compare.similarities', lang)}*",
        escape_markdown(getattr(result, "similarities", "") or ""),
        "",
        f"\U0001f500 *{get_text('compare.differences', lang)}*",
        escape_markdown(getattr(result, "differences", "") or ""),
        "",
        f"\U0001f517 *{get_text('compare.connection', lang)}*",
        escape_markdown(getattr(result, "connection", "") or ""),
    ]
    return "\n".join(parts)
