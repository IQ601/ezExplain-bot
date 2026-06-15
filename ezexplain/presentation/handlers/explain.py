"""
Level-choice handler, action-buttons handler, and related-topic handler.

``handle_level_choice`` is the core handler — it calls the explain
orchestrator and formats the result.  ``handle_action_callback`` processes
the Quiz Me / Save / New Topic buttons.  ``handle_related_topic`` lets users
dive deeper into a related subject.
"""

from __future__ import annotations

import traceback
from typing import Any
from uuid import UUID

import structlog
from telegram import InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.domain.errors import TopicUnclearError
from ezexplain.domain.value_objects import DifficultyLevel
from ezexplain.common.constants import (
    LEVEL_CHOSEN,
    QUIZ_ACTIVE,
    TOPIC_RECEIVED,
)
from ezexplain.presentation.formatters import (
    escape_markdown,
    format_explanation,
    get_text,
    split_message,
)
from ezexplain.presentation.keyboards import (
    action_keyboard,
    level_picker_keyboard,
    related_topics_keyboard,
)

logger: Any = structlog.get_logger(__name__)


async def handle_level_choice(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Process the user's difficulty-level selection.

    Expects ``callback_data`` in the form ``level_{value}``
    (e.g. ``level_eli5``).

    Calls ``context.bot_data["explain_orchestrator"].explain()`` to generate
    the explanation, formats it, and shows it with action + related-topic
    buttons.

    Returns:
        ``LEVEL_CHOSEN`` on success.
        ``LEVEL_CHOSEN`` on error (never re-raises, never crashes).
    """
    query = update.callback_query
    if not query or not query.data:
        return LEVEL_CHOSEN

    try:
        await query.answer()
    except Exception:
        logger.warning("level_choice_answer_failed", exc_info=True)
        return LEVEL_CHOSEN

    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return LEVEL_CHOSEN

    try:
        lang: str = (user.language_code or "en")[:2]
        telegram_id: int = user.id

        # Parse the chosen level
        level_str: str = query.data.replace("level_", "")
        try:
            level: DifficultyLevel = DifficultyLevel.from_str(level_str)
        except ValueError:
            logger.warning("invalid_level_callback", data=query.data)
            await _safe_edit(query, text="Invalid level selected. Please try again.")
            return LEVEL_CHOSEN

        topic: str | None = context.user_data.get("topic")
        if not topic:
            logger.warning("no_topic_in_user_data", user_id=telegram_id)
            await _safe_edit(
                query,
                text="I don't remember your topic. Please send it again!",
            )
            return LEVEL_CHOSEN

        logger.info(
            "level_chosen",
            user_id=telegram_id,
            topic=topic,
            level=level.value,
        )

        # Show "thinking" indicator
        thinking_text: str = get_text("explanation.thinking", lang)
        await _safe_edit(
            query,
            text=f"⏳ {escape_markdown(thinking_text)}",
            parse_mode=ParseMode.MARKDOWN_V2,
        )

        # Get the explain orchestrator from shared bot_data
        orchestrator: Any | None = context.bot_data.get("explain_orchestrator")
        if not orchestrator:
            logger.error("explain_orchestrator_not_found", user_id=telegram_id)
            error_text: str = get_text("explanation.all_models_down", lang)
            await _safe_edit(
                query,
                text=escape_markdown(error_text),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            return LEVEL_CHOSEN

        # Generate the explanation
        explanation: Any = await orchestrator.explain(
            telegram_id=telegram_id,
            topic=topic,
            level=level,
        )

        # Store explanation ID for later actions (quiz, save, feedback)
        explanation_id: str = str(
            getattr(explanation, "id", getattr(explanation, "explanation_id", ""))
        )
        context.user_data["last_explanation_id"] = explanation_id
        context.user_data["last_level"] = level.value
        context.user_data["last_topic"] = topic

        # Format the full explanation
        formatted: str = format_explanation(explanation, level, lang)

        # Build action buttons
        action_markup = action_keyboard(show_quiz=True, show_save=True, show_new=True)

        # Build related-topic buttons
        related: list[str] = getattr(explanation, "related_topics", []) or []
        related_markup = related_topics_keyboard(related)

        # Combine keyboards
        combined_rows = (action_markup.inline_keyboard + related_markup.inline_keyboard)
        reply_markup = InlineKeyboardMarkup(combined_rows)

        # Split long messages
        chunks: list[str] = split_message(formatted, max_len=3500)

        # Send the explanation -- edit the thinking message for the first chunk
        await _safe_edit(
            query,
            text=chunks[0],
            parse_mode=ParseMode.MARKDOWN_V2,
            reply_markup=reply_markup if len(chunks) == 1 else None,
        )

        # Send remaining chunks as follow-up messages
        for chunk in chunks[1:]:
            await context.bot.send_message(
                chat_id=chat.id,
                text=chunk,
                parse_mode=ParseMode.MARKDOWN_V2,
            )

        # If there were multiple chunks, attach action buttons to the last one
        if len(chunks) > 1:
            await context.bot.send_message(
                chat_id=chat.id,
                text="What would you like to do next?",
                parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=reply_markup,
            )

        logger.info(
            "explanation_sent",
            user_id=telegram_id,
            topic=topic,
            level=level.value,
            chunks=len(chunks),
            has_related=bool(related),
        )

        return LEVEL_CHOSEN

    except TopicUnclearError:
        logger.info("topic_unclear", user_id=telegram_id, topic=topic)
        unclear_text: str = get_text("explanation.unclear", lang)
        await _safe_edit(query, text=escape_markdown(unclear_text), parse_mode=ParseMode.MARKDOWN_V2)
        return LEVEL_CHOSEN

    except Exception:
        logger.exception(
            "handle_level_choice_failed",
            user_id=getattr(update.effective_user, "id", None),
        )
        await _safe_edit(
            query,
            text=escape_markdown(get_text("explanation.error", lang)),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return LEVEL_CHOSEN


# ---------------------------------------------------------------------------
# Safe helpers -- never raise, log and swallow on failure
# ---------------------------------------------------------------------------


async def _safe_edit(query: Any, **kwargs: Any) -> None:
    """Call ``query.edit_message_text(**kwargs)`` and swallow any error.

    Used to protect against race conditions where the original message
    was deleted or already edited.
    """
    try:
        await query.edit_message_text(**kwargs)
    except Exception:
        logger.debug("safe_edit_swallowed", kwarg_keys=list(kwargs.keys()), exc_info=True)


async def handle_action_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Process action buttons: quiz, save, or new topic.

    Callback data is one of:
    - ``action_quiz`` → start a quiz on the last explanation.
    - ``action_save`` → save the last explanation to the library.
    - ``action_new``  → clear state and end the conversation.

    Returns:
        ``QUIZ_ACTIVE`` when entering quiz mode.
        ``LEVEL_CHOSEN`` after saving.
        ``ConversationHandler.END`` after clearing for a new topic.
    """
    query = update.callback_query
    if not query or not query.data:
        return LEVEL_CHOSEN

    user = update.effective_user
    await query.answer()

    if not user:
        return LEVEL_CHOSEN

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]
    action: str = query.data

    if action == "action_quiz":
        # ---------------------------------------------------------------
        # Quiz Me
        # ---------------------------------------------------------------
        explanation_id: str | None = context.user_data.get("last_explanation_id")
        topic: str | None = context.user_data.get("last_topic")

        if not explanation_id:
            no_explain_text: str = get_text("quiz.no_explanation", lang)
            await query.edit_message_text(
                text=escape_markdown(no_explain_text),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            return LEVEL_CHOSEN

        quiz_orchestrator: Any | None = context.bot_data.get("quiz_orchestrator")
        if not quiz_orchestrator:
            logger.error("quiz_orchestrator_not_found", user_id=telegram_id)
            await query.edit_message_text(
                text="Quiz service is unavailable. Please try again later.",
            )
            return LEVEL_CHOSEN

        try:
            quiz: Any = await quiz_orchestrator.generate_quiz(
                telegram_id, UUID(explanation_id),
            )

            if not quiz or not quiz.questions:
                await _safe_edit(query, text="Could not generate quiz questions. Try again!")
                return LEVEL_CHOSEN

            # Store quiz state
            context.user_data["quiz_id"] = str(quiz.id)
            context.user_data["quiz_questions"] = quiz.questions
            context.user_data["quiz_current"] = 0
            context.user_data["quiz_score"] = 0
            context.user_data["quiz_total"] = len(quiz.questions)

            first_question: Any = quiz.questions[0]
            quiz_title: str = get_text("quiz.title", lang)

            # Format and show the first question
            from ezexplain.presentation.formatters import format_quiz_question
            from ezexplain.presentation.keyboards import quiz_keyboard

            question_text = format_quiz_question(first_question, 1, lang)
            options = getattr(first_question, "options", [])
            keyboard = quiz_keyboard(1, options)

            await _safe_edit(
                query,
                text=f"📝 *{escape_markdown(quiz_title)}*\n\n{question_text}",
                parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=keyboard,
            )

            logger.info("quiz_started", user_id=telegram_id, total=len(quiz.questions))
            return QUIZ_ACTIVE

        except Exception:
            logger.exception("quiz_creation_failed", user_id=telegram_id)
            await _safe_edit(query, text="Something went wrong creating the quiz. Try again!")
            return LEVEL_CHOSEN

    elif action == "action_save":
        # ---------------------------------------------------------------
        # Save to Library
        # ---------------------------------------------------------------
        explanation_id = context.user_data.get("last_explanation_id")
        if not explanation_id:
            await _safe_edit(query, text="Nothing to save. Request an explanation first!")
            return LEVEL_CHOSEN

        library_orchestrator: Any | None = context.bot_data.get("library_orchestrator")
        if not library_orchestrator:
            logger.error("library_orchestrator_not_found", user_id=telegram_id)
            await _safe_edit(
                query,
                text="Library service is unavailable. Please try again later.",
            )
            return LEVEL_CHOSEN

        try:
            await library_orchestrator.add_bookmark(telegram_id, UUID(explanation_id))
            saved_text: str = get_text("bookmark.done", lang)

            try:
                await query.answer(text=saved_text, show_alert=False)
            except Exception:
                pass
            try:
                await query.edit_message_reply_markup(
                    reply_markup=action_keyboard(show_quiz=True, show_save=False, show_new=True),
                )
            except Exception:
                logger.debug("save_reply_markup_edit_failed", exc_info=True)

            logger.info("explanation_saved", user_id=telegram_id)
            return LEVEL_CHOSEN

        except Exception:
            logger.exception("save_failed", user_id=telegram_id)
            await _safe_edit(query, text="Could not save to your library. Please try again.")
            return LEVEL_CHOSEN

    elif action == "action_new":
        # ---------------------------------------------------------------
        # New Topic
        # ---------------------------------------------------------------
        context.user_data.pop("topic", None)
        context.user_data.pop("last_explanation_id", None)
        context.user_data.pop("last_level", None)
        context.user_data.pop("last_topic", None)

        await query.edit_message_text(
            text="Sure! What would you like to learn about next?\n\nJust send me a topic!",
        )

        logger.info("new_topic_requested", user_id=telegram_id)
        return -1  # ConversationHandler.END

    return LEVEL_CHOSEN


async def handle_related_topic(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Handle a related-topic button press.

    Sets the chosen related topic as the new ``topic`` in ``user_data``,
    shows the level picker, and transitions back to ``TOPIC_RECEIVED``.

    Returns:
        ``TOPIC_RECEIVED``.
    """
    query = update.callback_query
    if not query or not query.data:
        return TOPIC_RECEIVED

    user = update.effective_user
    try:
        await query.answer()
    except Exception:
        logger.warning("related_topic_answer_failed", exc_info=True)
        return TOPIC_RECEIVED

    if not user:
        return TOPIC_RECEIVED

    try:
        lang: str = (user.language_code or "en")[:2]

        # Extract topic from callback data: "related_quantum_computing"
        raw: str = query.data
        topic_name: str = raw.replace("related_", "").replace("_", " ").strip().title()

        if not topic_name:
            await _safe_edit(query, text="Please send a topic to learn about!")
            return TOPIC_RECEIVED

        # Set as current topic
        context.user_data["topic"] = topic_name

        choose_text: str = get_text(
            "topic.choose_level", lang, topic=escape_markdown(topic_name)
        )

        logger.info(
            "related_topic_chosen",
            user_id=user.id,
            topic=topic_name,
        )

        await _safe_edit(
            query,
            text=f"📝 *{escape_markdown(topic_name)}* — {escape_markdown(choose_text)}",
            parse_mode=ParseMode.MARKDOWN_V2,
            reply_markup=level_picker_keyboard(),
        )

        return TOPIC_RECEIVED

    except Exception:
        logger.exception("handle_related_topic_failed", user_id=user.id if user else None)
        return TOPIC_RECEIVED
