"""
Topic input and demo-topic handlers.

``handle_topic`` is the primary entry point for the explain conversation.
``handle_demo_callback`` and ``handle_demo_topic`` handle the "Try it" demo
flow for first-time users.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.domain.errors import TopicTooLongError
from ezexplain.common.constants import TOPIC_RECEIVED
from ezexplain.presentation.formatters import escape_markdown, get_text
from ezexplain.presentation.keyboards import (
    demo_topic_keyboard,
    level_picker_keyboard,
)

logger: Any = structlog.get_logger(__name__)

# Maximum allowed length for a topic string
_MAX_TOPIC_LENGTH: int = 200

# Demo topics shown to first-time / curious users
_DEMO_TOPICS: list[str] = [
    "Quantum Computing",
    "Black Holes",
    "Photosynthesis",
    "Blockchain",
    "Evolution",
    "Relativity",
]


async def handle_topic(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Process a user-supplied topic.

    Handles both plain text messages and the ``/explain <topic>`` command.

    Validates the topic (non-empty, under 200 chars), stores it in
    ``context.user_data["topic"]``, and replies with a difficulty-level
    picker.

    Returns:
        ``TOPIC_RECEIVED`` on success.
        ``TOPIC_RECEIVED`` on error (never re-raises).
    """
    user = update.effective_user
    if not user:
        return TOPIC_RECEIVED

    try:
        lang: str = (user.language_code or "en")[:2]

        # Extract topic text
        topic: str = ""
        if update.message and update.message.text:
            text: str = update.message.text.strip()
            # Handle /explain <topic>
            if text.startswith("/explain"):
                topic = text[len("/explain"):].strip()
            else:
                topic = text
        elif update.message and update.message.caption:
            topic = update.message.caption.strip()

        # Validate: empty
        if not topic:
            logger.info("topic_empty", user_id=user.id)
            empty_msg: str = get_text("topic.empty", lang)
            if update.message:
                await update.message.reply_text(
                    text=escape_markdown(empty_msg),
                    parse_mode=ParseMode.MARKDOWN_V2,
                )
            return TOPIC_RECEIVED

        # Validate: too long
        if len(topic) > _MAX_TOPIC_LENGTH:
            logger.info("topic_too_long", user_id=user.id, length=len(topic))
            try:
                raise TopicTooLongError(
                    f"Topic exceeds {_MAX_TOPIC_LENGTH} characters"
                )
            except TopicTooLongError:
                too_long_msg: str = get_text("topic.too_long", lang)
                if update.message:
                    await update.message.reply_text(
                        text=escape_markdown(too_long_msg),
                        parse_mode=ParseMode.MARKDOWN_V2,
                    )
                return TOPIC_RECEIVED

        # Store topic
        context.user_data["topic"] = topic

        logger.info(
            "topic_received",
            user_id=user.id,
            topic=topic,
            topic_length=len(topic),
        )

        choose_text: str = get_text(
            "topic.choose_level", lang, topic=escape_markdown(topic)
        )

        acknowledge: str = f"📝 *{escape_markdown(topic)}* — {escape_markdown(choose_text)}"

        if update.message:
            await update.message.reply_text(
                text=acknowledge,
                parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=level_picker_keyboard(),
            )

        return TOPIC_RECEIVED

    except Exception:
        logger.exception("handle_topic_failed", user_id=user.id if user else None)
        return TOPIC_RECEIVED


async def handle_demo_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the ``demo`` callback — show suggested topics to the user.

    Triggered by the "Try it" button on the welcome screen.
    """
    query = update.callback_query
    if not query:
        return

    user = update.effective_user
    await query.answer()

    lang: str = (user.language_code or "en")[:2] if user else "en"

    logger.info(
        "demo_callback",
        user_id=user.id if user else None,
    )

    await query.edit_message_text(
        text="Pick a topic to get started:",
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=demo_topic_keyboard(),
    )


async def handle_demo_topic(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Handle a specific demo-topic button press.

    Sets ``context.user_data["topic"]`` and shows the difficulty-level
    picker, then transitions to the ``TOPIC_RECEIVED`` conversation state.

    Returns:
        ``TOPIC_RECEIVED``.
    """
    query = update.callback_query
    if not query or not query.data:
        return TOPIC_RECEIVED

    user = update.effective_user
    await query.answer()

    # Extract topic from callback data: "demo_topic_quantum_computing"
    raw: str = query.data
    topic_name: str = raw.replace("demo_topic_", "").replace("_", " ").strip().title()

    if not topic_name:
        await query.edit_message_text(
            text="Pick a topic from the list below:",
            reply_markup=demo_topic_keyboard(),
        )
        return TOPIC_RECEIVED

    context.user_data["topic"] = topic_name

    lang: str = (user.language_code or "en")[:2] if user else "en"
    choose_text: str = get_text(
        "topic.choose_level", lang, topic=escape_markdown(topic_name)
    )

    logger.info(
        "demo_topic_chosen",
        user_id=user.id if user else None,
        topic=topic_name,
    )

    await query.edit_message_text(
        text=f"📝 *{escape_markdown(topic_name)}* — {escape_markdown(choose_text)}",
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=level_picker_keyboard(),
    )

    return TOPIC_RECEIVED
