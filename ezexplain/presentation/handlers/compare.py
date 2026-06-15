"""
Compare-mode command handler.

Allows users to compare two topics side-by-side at their chosen difficulty
level.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.domain.value_objects import DifficultyLevel
from ezexplain.presentation.formatters import (
    escape_markdown,
    format_compare_result,
    get_text,
    split_message,
)

logger: Any = structlog.get_logger(__name__)


async def compare_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the ``/compare <topic_a> <topic_b>`` command.

    Parses exactly two topics from the command arguments, asks the user to
    pick a difficulty level via an inline keyboard, then calls the compare
    orchestrator and shows similarities, differences, and connections.
    """
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]
    args: str = message.text or ""

    # Parse topics from command args: remove "/compare " prefix
    text_after_command: str = args[len("/compare"):].strip()
    if not text_after_command:
        error_text: str = get_text("compare.input_error", lang)
        await message.reply_text(
            text=escape_markdown(error_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    # Try to split on common delimiters: " vs ", " and ", ", ", " | ", spaces
    topic_list: list[str] = _split_topics(text_after_command)

    if len(topic_list) < 2:
        error_text = get_text("compare.input_error", lang)
        await message.reply_text(
            text=escape_markdown(error_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    topic_a: str = topic_list[0].strip()
    topic_b: str = topic_list[1].strip()

    if not topic_a or not topic_b:
        error_text = get_text("compare.input_error", lang)
        await message.reply_text(
            text=escape_markdown(error_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    if len(topic_a) > 100 or len(topic_b) > 100:
        await message.reply_text(
            text="Each topic must be under 100 characters.",
        )
        return

    # Store topics for the level-choice callback
    context.user_data["compare_topics"] = [topic_a, topic_b]

    logger.info(
        "compare_command",
        user_id=telegram_id,
        topic_a=topic_a,
        topic_b=topic_b,
    )

    # Show level picker
    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for level in DifficultyLevel:
        callback: str = f"compare_level_{level.value}_{topic_a}_{topic_b}"
        # Keep callback data manageable — truncate topics
        if len(callback) > 64:
            callback = f"compare_level_{level.value}"
        row.append(
            InlineKeyboardButton(
                text=f"{level.icon()} {level.label()}",
                callback_data=callback,
            )
        )
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    keyboard: InlineKeyboardMarkup = InlineKeyboardMarkup(buttons)

    await message.reply_text(
        text=(
            f"🔄 *Comparing:* {escape_markdown(topic_a)} vs {escape_markdown(topic_b)}\n\n"
            f"Pick a difficulty level for the comparison:"
        ),
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=keyboard,
    )


async def compare_level_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the level choice callback from the compare flow.

    Expects callback data ``compare_level_{level}`` or
    ``compare_level_{level}_{topic_a}_{topic_b}``.
    """
    query = update.callback_query
    if not query or not query.data:
        return

    user = update.effective_user
    await query.answer()

    if not user:
        return

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]

    # Parse callback data: "compare_level_eli5" or "compare_level_eli5_topic_a_topic_b"
    parts: list[str] = query.data.split("_", 2)
    level_str: str = parts[2] if len(parts) > 2 else ""

    try:
        level: DifficultyLevel = DifficultyLevel.from_str(level_str)
    except ValueError:
        logger.warning("invalid_compare_level", data=query.data)
        await query.edit_message_text(
            text="Invalid level selected. Please try /compare again.",
        )
        return

    # Retrieve topics from user_data or try to parse from callback
    topics: list[str] | None = context.user_data.get("compare_topics")
    if not topics or len(topics) < 2:
        # Fallback: try to extract from callback data
        remaining: str = query.data[len(f"compare_level_{level_str}_"):]
        parts = remaining.rsplit("_", 1)
        topics = [parts[0], parts[1]] if len(parts) >= 2 else ["Topic A", "Topic B"]

    topic_a: str = topics[0]
    topic_b: str = topics[1]

    # Show thinking state
    await query.edit_message_text(
        text=f"🔄 Comparing *{escape_markdown(topic_a)}* and *{escape_markdown(topic_b)}* at {level.icon()} {escape_markdown(level.label())} level...\n\n⏳ Please wait.",
        parse_mode=ParseMode.MARKDOWN_V2,
    )

    # Get the compare orchestrator
    compare_orchestrator: Any | None = context.bot_data.get("compare_orchestrator")
    if not compare_orchestrator:
        logger.error("compare_orchestrator_not_found", user_id=telegram_id)
        await query.edit_message_text(
            text="Compare service is unavailable. Please try again later.",
        )
        return

    try:
        result: Any = await compare_orchestrator.compare(
            telegram_id=telegram_id,
            topics=[topic_a, topic_b],
            level=level,
        )

        # Format the comparison result
        formatted_result: str = format_compare_result(
            topic_a=topic_a,
            topic_b=topic_b,
            result=result,
            level=level,
            lang=lang,
        )

        # Clean up stored data
        context.user_data.pop("compare_topics", None)

        # Split and send
        chunks: list[str] = split_message(formatted_result, max_len=4000)
        for i, chunk in enumerate(chunks):
            if i == 0:
                await query.edit_message_text(
                    text=chunk,
                    parse_mode=ParseMode.MARKDOWN_V2,
                )
            else:
                await context.bot.send_message(
                    chat_id=query.message.chat_id if query.message else telegram_id,
                    text=chunk,
                    parse_mode=ParseMode.MARKDOWN_V2,
                )

        logger.info(
            "compare_completed",
            user_id=telegram_id,
            topic_a=topic_a,
            topic_b=topic_b,
            level=level.value,
        )

    except Exception:
        logger.exception("compare_failed", user_id=telegram_id)
        error_text: str = get_text("explanation.error", lang)
        await query.edit_message_text(
            text=escape_markdown(error_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )


def _split_topics(text: str) -> list[str]:
    """Split a compare command argument into two topic strings.

    Handles separators: `` vs ``, `` and ``, ``, ``, `` | ``.

    Args:
        text: The raw text after ``/compare``.

    Returns:
        A list of up to 2 topic strings.
    """
    for sep in (" vs ", " and ", ", ", " | ", " / ", " versus "):
        if sep in text:
            parts: list[str] = text.split(sep, 1)
            return [p.strip() for p in parts[:2]]
    # Fallback: split on last space
    parts = text.rsplit(" ", 1)
    if len(parts) == 2:
        return [p.strip() for p in parts]
    return [text]
