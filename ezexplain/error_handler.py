"""
Global error handler for the Telegram bot.
"""

from __future__ import annotations

import structlog
from telegram import Update
from telegram.ext import ContextTypes

logger = structlog.get_logger(__name__)


async def global_error_handler(update: Update | None, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log all unhandled exceptions and notify the user."""
    logger.error(
        "unhandled_error",
        exc_info=context.error,
        user_id=update.effective_user.id if update and update.effective_user else None,
        chat_id=update.effective_chat.id if update and update.effective_chat else None,
    )

    if update and update.effective_message:
        try:
            from ezexplain.render import escape, get_text
            user = update.effective_user
            lang = (user.language_code or "en")[:2] if user else "en"
            await update.effective_message.reply_text(
                escape(get_text("errors.generic", lang)),
                parse_mode="MarkdownV2",
            )
        except Exception:
            pass
