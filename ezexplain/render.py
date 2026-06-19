"""
Message formatting — all Telegram MarkdownV2 escaping is handled here.
"""

from __future__ import annotations

import re
from typing import Any

import structlog

from ezexplain.i18n import get_text
from ezexplain.keyboards import level_icon, level_label

logger = structlog.get_logger(__name__)

# Characters to escape in MarkdownV2: _*[]()~`>#+-=|{}.!
_ESCAPE_RE = re.compile(r"([_*\[\]()~`>#+\-=|{}.!])")


def escape(text: str) -> str:
    """Escape text for Telegram MarkdownV2."""
    return _ESCAPE_RE.sub(r"\\\1", text)


def split_message(text: str, max_len: int = 4096) -> list[str]:
    """Split long text into message-sized chunks at paragraph or sentence boundaries."""
    if len(text) <= max_len:
        return [text]

    chunks: list[str] = []
    while len(text) > max_len:
        cut = text.rfind("\n\n", 0, max_len)
        if cut < max_len // 2:
            cut = text.rfind(". ", 0, max_len)
        if cut < max_len // 2:
            cut = text.rfind(" ", 0, max_len)
        if cut < max_len // 2:
            cut = max_len
        else:
            cut += 1
        chunks.append(text[:cut].strip())
        text = text[cut:].strip()
    if text:
        chunks.append(text)
    return chunks


# ── Formatting ──────────────────────────────────────────────────────────────


def format_topic_header(topic: str, level: str) -> str:
    icon = level_icon(level)
    label = level_label(level)
    return f"{icon} *{escape(topic)}* — _{escape(label)}_"


def format_explanation(exp: dict[str, Any], lang: str = "en") -> str:
    """Format a full explanation for display."""
    level = exp.get("level", "high_school")
    topic = exp.get("topic", "")
    content = exp.get("content", "")
    core = exp.get("core_idea", "")
    takeaway = exp.get("key_takeaway", "")
    analogy = exp.get("analogy", "")
    related = exp.get("related_topics", [])

    lines: list[str] = [
        "━" * 32,
        format_topic_header(topic, level),
        "━" * 32,
        "",
    ]

    if core:
        lines.append(f"*{get_text('explanation.core_idea', lang, text=escape(core))}*")
        lines.append("")

    lines.append(escape(content))

    if takeaway:
        lines.append("")
        lines.append(get_text("explanation.takeaway", lang, text=escape(takeaway)))

    if analogy:
        lines.append("")
        lines.append(f"🔗 *{escape(get_text('explanation.analogy', lang))}*")
        lines.append(escape(analogy))

    if related:
        lines.append("")
        lines.append(get_text("explanation.related", lang, topics=escape(", ".join(related))))

    return "\n".join(lines)


def format_quiz_question(q: dict[str, Any], num: int, total: int, lang: str = "en") -> str:
    """Format a single quiz question with A/B/C/D options."""
    labels = ("A", "B", "C", "D")
    question_text = escape(q.get("question", ""))
    header = get_text("quiz.question", lang, number=str(num), text=question_text)

    lines = [f"*{escape(header)}* — *{num}/{total}*"]
    lines.append("")

    for i, opt in enumerate(q.get("options", [])):
        lines.append(f"  *{labels[i]}*\\. {escape(opt)}")

    return "\n".join(lines)


def format_quiz_result(correct: bool, correct_answer: str, explanation: str, lang: str = "en") -> str:
    """Format answer feedback."""
    if correct:
        return get_text("quiz.correct", lang, explanation=escape(explanation))
    else:
        return get_text("quiz.wrong", lang, answer=escape(correct_answer), explanation=escape(explanation))


def format_quiz_score(correct: int, total: int, lang: str = "en") -> str:
    """Format final quiz score."""
    pct = round(correct / total * 100) if total else 0
    if pct >= 80:
        icon = "🏆"
    elif pct >= 50:
        icon = "💪"
    else:
        icon = "📚"
    score_text = get_text("quiz.score", lang, correct=str(correct), total=str(total), percent=str(pct))
    return f"{icon} *{escape(score_text)}*"


def format_stats(user_data: dict[str, Any], bookmarks_count: int, lang: str = "en") -> str:
    """Format user statistics."""
    lines = [
        f"📊 *{escape(get_text('stats.title', lang))}*",
        "",
        f"  🔢 {get_text('stats.total_queries', lang, count=str(user_data.get('total_queries', 0)))}",
        f"  🔥 {get_text('stats.streak', lang, days=str(user_data.get('streak', 0)))}",
        f"  💾 {get_text('stats.bookmarks', lang, count=str(bookmarks_count))}",
    ]
    return "\n".join(lines)


def format_compare_result(topics: list[str], result: dict[str, Any], level: str, lang: str = "en") -> str:
    """Format a comparison result."""
    lines = [
        "━" * 32,
        f"🔍 *{escape(get_text('compare.title', lang, a=escape(topics[0]), b=escape(topics[1]) if len(topics) > 1 else ''))}*",
        f"   ({escape(level_label(level))})",
        "━" * 32,
        "",
    ]

    sims = result.get("similarities", [])
    if sims:
        lines.append(f"*{escape(get_text('compare.similarities', lang))}*")
        for s in sims:
            lines.append(f"  • {escape(s)}")
        lines.append("")

    diffs = result.get("differences", [])
    if diffs:
        lines.append(f"*{escape(get_text('compare.differences', lang))}*")
        for d in diffs:
            if isinstance(d, dict):
                aspect = d.get("aspect", "")
                a = d.get("a", "")
                b = d.get("b", "")
                if aspect:
                    lines.append(f"  *{escape(aspect)}*")
                if a and b:
                    lines.append(f"    {escape(topics[0] if len(topics) > 0 else 'A')}: {escape(a)}")
                    lines.append(f"    {escape(topics[1] if len(topics) > 1 else 'B')}: {escape(b)}")
            else:
                lines.append(f"  • {escape(str(d))}")
        lines.append("")

    conns = result.get("connections", [])
    if conns:
        lines.append(f"*{escape(get_text('compare.connection', lang))}*")
        for c in conns:
            lines.append(f"  • {escape(c)}")

    return "\n".join(lines)
