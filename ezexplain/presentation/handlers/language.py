"""
Language preference command and callback handlers.

``language_command`` shows a language picker keyboard.
``language_callback`` sets the user's preferred language and confirms.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.domain.value_objects import Language
from ezexplain.presentation.formatters import escape_markdown, get_text
from ezexplain.presentation.keyboards import language_keyboard

logger: Any = structlog.get_logger(__name__)


async def language_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the ``/language`` command — show a language picker.

    Displays an inline keyboard with the available languages (English,
    Russian, Uzbek, Spanish).
    """
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    current_lang: str = context.user_data.get("language", user.language_code or "en")[:2]

    prompt_text: str = get_text("language.prompt", current_lang)

    logger.info(
        "language_prompted",
        user_id=user.id,
        current_language=current_lang,
    )

    await message.reply_text(
        text=f"\U0001f30d {escape_markdown(prompt_text)}",
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=language_keyboard(),
    )


async def language_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the language selection callback.

    Expects callback data in the format ``lang_{code}``
    (e.g. ``lang_en``, ``lang_ru``).  Sets the user's language preference
    in ``context.user_data["language"]`` and confirms with a message in
    the newly selected language.
    """
    query = update.callback_query
    if not query or not query.data:
        return

    user = update.effective_user
    await query.answer()

    if not user:
        return

    # Parse language code from callback data: "lang_en"
    code: str = query.data.replace("lang_", "").strip().lower()[:2]

    try:
        language: Language = Language.from_telegram_code(code)
    except ValueError:
        logger.warning("invalid_language_code", data=query.data)
        await query.edit_message_text(
            text="Invalid language selected. Please try /language again.",
        )
        return

    # Store the language preference
    context.user_data["language"] = language.value

    logger.info(
        "language_changed",
        user_id=user.id,
        language=language.value,
    )

    # Confirm in the newly selected language
    confirm_text: str = get_text(
        "language.changed",
        lang=language.value,
    )

    # Map to display name
    display_name: str
    lang_labels: dict[str, str] = {
        "en": "English",
        "ru": "Russian",
        "uz": "Uzbek",
        "es": "Spanish",
    }
    display_name = lang_labels.get(language.value, language.value.upper())

    await query.edit_message_text(
        text=(
            f"\U0001f30d *{escape_markdown(confirm_text)}*\n\n"
            f"{_language_flag(language.value)} {escape_markdown(display_name)}"
        ),
        parse_mode=ParseMode.MARKDOWN_V2,
    )

    # Also reply in the new language to confirm the setting persisted
    language_prompt: str = get_text("language.prompt", language.value)
    await context.bot.send_message(
        chat_id=query.message.chat_id if query.message else user.id,
        text=f"{_language_flag(language.value)} {escape_markdown(language_prompt)}",
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=language_keyboard(),
    )


def _language_flag(code: str) -> str:
    """Return a flag emoji for a given language code."""
    flags: dict[str, str] = {
        "en": "\U0001f1fa\U0001f1f8",
        "ru": "\U0001f1f7\U0001f1fa",
        "uz": "\U0001f1fa\U0001f1ff",
        "es": "\U0001f1ea\U0001f1f8",
    }
    return flags.get(code, "\U0001f30d")
