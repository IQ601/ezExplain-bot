"""
Quiz feature — generate questions for an explanation and process answers.
"""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.db import get_explanation, save_quiz, update_quiz_score
from ezexplain.keyboards import action_keyboard, quiz_keyboard
from ezexplain.llm import FallbackChain, parse_quiz, quiz_prompt
from ezexplain.render import (
    escape,
    format_quiz_question,
    format_quiz_result,
    format_quiz_score,
    get_text,
    split_message,
)

logger = structlog.get_logger(__name__)


async def handle_quiz_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle the /quiz command — start quiz on the last explanation."""
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    lang = (user.language_code or "en")[:2]
    explanation_id = context.user_data.get("last_explanation_id")

    if not explanation_id:
        await message.reply_text(
            escape(get_text("quiz.no_explanation", lang)),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    await _generate_and_show_quiz(update, context, explanation_id, lang, chat_id=message.chat_id)


async def handle_quiz_action(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """User pressed 'Quiz Me' action button."""
    query = update.callback_query
    if not query:
        return
    await query.answer()

    user = update.effective_user
    if not user:
        return

    lang = (user.language_code or "en")[:2]
    explanation_id = context.user_data.get("last_explanation_id")

    if not explanation_id:
        await _safe_edit(query, text=escape(get_text("quiz.no_explanation", lang)), parse_mode=ParseMode.MARKDOWN_V2)
        return

    await _generate_and_show_quiz(update, context, explanation_id, lang, chat_id=update.effective_chat.id)


async def _generate_and_show_quiz(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    explanation_id: str,
    lang: str,
    chat_id: int,
) -> None:
    """Generate quiz questions and show the first one."""
    try:
        exp = await get_explanation(explanation_id)
        if not exp:
            return

        llm: FallbackChain = context.bot_data["llm"]
        prompt = quiz_prompt(exp.get("topic", ""), exp.get("level", ""), exp.get("content", ""))
        raw = await llm.chat(prompt, temperature=0.8)
        questions = parse_quiz(raw)

        if not questions:
            msg = "Could not generate quiz questions. Try a different topic!"
            if update.callback_query:
                await _safe_edit(update.callback_query, text=msg)
            else:
                await context.bot.send_message(chat_id=chat_id, text=msg)
            return

        quiz_id = str(uuid.uuid4())
        await save_quiz({
            "id": quiz_id,
            "explanation_id": explanation_id,
            "questions": questions,
            "total": len(questions),
        })

        context.user_data["quiz_id"] = quiz_id
        context.user_data["quiz_questions"] = questions
        context.user_data["quiz_current"] = 0
        context.user_data["quiz_score"] = 0
        context.user_data["quiz_total"] = len(questions)
        context.user_data["state"] = 3  # quiz active

        first = questions[0]
        text = format_quiz_question(first, 1, len(questions), lang)
        title = f"📝 *{escape(get_text('quiz.title', lang))}*\n\n"
        kb = quiz_keyboard(0, first.get("options", []))

        msg_text = title + text
        if update.callback_query:
            await _safe_edit(update.callback_query, text=msg_text, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=kb)
        else:
            await context.bot.send_message(chat_id=chat_id, text=msg_text, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=kb)

    except Exception:
        logger.exception("quiz_generation_failed")
        if update.callback_query:
            await _safe_edit(update.callback_query, text="Something went wrong creating the quiz. Please try again.")


async def handle_answer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Process a quiz answer callback (quiz_ans_{question}_{option})."""
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    user = update.effective_user
    if not user:
        return

    lang = (user.language_code or "en")[:2]
    parts = query.data.split("_")

    if len(parts) < 4:
        return

    try:
        question_index = int(parts[2])
        chosen_index = int(parts[3])
    except (ValueError, IndexError):
        return

    questions = context.user_data.get("quiz_questions")
    quiz_total = context.user_data.get("quiz_total", 0)
    quiz_score = context.user_data.get("quiz_score", 0)

    if not questions or question_index >= len(questions):
        await _safe_edit(query, text="The quiz has expired. Start a new one with /quiz")
        context.user_data["state"] = 2
        return

    try:
        question = questions[question_index]
        correct_index = question.get("correct_index", -1)
        options = question.get("options", [])
        correct_answer = options[correct_index] if 0 <= correct_index < len(options) else "?"
        answer_explanation = question.get("explanation", "No explanation.")

        is_correct = chosen_index == correct_index
        if is_correct:
            quiz_score += 1
            context.user_data["quiz_score"] = quiz_score

        result_text = format_quiz_result(is_correct, correct_answer, answer_explanation, lang)
        next_index = question_index + 1

        if next_index < quiz_total:
            next_q = questions[next_index]
            next_text = format_quiz_question(next_q, next_index + 1, quiz_total, lang)
            combined = f"{result_text}\n\n---\n\n*{escape(get_text('quiz.title', lang))}* — Question {next_index + 1}/{quiz_total}\n\n{next_text}"
            next_kb = quiz_keyboard(next_index, next_q.get("options", []))

            await _safe_edit(query, text=combined, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=next_kb)
            context.user_data["quiz_current"] = next_index
        else:
            # Quiz complete
            score_text = format_quiz_score(quiz_score, quiz_total, lang)
            full = f"{result_text}\n\n---\n\n{score_text}"

            # Update DB
            quiz_id = context.user_data.get("quiz_id")
            if quiz_id:
                await update_quiz_score(quiz_id, quiz_score, completed=True)

            # Clean up state
            for key in ("quiz_questions", "quiz_current", "quiz_score", "quiz_total", "quiz_id"):
                context.user_data.pop(key, None)
            context.user_data["state"] = 2  # back to has-explanation

            await _safe_edit(query, text=full, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=action_keyboard(show_quiz=False))

    except Exception:
        logger.exception("quiz_answer_failed")
        await _safe_edit(query, text="Something went wrong. Start the quiz again with /quiz")


async def _safe_edit(query: Any, **kwargs: Any) -> None:
    try:
        await query.edit_message_text(**kwargs)
    except Exception:
        logger.debug("safe_edit_swallowed", exc_info=True)
