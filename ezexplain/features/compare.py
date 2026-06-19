"""
Compare feature — compare two or more topics side by side.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.keyboards import level_picker_keyboard, level_icon, level_label
from ezexplain.llm import FallbackChain, compare_prompt, parse_comparison
from ezexplain.render import (
    escape,
    format_compare_result,
    get_text,
    split_message,
)

logger = structlog.get_logger(__name__)

_COMPARE_SEPARATORS = [" vs ", " and ", " , ", " | ", " / ", " versus "]


def _split_topics(text: str) -> list[str]:
    """Split a compare command argument into topic names."""
    text = text.strip()
    for sep in _COMPARE_SEPARATORS:
        if sep in text:
            parts = [t.strip() for t in text.split(sep) if t.strip()]
            if len(parts) >= 2:
                return parts
    return []


async def handle_compare_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /compare <topic A> vs <topic B>."""
    user = update.effective_user
    message = update.message
    if not user or not message or not message.text:
        return

    lang = (user.language_code or "en")[:2]

    # Extract topics from command
    text = message.text.strip()
    if text.startswith("/compare"):
        text = text[len("/compare"):].strip()

    topics = _split_topics(text)
    if len(topics) < 2:
        await message.reply_text(
            escape(get_text("compare.input_error", lang)),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    # Store topics and show level picker
    context.user_data["compare_topics"] = topics
    context.user_data["state"] = 4  # awaiting compare level

    await message.reply_text(
        f"🔍 *{escape(get_text('compare.title', lang))}:* {escape(', '.join(topics))}\n\n"
        f"{escape(get_text('topic.choose_level', lang))}",
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=level_picker_keyboard(),
    )


async def handle_compare_level(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """User picked a level for comparison — generate the result."""
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    user = update.effective_user
    if not user:
        return

    level = query.data.replace("level_", "")
    topics: list[str] = context.user_data.get("compare_topics", [])
    lang = (user.language_code or "en")[:2]

    if len(topics) < 2:
        await _safe_edit(query, text=escape(get_text("compare.input_error", lang)), parse_mode=ParseMode.MARKDOWN_V2)
        return

    try:
        await _safe_edit(query, text=f"🔄 {escape(get_text('explanation.thinking', lang, topic=topics[0]))}", parse_mode=ParseMode.MARKDOWN_V2)

        llm: FallbackChain = context.bot_data["llm"]
        prompt = compare_prompt(topics, level)
        raw = await llm.chat(prompt)
        result = parse_comparison(raw)

        formatted = format_compare_result(topics, result, level, lang)
        parts = split_message(formatted)

        # Delete thinking message, send fresh
        chat_id = update.effective_chat.id
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=query.message.message_id)
        except Exception:
            pass

        for i, part in enumerate(parts):
            await context.bot.send_message(
                chat_id=chat_id,
                text=part,
                parse_mode=ParseMode.MARKDOWN_V2,
            )

        # Clear compare state
        context.user_data.pop("compare_topics", None)
        context.user_data["state"] = 2

    except Exception:
        logger.exception("compare_failed")
        await _safe_edit(query, text=escape(get_text("errors.generic", lang)), parse_mode=ParseMode.MARKDOWN_V2)


async def _safe_edit(query: Any, **kwargs: Any) -> None:
    try:
        await query.edit_message_text(**kwargs)
    except Exception:
        logger.debug("safe_edit_swallowed", exc_info=True)
