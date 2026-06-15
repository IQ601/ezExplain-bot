"""
Inline query and chosen-result handlers.

Allows users to type ``@<bot_username> <topic>`` in any chat to quickly
get an explanation at their chosen difficulty level.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import structlog
from telegram import InlineQueryResultArticle, InputTextMessageContent, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.domain.value_objects import DifficultyLevel
from ezexplain.presentation.formatters import (
    escape_markdown,
    format_topic_header,
    get_text,
)

logger: Any = structlog.get_logger(__name__)


async def inline_query(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle inline queries — show 4 difficulty-level options.

    A user types ``@bot_name <topic>`` in any chat, and the bot responds
    with 4 inline results (one per difficulty level).  Tapping a result
    triggers ``inline_chosen`` which sends the explanation request.
    """
    inline = update.inline_query
    if not inline or not inline.query:
        return

    query_text: str = inline.query.strip()
    user = update.effective_user

    if not query_text:
        await inline.answer(
            results=[],
            cache_time=5,
            is_personal=True,
            button=None,
        )
        return

    lang: str = (user.language_code or "en")[:2] if user else "en"

    logger.info(
        "inline_query",
        user_id=user.id if user else None,
        query=query_text,
    )

    results: list[InlineQueryResultArticle] = []
    for idx, level in enumerate(DifficultyLevel):
        header: str = format_topic_header(query_text, level)
        description: str = f"{level.icon()} {level.label()}"

        # Build the content that will be sent when the user taps this result
        content_text: str = (
            f"{header}\n\n"
            f"{get_text('inline.description', lang)}\n\n"
            f"_Tap to request an explanation at the {escape_markdown(level.label())} level._"
        )

        results.append(
            InlineQueryResultArticle(
                id=f"explain_{level.value}_{uuid4().hex[:8]}",
                title=f"{level.icon()} {level.label()}",
                description=description,
                input_message_content=InputTextMessageContent(
                    message_text=content_text,
                    parse_mode=ParseMode.MARKDOWN_V2,
                ),
                # The callback data is embedded in the result ID for the
                # chosen inline result handler to parse
            )
        )

    await inline.answer(
        results=results,
        cache_time=30,
        is_personal=True,
    )


async def inline_chosen(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle when a user selects an inline query result.

    Parses the result ID to extract the topic and level, stores them in
    ``user_data``, and sends the explanation via the orchestrator.
    """
    chosen = update.chosen_inline_result
    if not chosen or not chosen.result_id:
        return

    user = update.effective_user
    if not user:
        return

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]

    result_id: str = chosen.result_id
    query_text: str = chosen.query.strip()

    # Parse result ID: "explain_{level}_{random}"
    if not result_id.startswith("explain_"):
        logger.warning("unknown_inline_result", result_id=result_id)
        return

    parts: list[str] = result_id.split("_")
    if len(parts) < 2:
        return

    level_str: str = parts[1]

    try:
        level: DifficultyLevel = DifficultyLevel.from_str(level_str)
    except ValueError:
        logger.warning("invalid_inline_level", level=level_str)
        return

    if not query_text:
        return

    # Store topic and level
    context.user_data["topic"] = query_text
    context.user_data["last_level"] = level.value

    logger.info(
        "inline_result_chosen",
        user_id=telegram_id,
        topic=query_text,
        level=level.value,
    )

    # Notify the user via a private message
    try:
        orchestrator: Any | None = context.bot_data.get("explain_orchestrator")
        if not orchestrator:
            logger.error("explain_orchestrator_not_found")
            return

        # Send a thinking indicator to the chat where the result was used
        chat_id: int = chosen.inline_message_id or telegram_id
        if isinstance(chat_id, int):
            await context.bot.send_chat_action(
                chat_id=chat_id,
                action="typing",
            )

        # Generate explanation
        explanation: Any = await orchestrator.explain(
            telegram_id=telegram_id,
            topic=query_text,
            level=level,
        )

        # Store for later actions
        explanation_id: str = str(
            getattr(explanation, "id", getattr(explanation, "explanation_id", ""))
        )
        context.user_data["last_explanation_id"] = explanation_id
        context.user_data["last_topic"] = query_text

        # Format and send
        from ezexplain.presentation.formatters import format_explanation, split_message
        from ezexplain.presentation.keyboards import action_keyboard, related_topics_keyboard

        formatted: str = format_explanation(explanation, level, lang)
        chunks: list[str] = split_message(formatted, max_len=3500)

        # Send via inline message or direct message
        if isinstance(chat_id, int):
            await context.bot.send_message(
                chat_id=chat_id,
                text=chunks[0],
                parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=action_keyboard(),
            )
            for chunk in chunks[1:]:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=chunk,
                    parse_mode=ParseMode.MARKDOWN_V2,
                )

        logger.info(
            "inline_explanation_sent",
            user_id=telegram_id,
            topic=query_text,
            level=level.value,
        )

    except Exception:
        logger.exception("inline_explanation_failed", user_id=telegram_id)
