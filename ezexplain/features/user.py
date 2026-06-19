"""
User feature — /start, /help, /stats, /language, /mode commands.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.cache import Cache
from ezexplain.db import get_or_create_user, update_user, count_bookmarks
from ezexplain.keyboards import (
    demo_topic_keyboard,
    language_keyboard,
    start_keyboard,
)
from ezexplain.render import escape, format_stats, get_text

logger = structlog.get_logger(__name__)


async def handle_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start — welcome message."""
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    lang = (user.language_code or "en")[:2]

    # Track user
    await get_or_create_user(user.id, user.username, user.first_name, lang)

    if context.user_data.get("seen_before"):
        text_key = "start.welcome"
    else:
        text_key = "start.first_time"
        context.user_data["seen_before"] = True

    lines = [
        f"👋 *{escape(get_text(text_key, lang))}*",
        "",
        f"_{escape(get_text('help.tips', lang))}_",
    ]

    await message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=start_keyboard(),
    )


async def handle_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help — show command list."""
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    lang = (user.language_code or "en")[:2]

    lines = [
        f"❓ *{escape(get_text('help.title', lang))}*",
        "",
        "  /explain \\<topic\\> — Explain any topic",
        "  /quiz — Take a quiz on the last topic",
        "  /compare \\<a\\> vs \\<b\\> — Compare two topics",
        "  /library — Browse your saved explanations",
        "  /history — See recent topics",
        "  /stats — Your learning stats",
        "  /feedback — Rate the last explanation",
        "  /language — Change language",
        "  /mode — Toggle quiet mode (groups)",
        "",
        f"💡 {escape(get_text('help.tips', lang))}",
    ]

    # Only send demo topic keyboard with the help message
    await message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=demo_topic_keyboard(),
    )


async def handle_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /stats — show user statistics."""
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    lang = (user.language_code or "en")[:2]

    try:
        user_data = await get_or_create_user(user.id, user.username, user.first_name, lang)
        bm_count = await count_bookmarks(user.id)
        text = format_stats(user_data, bm_count, lang)
        await message.reply_text(text, parse_mode=ParseMode.MARKDOWN_V2)
    except Exception:
        logger.exception("stats_failed")
        await message.reply_text(
            escape(get_text("errors.generic", lang)),
            parse_mode=ParseMode.MARKDOWN_V2,
        )


async def handle_language_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /language — show language picker."""
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    await message.reply_text(
        "🌍 Select your language:",
        reply_markup=language_keyboard(),
    )


async def handle_language_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle language selection callback (lang_{code})."""
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    user = update.effective_user
    if not user:
        return

    code = query.data.replace("lang_", "")
    lang_names = {"en": "English", "ru": "Русский", "uz": "Oʻzbekcha", "es": "Español"}
    name = lang_names.get(code, code)

    # Persist language preference
    try:
        await update_user(user.id, language=code)
    except Exception:
        pass

    context.user_data["language"] = code

    confirm = get_text("language.changed", code, language=name)
    await _safe_edit(query, text=f"✅ {escape(confirm)}", parse_mode=ParseMode.MARKDOWN_V2)


async def handle_mode_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /mode — toggle quiet/normal mode for groups."""
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    chat = update.effective_chat
    if not chat:
        return

    lang = (user.language_code or "en")[:2]

    key = f"group_mode_{chat.id}"
    current = context.user_data.get(key, "normal")
    new_mode = "quiet" if current == "normal" else "normal"
    context.user_data[key] = new_mode

    await message.reply_text(
        f"🔇 Mode set to: *{escape(new_mode)}*",
        parse_mode=ParseMode.MARKDOWN_V2,
    )


async def _safe_edit(query: Any, **kwargs: Any) -> None:
    try:
        await query.edit_message_text(**kwargs)
    except Exception:
        logger.debug("safe_edit_swallowed", exc_info=True)
