"""
Start and help command handlers.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.presentation.formatters import escape_markdown, get_text
from ezexplain.presentation.keyboards import demo_topic_keyboard, start_keyboard

logger: Any = structlog.get_logger(__name__)


async def start_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the ``/start`` command — show welcome message.

    Detects first-time users via ``context.user_data`` and customises the
    welcome text accordingly.
    """
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return

    user_id: int = user.id
    first_name: str = user.first_name or "there"
    lang: str = (user.language_code or "en")[:2]

    is_first_time: bool = not context.user_data.get("seen_before", False)
    context.user_data["seen_before"] = True

    logger.info(
        "start_command",
        user_id=user_id,
        first_time=is_first_time,
        language=lang,
    )

    if is_first_time:
        welcome_text: str = get_text("start.first_time", lang)
    else:
        welcome_text = get_text("start.welcome", lang)

    message: str = (
        f"👋 *{escape_markdown(first_name)}!*\n\n"
        f"{escape_markdown(welcome_text)}\n\n"
        "Just send me any topic — I'll explain it at the level you choose."
    )

    await context.bot.send_message(
        chat_id=chat.id,
        text=message,
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=start_keyboard(),
        disable_notification=False,
    )


async def help_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the ``/help`` command — show available commands and tips."""
    user = update.effective_user
    if not user:
        return

    lang: str = (user.language_code or "en")[:2]

    logger.info(
        "help_command",
        user_id=user.id,
    )

    commands_text: str = get_text("help.commands", lang)
    tips_text: str = get_text("help.tips", lang)

    message: str = (
        f"ℹ️ *{get_text('help.title', lang)}*\n\n"
        f"{escape_markdown(commands_text)}\n\n"
        f"💡 {escape_markdown(tips_text)}\n\n"
        "Available commands:\n"
        "• /start — Welcome screen\n"
        "• /help — This message\n"
        "• /explain <topic> — Explain something\n"
        "• /quiz — Quiz on the last explanation\n"
        "• /compare <a> <b> — Compare two topics\n"
        "• /library — Your saved explanations\n"
        "• /history — Recent topics\n"
        "• /stats — Your learning stats\n"
        "• /feedback — Rate the last explanation\n"
        "• /language — Change language\n"
        "• /cancel — Cancel current action"
    )

    if update.message:
        await update.message.reply_text(
            text=message,
            parse_mode=ParseMode.MARKDOWN_V2,
            reply_markup=demo_topic_keyboard(),
        )
    elif update.callback_query:
        query = update.callback_query
        await query.answer()
        await query.edit_message_text(
            text=message,
            parse_mode=ParseMode.MARKDOWN_V2,
            reply_markup=demo_topic_keyboard(),
        )
