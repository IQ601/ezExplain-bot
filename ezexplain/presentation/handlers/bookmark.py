"""
Bookmark (save) callback handler.

Triggered by the "Save to Library" action button to persist an explanation
to the user's personal library.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.presentation.formatters import escape_markdown, get_text

logger: Any = structlog.get_logger(__name__)


async def bookmark_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Save the last explanation to the user's library.

    Expects the explanation ID from ``context.user_data["last_explanation_id"]``.
    Uses the library orchestrator from ``context.bot_data`` to persist the
    bookmark.
    """
    query = update.callback_query
    if not query:
        return

    user = update.effective_user
    await query.answer()

    if not user:
        return

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]

    explanation_id: str | None = context.user_data.get("last_explanation_id")
    if not explanation_id:
        logger.warning("bookmark_no_explanation", user_id=telegram_id)
        await query.edit_message_text(
            text="Nothing to save. Ask me to explain something first!",
        )
        return

    library_orchestrator: Any | None = context.bot_data.get("library_orchestrator")
    if not library_orchestrator:
        logger.error("library_orchestrator_not_found", user_id=telegram_id)
        await query.edit_message_text(
            text="Library service is unavailable. Please try again later.",
        )
        return

    try:
        await library_orchestrator.add_bookmark(telegram_id, explanation_id)

        saved_text: str = get_text("bookmark.done", lang)
        await query.edit_message_text(
            text=f"⭐ {escape_markdown(saved_text)}",
            parse_mode=ParseMode.MARKDOWN_V2,
        )

        logger.info(
            "explanation_bookmarked",
            user_id=telegram_id,
            explanation_id=explanation_id,
        )

    except Exception:
        logger.exception("bookmark_failed", user_id=telegram_id)
        error_text: str = get_text("errors.generic", lang)
        await query.edit_message_text(
            text=escape_markdown(error_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
