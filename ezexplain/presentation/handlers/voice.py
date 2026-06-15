"""
Voice message handler.

Downloads the user's voice message, transcribes it via the Groq client,
and presents the transcribed text to the user with a level picker.
"""

from __future__ import annotations

import io
from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.presentation.formatters import escape_markdown, get_text
from ezexplain.presentation.keyboards import level_picker_keyboard

logger: Any = structlog.get_logger(__name__)

_MAX_VOICE_FILE_SIZE: int = 20 * 1024 * 1024  # 20 MB


async def handle_voice(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Process an incoming voice message.

    Downloads the audio, sends a "Listening..." indicator, transcribes
    via ``context.bot_data["groq_client"]``, and shows the transcribed
    text with a difficulty-level picker.
    """
    user = update.effective_user
    message = update.message
    voice = message.voice if message else None

    if not user or not message or not voice:
        return

    telegram_id: int = user.id
    chat_id: int = message.chat_id
    lang: str = (user.language_code or "en")[:2]

    logger.info(
        "voice_received",
        user_id=telegram_id,
        duration_seconds=voice.duration,
        file_size=voice.file_size,
    )

    # Validate file size
    if voice.file_size and voice.file_size > _MAX_VOICE_FILE_SIZE:
        await message.reply_text(
            text="Voice message is too large. Please keep it under 20 MB.",
        )
        return

    # Send "Listening..." indicator
    transcribing_text: str = get_text("voice.transcribing", lang)
    status_msg = await message.reply_text(
        text=f"\U0001f3a4 {escape_markdown(transcribing_text)}",
        parse_mode=ParseMode.MARKDOWN_V2,
    )

    try:
        # Get the Groq client from bot_data
        groq_client: Any | None = context.bot_data.get("groq_client")
        if not groq_client:
            logger.error("groq_client_not_found")
            await status_msg.edit_text(
                text="Voice transcription service is unavailable. Please try again later.",
            )
            return

        # Download the voice file
        voice_file = await voice.get_file()
        file_bytes: bytes = await voice_file.download_as_bytearray()

        # Transcribe via Groq Whisper
        transcribed_text: str = await groq_client.transcribe(
            audio_bytes=bytes(file_bytes),
            filename=f"voice_{telegram_id}.ogg",
        )

        if not transcribed_text or not transcribed_text.strip():
            await status_msg.edit_text(
                text=get_text("voice.failed", lang),
            )
            return

        cleaned_text: str = transcribed_text.strip()

        # Store as topic
        context.user_data["topic"] = cleaned_text

        # Show transcribed text and level picker
        transcribed_line: str = get_text(
            "voice.transcribed", lang, text=escape_markdown(cleaned_text)
        )

        logger.info(
            "voice_transcribed",
            user_id=telegram_id,
            text_length=len(cleaned_text),
        )

        choose_text: str = get_text(
            "topic.choose_level", lang, topic=escape_markdown(cleaned_text[:100])
        )

        await status_msg.edit_text(
            text=(
                f"\U0001f3a4 *Transcribed:*\n"
                f"{escape_markdown(cleaned_text)}\n\n"
                f"\U0001f447 {escape_markdown(choose_text)}"
            ),
            parse_mode=ParseMode.MARKDOWN_V2,
            reply_markup=level_picker_keyboard(),
        )

    except Exception:
        logger.exception("voice_processing_failed", user_id=telegram_id)
        error_text: str = get_text("voice.failed", lang)
        await status_msg.edit_text(
            text=escape_markdown(error_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )


async def handle_voice_fallback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Fallback handler when voice transcription fails or is unavailable.

    Attempts to extract the audio caption if the voice message has a
    text caption, or asks the user to type their request instead.
    """
    user = update.effective_user
    message = update.message

    if not user or not message:
        return

    lang: str = (user.language_code or "en")[:2]

    # Check if the voice message has a caption
    caption: str | None = message.caption
    if caption and caption.strip():
        # Treat the caption as the topic
        context.user_data["topic"] = caption.strip()
        choose_text: str = get_text(
            "topic.choose_level", lang, topic=escape_markdown(caption.strip()[:100])
        )
        await message.reply_text(
            text=(
                f"📝 *{escape_markdown(caption.strip()[:100])}*\n\n"
                f"{escape_markdown(choose_text)}"
            ),
            parse_mode=ParseMode.MARKDOWN_V2,
            reply_markup=level_picker_keyboard(),
        )
        return

    # No caption — ask user to type
    failed_text: str = get_text("voice.failed", lang)
    await message.reply_text(
        text=(
            f"{escape_markdown(failed_text)}\n\n"
            "Please type your topic instead!"
        ),
        parse_mode=ParseMode.MARKDOWN_V2,
    )
