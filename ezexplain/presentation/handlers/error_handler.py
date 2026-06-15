"""
Global error handler for the Telegram bot.

Catches all unhandled exceptions, logs them via structlog, and replies to
the user with a generic error message without crashing the bot.
"""

from __future__ import annotations

import traceback
from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.presentation.formatters import escape_markdown, get_text

logger: Any = structlog.get_logger(__name__)


async def global_error_handler(
    update: Update | None,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Catch-all error handler for the bot application.

    Logs the full traceback with structlog, attempts to reply to the user
    with a friendly error message, and silently swallows the exception
    so the bot continues running.

    This handler is designed to be registered via
    ``ApplicationBuilder.error_handler()``.
    """
    # Extract the exception
    exc: Exception = context.error
    if not exc:
        return

    # Capture the full traceback
    tb_lines: list[str] = traceback.format_exception(
        type(exc), exc, exc.__traceback__
    )
    tb_text: str = "".join(tb_lines)

    # Determine user info for logging
    user_id: int | None = None
    chat_id: int | None = None
    update_str: str = ""

    if update:
        update_str = str(update.to_dict() if hasattr(update, "to_dict") else update)
        if update.effective_user:
            user_id = update.effective_user.id
        if update.effective_chat:
            chat_id = update.effective_chat.id

    # Log the full error with structlog
    logger.error(
        "global_error_handler",
        user_id=user_id,
        chat_id=chat_id,
        error_type=type(exc).__name__,
        error_message=str(exc),
        traceback=tb_text,
        update=update_str[:500] if update_str else None,
    )

    # Try to notify the user
    if update and update.effective_chat:
        try:
            lang: str = "en"
            if update.effective_user and update.effective_user.language_code:
                lang = update.effective_user.language_code[:2]

            error_text: str = get_text("errors.generic", lang)

            if update.effective_message:
                await update.effective_message.reply_text(
                    text=escape_markdown(error_text),
                    parse_mode=ParseMode.MARKDOWN_V2,
                )
            else:
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=escape_markdown(error_text),
                    parse_mode=ParseMode.MARKDOWN_V2,
                )
        except Exception:
            # Silently ignore secondary errors — we already logged the
            # original exception
            logger.exception("error_handler_failed_to_notify_user")
