"""
Explain feature — receive topic → choose level → see explanation.
"""

from __future__ import annotations

import uuid
from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.db import (
    get_or_create_user,
    get_user_explanations,
    increment_queries,
    save_explanation,
)
from ezexplain.keyboards import (
    action_keyboard,
    level_picker_keyboard,
    related_topics_keyboard,
)
from ezexplain.llm import (
    FallbackChain,
    LlmError,
    explain_prompt,
    parse_explanation,
)
from ezexplain.render import (
    escape,
    format_explanation,
    get_text,
    split_message,
)
from ezexplain.cache import Cache

logger = structlog.get_logger(__name__)

MAX_TOPIC_LENGTH = 200


async def handle_topic(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """User sent a text message or /explain command — start the explain flow."""
    user = update.effective_user
    message = update.message
    if not user or not message or not message.text:
        return

    text = message.text.strip()
    if text.startswith("/explain"):
        text = text[len("/explain"):].strip()

    lang = (user.language_code or "en")[:2]

    if not text:
        await message.reply_text(
            escape(get_text("topic.empty", lang)),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    if len(text) > MAX_TOPIC_LENGTH:
        await message.reply_text(
            escape(get_text("topic.too_long", lang)),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    context.user_data["topic"] = text
    context.user_data["state"] = 1  # awaiting level

    reply = f"📝 {get_text('topic.choose_level', lang, topic=escape(text))}"
    await message.reply_text(
        reply,
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=level_picker_keyboard(),
    )


async def handle_level_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """User picked a difficulty level — generate and show the explanation."""
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    user = update.effective_user
    if not user:
        return

    level = query.data.replace("level_", "")
    topic = context.user_data.get("topic", "")
    lang = (user.language_code or "en")[:2]

    if not topic:
        await _safe_edit(query, text=escape(get_text("errors.generic", lang)), parse_mode=ParseMode.MARKDOWN_V2)
        return

    # Show thinking indicator
    thinking = await query.edit_message_text(
        f"🧠 {escape(get_text('explanation.thinking', lang))}",
        parse_mode=ParseMode.MARKDOWN_V2,
    )

    try:
        llm: FallbackChain = context.bot_data["llm"]
        cache: Cache | None = context.bot_data.get("cache")

        # Check cache
        cache_key = f"explain:{topic.lower()}:{level}"
        cached = await cache.get(cache_key) if cache else None

        if cached:
            import json
            parsed = json.loads(cached)
        else:
            prompt = explain_prompt(topic, level, lang)
            raw = await llm.chat(prompt)
            parsed = parse_explanation(raw)

            if not parsed.get("core_idea") or parsed["core_idea"].strip().upper() == "UNCLEAR":
                await _safe_edit(query, text=escape(get_text("explanation.unclear", lang)), parse_mode=ParseMode.MARKDOWN_V2)
                context.user_data.pop("topic", None)
                context.user_data["state"] = 0
                return

            if cache:
                import json
                await cache.set(cache_key, json.dumps(parsed), ttl=3600)

        # Persist explanation
        exp_id = str(uuid.uuid4())
        telegram_id = user.id
        await save_explanation({
            "id": exp_id,
            "user_id": telegram_id,
            "topic": topic,
            "topic_language": lang,
            "level": level,
            "content": parsed.get("explanation", ""),
            "core_idea": parsed.get("core_idea", ""),
            "key_takeaway": parsed.get("key_takeaway", ""),
            "analogy": parsed.get("analogy", ""),
            "related_topics": parsed.get("related_topics", []),
            "model_used": "llm",
            "latency_ms": None,
            "tokens_used": None,
        })

        # Ensure user exists in DB, increment queries
        await get_or_create_user(telegram_id, user.username, user.first_name, lang)
        await increment_queries(telegram_id)

        # Store in user_data
        context.user_data["last_explanation_id"] = exp_id
        context.user_data["last_level"] = level
        context.user_data["last_topic"] = topic
        context.user_data["state"] = 2  # has explanation

        # Build the display message
        exp_dict = {
            "topic": topic,
            "level": level,
            "content": parsed.get("explanation", ""),
            "core_idea": parsed.get("core_idea", ""),
            "key_takeaway": parsed.get("key_takeaway", ""),
            "analogy": parsed.get("analogy", ""),
            "related_topics": parsed.get("related_topics", []),
        }
        formatted = format_explanation(exp_dict, lang)
        related = parsed.get("related_topics", [])
        keyboard = action_keyboard()
        if related:
            keyboard = related_topics_keyboard(related)
            # Combine: actions on top row, related on second
            combined = action_keyboard()
            from telegram import InlineKeyboardMarkup
            all_rows = combined.inline_keyboard + keyboard.inline_keyboard
            keyboard = InlineKeyboardMarkup(all_rows)

        # Delete thinking message and send fresh
        try:
            await thinking.delete()
        except Exception:
            pass

        parts = split_message(formatted)
        for i, part in enumerate(parts):
            kb = keyboard if i == len(parts) - 1 else None
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=part,
                parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=kb,
            )

    except LlmError:
        logger.exception("explanation_llm_failed", topic=topic)
        await _safe_edit(query, text=escape(get_text("explanation.all_models_down", lang)), parse_mode=ParseMode.MARKDOWN_V2)
    except Exception:
        logger.exception("explanation_failed", topic=topic)
        await _safe_edit(query, text=escape(get_text("errors.generic", lang)), parse_mode=ParseMode.MARKDOWN_V2)


async def handle_demo_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show demo topic picker."""
    query = update.callback_query
    if not query:
        return
    await query.answer()
    from ezexplain.keyboards import demo_topic_keyboard
    await _safe_edit(query, text="Pick a topic to get started:", reply_markup=demo_topic_keyboard())


async def handle_demo_topic(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """User picked a demo topic."""
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    raw = query.data
    topic = raw.replace("demo_topic_", "").replace("_", " ").strip().title()
    if not topic:
        return

    context.user_data["topic"] = topic
    context.user_data["state"] = 1

    user = update.effective_user
    lang = (user.language_code or "en")[:2] if user else "en"
    reply = f"📝 {get_text('topic.choose_level', lang, topic=escape(topic))}"
    await _safe_edit(query, text=reply, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=level_picker_keyboard())


async def handle_related_topic(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """User clicked a related topic button."""
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    topic = query.data.replace("related_", "").replace("_", " ").strip().title()
    if not topic:
        return

    context.user_data["topic"] = topic
    context.user_data["state"] = 1

    user = update.effective_user
    lang = (user.language_code or "en")[:2] if user else "en"
    reply = f"📝 {get_text('topic.choose_level', lang, topic=escape(topic))}"
    await _safe_edit(query, text=reply, parse_mode=ParseMode.MARKDOWN_V2, reply_markup=level_picker_keyboard())


async def handle_save(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Save the last explanation to the user's library."""
    query = update.callback_query
    if not query:
        return
    await query.answer()

    explanation_id = context.user_data.get("last_explanation_id")
    if not explanation_id:
        return

    from uuid import UUID
    from ezexplain.db import add_bookmark
    user = update.effective_user
    lang = (user.language_code or "en")[:2] if user else "en"

    try:
        bm_id = str(uuid.uuid4())
        ok = await add_bookmark(bm_id, user.id, explanation_id)
        if ok:
            text = escape(get_text("library.saved", lang))
            logger.info("bookmark_added", user_id=user.id, explanation_id=explanation_id)
        else:
            text = escape("Already saved to your library.")

        # Update keyboard to show it's saved
        from ezexplain.keyboards import action_keyboard
        kb = action_keyboard(show_save=False)
        try:
            await query.edit_message_reply_markup(reply_markup=kb)
        except Exception:
            pass

        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=text,
            parse_mode=ParseMode.MARKDOWN_V2,
        )
    except Exception:
        logger.exception("bookmark_failed")
        await _safe_edit(query, text=escape(get_text("errors.generic", lang)), parse_mode=ParseMode.MARKDOWN_V2)


async def handle_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show the user's recent explanations."""
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    lang = (user.language_code or "en")[:2]
    try:
        exps = await get_user_explanations(user.id, limit=10)
        if not exps:
            await message.reply_text(
                escape(get_text("history.empty", lang)),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            return

        lines = [f"📜 *{escape(get_text('history.title', lang))}*", ""]
        for exp in exps:
            icon = level_icon(exp.get("level", ""))
            topic = exp.get("topic", "?")
            date = (exp.get("created_at") or "")[:10]
            lines.append(f"{icon} *{escape(topic[:60])}*")
            if date:
                lines.append(f"   _\\[{escape(date)}\\]_")
            lines.append("")

        await message.reply_text(
            "\n".join(lines),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
    except Exception:
        logger.exception("history_failed")
        await message.reply_text(
            escape(get_text("errors.generic", lang)),
            parse_mode=ParseMode.MARKDOWN_V2,
        )


def level_icon(level: str) -> str:
    from ezexplain.keyboards import LEVEL_CONFIG
    return LEVEL_CONFIG.get(level, ("📝", ""))[0]


async def _safe_edit(query: Any, **kwargs: Any) -> None:
    """Edit a message, swallowing 'message not modified' and similar errors."""
    try:
        await query.edit_message_text(**kwargs)
    except Exception:
        logger.debug("safe_edit_swallowed", exc_info=True)
