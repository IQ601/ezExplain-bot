"""
Feedback feature — rate explanations 1–5 stars.
"""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.db import save_feedback
from ezexplain.keyboards import feedback_keyboard
from ezexplain.render import escape, get_text

logger = structlog.get_logger(__name__)


async def handle_feedback_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /feedback — show rating buttons."""
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    lang = (user.language_code or "en")[:2]
    explanation_id = context.user_data.get("last_explanation_id")

    if not explanation_id:
        await message.reply_text(
            escape("No explanation to rate yet. Ask me to explain something first!"),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    context.user_data["feedback_explanation_id"] = explanation_id
    await message.reply_text(
        escape(get_text("feedback.prompt", lang)),
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=feedback_keyboard(),
    )


async def handle_feedback_rate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """User selected a star rating (feedback_rate_{score})."""
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    user = update.effective_user
    if not user:
        return

    lang = (user.language_code or "en")[:2]

    try:
        score = int(query.data.replace("feedback_rate_", ""))
    except (ValueError, IndexError):
        return

    if score < 1 or score > 5:
        return

    explanation_id = context.user_data.get("feedback_explanation_id")
    if not explanation_id:
        explanation_id = context.user_data.get("last_explanation_id")
    if not explanation_id:
        return

    try:
        fb_id = str(uuid.uuid4())
        await save_feedback({
            "id": fb_id,
            "explanation_id": explanation_id,
            "user_id": user.id,
            "score": score,
            "comment": None,
        })

        stars = "⭐" * score
        thanks = get_text("feedback.thanks", lang, stars=stars)
        msg = f"{stars}\n\n{escape(thanks)}"

        await _safe_edit(query, text=msg, parse_mode=ParseMode.MARKDOWN_V2)
        context.user_data.pop("feedback_explanation_id", None)

        logger.info("feedback_submitted", user_id=user.id, score=score)

    except Exception:
        logger.exception("feedback_failed")
        await _safe_edit(query, text=escape(get_text("errors.generic", lang)), parse_mode=ParseMode.MARKDOWN_V2)


async def _safe_edit(query: Any, **kwargs: Any) -> None:
    try:
        await query.edit_message_text(**kwargs)
    except Exception:
        logger.debug("safe_edit_swallowed", exc_info=True)
