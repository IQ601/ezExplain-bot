"""
Quiz command and answer callback handlers.

``quiz_command`` generates quiz questions for the last explanation and
displays the first question.  ``answer_callback`` processes each answer,
shows feedback, and progresses through the quiz.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.common.constants import QUIZ_ACTIVE
from ezexplain.presentation.formatters import (
    escape_markdown,
    format_quiz_question,
    format_quiz_result,
    format_quiz_score,
    get_text,
)
from ezexplain.presentation.keyboards import (
    action_keyboard,
    quiz_keyboard,
)

logger: Any = structlog.get_logger(__name__)


async def quiz_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Handle the ``/quiz`` command — start a quiz on the last explanation.

    Reads ``context.user_data["last_explanation_id"]`` and generates quiz
    questions via the quiz orchestrator.

    Returns:
        ``QUIZ_ACTIVE`` on success.
        ``ConversationHandler.END`` if there is no last explanation.
    """
    user = update.effective_user
    message = update.message
    if not user or not message:
        return -1  # ConversationHandler.END

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]

    explanation_id: str | None = context.user_data.get("last_explanation_id")
    if not explanation_id:
        no_explain_text: str = get_text("quiz.no_explanation", lang)
        await message.reply_text(
            text=escape_markdown(no_explain_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return -1

    quiz_orchestrator: Any | None = context.bot_data.get("quiz_orchestrator")
    if not quiz_orchestrator:
        logger.error("quiz_orchestrator_not_found", user_id=telegram_id)
        await message.reply_text(
            text="Quiz service is unavailable. Please try again later.",
        )
        return -1

    try:
        # Generate quiz via orchestrator
        quiz: Any = await quiz_orchestrator.generate_quiz(telegram_id, UUID(explanation_id))

        if not quiz or not quiz.questions:
            await message.reply_text(
                text="Could not generate quiz questions. Try a different topic!",
            )
            return -1

        # Store quiz state in user_data
        context.user_data["quiz_id"] = str(quiz.id)
        context.user_data["quiz_questions"] = quiz.questions
        context.user_data["quiz_current"] = 0
        context.user_data["quiz_score"] = 0
        context.user_data["quiz_total"] = len(quiz.questions)

        # Show first question
        first_question: Any = quiz.questions[0]
        quiz_title: str = get_text("quiz.title", lang)
        question_text: str = format_quiz_question(first_question, 1, lang)
        options: list[str] = getattr(first_question, "options", [])
        keyboard = quiz_keyboard(0, options)

        await message.reply_text(
            text=f"📝 *{escape_markdown(quiz_title)}*\n\n{question_text}",
            parse_mode=ParseMode.MARKDOWN_V2,
            reply_markup=keyboard,
        )

        logger.info(
            "quiz_started",
            user_id=telegram_id,
            total=len(quiz.questions),
        )
        return QUIZ_ACTIVE

    except Exception:
        logger.exception("quiz_generation_failed", user_id=telegram_id)
        await message.reply_text(
            text="Something went wrong creating the quiz. Please try again.",
        )
        return -1


async def answer_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Process a quiz answer callback.

    Expects callback data in the format ``quiz_ans_{question_index}_{option_index}``.

    Checks the answer, shows correct/wrong feedback with explanation,
    then advances to the next question or shows the final score.

    Returns:
        ``QUIZ_ACTIVE`` if there are more questions.
        ``ConversationHandler.END`` after the final question.
    """
    query = update.callback_query
    if not query or not query.data:
        return QUIZ_ACTIVE

    user = update.effective_user
    await query.answer()

    if not user:
        return QUIZ_ACTIVE

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]

    # Parse callback data
    parts: list[str] = query.data.split("_")
    # parts = ["quiz", "ans", question_index, option_index]
    if len(parts) < 4:
        logger.warning("malformed_quiz_callback", data=query.data)
        return QUIZ_ACTIVE

    try:
        question_index: int = int(parts[2])
        chosen_index: int = int(parts[3])
    except (ValueError, IndexError):
        logger.warning("invalid_quiz_callback_parts", data=query.data)
        return QUIZ_ACTIVE

    # Retrieve quiz state
    questions: list[Any] | None = context.user_data.get("quiz_questions")
    quiz_total: int = context.user_data.get("quiz_total", 0)
    quiz_score: int = context.user_data.get("quiz_score", 0)

    if not questions or question_index >= len(questions):
        logger.warning("quiz_state_invalid", user_id=telegram_id)
        await query.edit_message_text(
            text="The quiz has expired. Start a new one with /quiz",
        )
        return -1

    try:
        question: Any = questions[question_index]
        correct_index: int = getattr(question, "correct_index", -1)
        correct_answer_text: str = ""
        options: list[str] = getattr(question, "options", [])

        if 0 <= correct_index < len(options):
            correct_answer_text = options[correct_index]

        answer_explanation: str = getattr(question, "explanation", "No explanation available.")

        is_correct: bool = (chosen_index == correct_index)
        if is_correct:
            quiz_score += 1
            context.user_data["quiz_score"] = quiz_score

        # Format result feedback
        result_text: str = format_quiz_result(
            correct=is_correct,
            correct_answer=correct_answer_text,
            explanation=answer_explanation,
            lang=lang,
        )

        # Determine next step
        next_index: int = question_index + 1

        if next_index < quiz_total:
            # Show feedback, then next question
            next_question: Any = questions[next_index]
            next_question_text: str = format_quiz_question(
                next_question, next_index + 1, lang
            )
            next_options: list[str] = getattr(next_question, "options", [])
            next_keyboard = quiz_keyboard(next_index, next_options)

            combined_text: str = (
                f"{result_text}\n\n---\n\n"
                f"*{get_text('quiz.title', lang)}* — "
                f"Question {next_index + 1} of {quiz_total}\n\n"
                f"{next_question_text}"
            )

            await query.edit_message_text(
                text=combined_text,
                parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=next_keyboard,
            )

            context.user_data["quiz_current"] = next_index

            logger.info(
                "quiz_answer_processed",
                user_id=telegram_id,
                correct=is_correct,
                question=question_index,
                next=next_index,
            )
            return QUIZ_ACTIVE

        else:
            # Quiz complete — show final score
            score_text: str = format_quiz_score(
                correct=quiz_score,
                total=quiz_total,
                lang=lang,
            )

            full_result: str = (
                f"{result_text}\n\n---\n\n{score_text}"
            )

            # Clean up quiz state
            context.user_data.pop("quiz_questions", None)
            context.user_data.pop("quiz_current", None)
            context.user_data.pop("quiz_score", None)
            context.user_data.pop("quiz_total", None)
            context.user_data.pop("quiz_id", None)

            await query.edit_message_text(
                text=full_result,
                parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=action_keyboard(
                    show_quiz=False,
                    show_save=True,
                    show_new=True,
                ),
            )

            logger.info(
                "quiz_completed",
                user_id=telegram_id,
                score=quiz_score,
                total=quiz_total,
            )
            return -1  # ConversationHandler.END

    except Exception:
        logger.exception("quiz_answer_failed", user_id=telegram_id)
        await query.edit_message_text(
            text="Something went wrong. Please start the quiz again with /quiz",
        )
        return -1
