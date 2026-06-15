"""
Feedback command and callback handlers.

``feedback_command`` shows a 1-5 rating keyboard.
``feedback_callback`` records the rating and, if provided, stores an optional
comment via a follow-up message.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.presentation.formatters import escape_markdown, get_text
from ezexplain.presentation.keyboards import feedback_keyboard

logger: Any = structlog.get_logger(__name__)


async def feedback_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the ``/feedback`` command — show a 1-5 rating keyboard.

    Checks that there is a recent explanation to rate before showing the
    keyboard.
    """
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]

    # Check if there is something to rate
    explanation_id: str | None = context.user_data.get("last_explanation_id")
    if not explanation_id:
        no_explain_text: str = get_text("quiz.no_explanation", lang)
        await message.reply_text(
            text=escape_markdown(no_explain_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    prompt_text: str = get_text("feedback.prompt", lang)

    logger.info(
        "feedback_prompted",
        user_id=telegram_id,
    )

    await message.reply_text(
        text=f"⭐ {escape_markdown(prompt_text)}",
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=feedback_keyboard(),
    )


async def feedback_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the rating button press from the feedback keyboard.

    Expects callback data ``feedback_rate_{score}`` (1 to 5).
    Records the rating via the user orchestrator and shows a thank-you
    message.  Optionally asks for a written comment.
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

    # Parse score from callback data: "feedback_rate_4"
    try:
        score: int = int(query.data.replace("feedback_rate_", ""))
        if not (1 <= score <= 5):
            raise ValueError(f"Score out of range: {score}")
    except (ValueError, IndexError):
        logger.warning("invalid_feedback_score", data=query.data)
        await query.edit_message_text(
            text="Invalid rating. Please use /feedback and select 1-5.",
        )
        return

    explanation_id: str | None = context.user_data.get("last_explanation_id")
    if not explanation_id:
        await query.edit_message_text(
            text="Nothing to rate. Ask me to explain something first!",
        )
        return

    # Record the feedback
    feedback_orc: Any | None = context.bot_data.get("feedback_orchestrator")
    if not feedback_orc:
        logger.error("feedback_orchestrator_not_found", user_id=telegram_id)
        await query.edit_message_text(
            text="Feedback service is unavailable. Please try again later.",
        )
        return

    try:
        await feedback_orc.submit_feedback(
            telegram_id=telegram_id,
            explanation_id=explanation_id,
            score=score,
        )

        thanks_text: str = get_text("feedback.thanks", lang)
        stars_display: str = "⭐" * score

        await query.edit_message_text(
            text=(
                f"{stars_display}\n\n"
                f"{escape_markdown(thanks_text)}\n\n"
                "_If you'd like to add a comment, just type it below. "
                "Otherwise, you're all set!_"
            ),
            parse_mode=ParseMode.MARKDOWN_V2,
        )

        # Store feedback state so follow-up text messages can be captured
        context.user_data["feedback_pending"] = True

        logger.info(
            "feedback_recorded",
            user_id=telegram_id,
            score=score,
            explanation_id=explanation_id,
        )

    except Exception:
        logger.exception("feedback_failed", user_id=telegram_id)
        error_text: str = get_text("errors.generic", lang)
        await query.edit_message_text(
            text=escape_markdown(error_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
