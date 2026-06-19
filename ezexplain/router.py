"""
Central router — dispatches all text messages and callback queries
based on the user's current state (stored in ``context.user_data["state"]``).

States
------
0 = idle (no active conversation)
1 = awaiting level choice (topic set)
2 = explanation shown (can quiz/save/new/related)
3 = quiz active
4 = awaiting compare level
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.features.explain import (
    handle_demo_topic,
    handle_level_choice,
    handle_related_topic,
    handle_save,
    handle_topic,
)
from ezexplain.features.quiz import handle_answer, handle_quiz_action
from ezexplain.features.compare import handle_compare_level
from ezexplain.features.library import (
    handle_library_delete,
    handle_library_page,
)
from ezexplain.render import escape, get_text

logger = structlog.get_logger(__name__)

STATE_IDLE = 0
STATE_AWAITING_LEVEL = 1
STATE_EXPLANATION = 2
STATE_QUIZ = 3
STATE_AWAITING_COMPARE_LEVEL = 4


async def route_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Dispatch a plain text message based on current state."""
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    state = context.user_data.get("state", STATE_IDLE)

    # Always start a new explain flow from idle
    await handle_topic(update, context)


async def route_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Dispatch a callback query based on its data prefix."""
    query = update.callback_query
    if not query or not query.data:
        return

    data = query.data

    # ── Demo topic flow ──────────────────────────────────────────────────
    if data.startswith("demo_topic_"):
        await handle_demo_topic(update, context)
        return

    # ── Level choice (explain or compare) ────────────────────────────────
    if data.startswith("level_"):
        state = context.user_data.get("state", STATE_IDLE)
        if state == STATE_AWAITING_COMPARE_LEVEL:
            await handle_compare_level(update, context)
        else:
            await handle_level_choice(update, context)
        return

    # ── Action buttons ───────────────────────────────────────────────────
    if data.startswith("action_"):
        action = data[len("action_"):]
        if action == "quiz":
            await handle_quiz_action(update, context)
        elif action == "save":
            await handle_save(update, context)
        elif action == "new":
            _reset_state(context)
            try:
                await query.edit_message_text("Okay, send me a new topic!")
            except Exception:
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text="Okay, send me a new topic!",
                )
        return

    # ── Quiz answers ─────────────────────────────────────────────────────
    if data.startswith("quiz_ans_"):
        await handle_answer(update, context)
        return

    # ── Related topics ───────────────────────────────────────────────────
    if data.startswith("related_"):
        await handle_related_topic(update, context)
        return

    # ── Library pagination / delete ──────────────────────────────────────
    if data.startswith("page_"):
        await handle_library_page(update, context)
        return

    if data.startswith("lib_del_"):
        await handle_library_delete(update, context)
        return

    # ── Demo picker ──────────────────────────────────────────────────────
    if data == "demo":
        from ezexplain.features.explain import handle_demo_callback
        await handle_demo_callback(update, context)
        return

    # ── Help button ──────────────────────────────────────────────────────
    if data == "help":
        user = update.effective_user
        lang = (user.language_code or "en")[:2] if user else "en"
        help_text = (
            f"❓ *{escape(get_text('help.title', lang))}*\n\n"
            "  /explain \\<topic\\> — Explain any topic\n"
            "  /quiz — Take a quiz\n"
            "  /compare \\<a\\> vs \\<b\\> — Compare\n"
            "  /library — Browse saved items\n"
            "  /history — Recent topics\n"
            "  /stats — Your stats\n"
            "  /feedback — Rate an explanation\n"
            "  /language — Change language"
        )
        try:
            await query.edit_message_text(help_text, parse_mode=ParseMode.MARKDOWN_V2)
        except Exception:
            pass
        return

    # ── Language selection ──────────────────────────────────────────────
    if data.startswith("lang_"):
        from ezexplain.features.user import handle_language_callback
        await handle_language_callback(update, context)
        return

    # ── Feedback rating ─────────────────────────────────────────────────
    if data.startswith("feedback_rate_"):
        from ezexplain.features.feedback import handle_feedback_rate
        await handle_feedback_rate(update, context)
        return

    # ── Unknown callback ─────────────────────────────────────────────────
    logger.debug("unknown_callback", data=data)


async def route_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle voice messages — transcribe and start explain flow."""
    user = update.effective_user
    message = update.message
    if not user or not message or not message.voice:
        return

    lang = (user.language_code or "en")[:2]

    try:
        # Download voice
        voice = message.voice
        file = await context.bot.get_file(voice.file_id)

        import io
        buf = io.BytesIO()
        await file.download_to_memory(buf)
        audio_bytes = buf.getvalue()

        # Transcribe
        from ezexplain.llm import GroqClient
        groq_client: GroqClient = context.bot_data.get("groq_client")
        if groq_client:
            transcript = await groq_client.transcribe(audio_bytes)
        else:
            transcript = ""

        if not transcript:
            await message.reply_text(
                escape("Sorry, I couldn't understand that audio."),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            return

        # Show transcription and start explain flow
        from ezexplain.keyboards import level_picker_keyboard
        await message.reply_text(
            f"🗣 *{escape(get_text('voice.transcribed', lang))}*\n{escape(transcript)}",
            parse_mode=ParseMode.MARKDOWN_V2,
            reply_markup=level_picker_keyboard(),
        )

        context.user_data["topic"] = transcript
        context.user_data["state"] = STATE_AWAITING_LEVEL

    except Exception:
        logger.exception("voice_processing_failed")
        await message.reply_text(
            escape(get_text("errors.generic", lang)),
            parse_mode=ParseMode.MARKDOWN_V2,
        )


async def route_inline(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle inline queries (@botname <topic>)."""
    from telegram import InlineQueryResultArticle, InputTextMessageContent

    query = update.inline_query
    if not query or not query.query:
        return

    topic = query.query.strip()
    if not topic:
        return

    level_names = {
        "eli5": "🧒 ELI5",
        "eli10": "🧑 ELI10",
        "high_school": "📚 High School",
        "university": "🎓 University",
    }

    results = []
    for level, name in level_names.items():
        results.append(
            InlineQueryResultArticle(
                id=f"inline_{level}_{topic}",
                title=name,
                description=f"Explain {topic} at {name} level",
                input_message_content=InputTextMessageContent(
                    f"🔍 *{escape(topic)}* at *{escape(name)}* level...\n"
                    f"_(Open this in EzExplain)_",
                    parse_mode=ParseMode.MARKDOWN_V2,
                ),
            )
        )

    await query.answer(results, cache_time=30)


async def route_inline_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle an inline result being selected."""
    chosen = update.chosen_inline_result
    if not chosen or not chosen.result_id:
        return

    result_id = chosen.result_id
    if not result_id.startswith("inline_"):
        return

    parts = result_id.split("_", 2)
    if len(parts) < 3:
        return

    level = parts[1]
    topic = parts[2]

    context.user_data["topic"] = topic
    context.user_data["state"] = STATE_AWAITING_LEVEL

    # The user will see the explain flow in the chat after this


def _reset_state(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Reset conversation state to idle."""
    context.user_data["state"] = STATE_IDLE
    context.user_data.pop("topic", None)
    context.user_data.pop("last_explanation_id", None)
    context.user_data.pop("last_level", None)
    context.user_data.pop("last_topic", None)
    for key in ("quiz_questions", "quiz_current", "quiz_score", "quiz_total", "quiz_id"):
        context.user_data.pop(key, None)
    context.user_data.pop("compare_topics", None)
