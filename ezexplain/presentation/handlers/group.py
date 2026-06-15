"""
Group chat handlers.

``handle_group_message`` responds when the bot is @mentioned in a group.
``mode_command`` toggles quiet / normal mode for a group.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.presentation.formatters import escape_markdown, get_text
from ezexplain.presentation.keyboards import level_picker_keyboard

logger: Any = structlog.get_logger(__name__)


async def handle_group_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle messages in group chats where the bot is @mentioned.

    Extracts the topic text after the bot mention and asks the user to
    pick a difficulty level.  Ignores messages without an explicit
    @mention of the bot.
    """
    user = update.effective_user
    message = update.message
    chat = update.effective_chat

    if not user or not message or not chat:
        return

    # Only process messages in group/supergroup chats
    if chat.type not in ("group", "supergroup"):
        return

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]
    text: str = message.text or message.caption or ""

    if not text:
        return

    # Get the bot's username
    bot_user = await context.bot.get_me()
    bot_username: str = bot_user.username or "ezexplain_bot"

    # Check if the bot is @mentioned
    mention_patterns = (
        f"@{bot_username}",
        bot_username.lower(),
    )

    mentioned: bool = False
    topic: str = text

    for pattern in mention_patterns:
        if pattern.lower() in text.lower():
            mentioned = True
            # Remove the mention from the topic
            topic = text.replace(pattern, "").strip()
            break

    if not mentioned:
        return

    # Check if user has quiet mode enabled in this group
    group_key: str = f"group_mode_{chat.id}"
    quiet_mode: bool = context.user_data.get(group_key, False)

    if quiet_mode:
        logger.debug(
            "group_quiet_mode_ignored",
            user_id=telegram_id,
            chat_id=chat.id,
        )
        return

    # Validate topic
    if not topic:
        await message.reply_text(
            text=(
                f"Hey {user.first_name}! Send me a topic after the mention "
                f"and I'll explain it. Example:\n"
                f"@bot_username quantum computing"
            ),
        )
        return

    if len(topic) > 200:
        await message.reply_text(
            text="Keep the topic under 200 characters, please!",
        )
        return

    # Store topic and show level picker
    context.user_data["topic"] = topic

    logger.info(
        "group_topic_received",
        user_id=telegram_id,
        chat_id=chat.id,
        topic=topic,
    )

    choose_text: str = get_text(
        "topic.choose_level", lang, topic=escape_markdown(topic)
    )

    await message.reply_text(
        text=f"\U0001f44b {escape_markdown(choose_text)}",
        parse_mode=ParseMode.MARKDOWN_V2,
        reply_markup=level_picker_keyboard(),
    )


async def mode_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Toggle quiet / normal mode for the current group.

    In quiet mode, the bot ignores @mentions in that group.
    The setting is stored per-user-per-group in ``context.user_data``.
    """
    user = update.effective_user
    message = update.message
    chat = update.effective_chat

    if not user or not message or not chat:
        return

    # Only works in groups
    if chat.type not in ("group", "supergroup"):
        await message.reply_text(
            text="This command only works in group chats.",
        )
        return

    group_key: str = f"group_mode_{chat.id}"
    current: bool = context.user_data.get(group_key, False)

    # Toggle the mode
    new_mode: bool = not current
    context.user_data[group_key] = new_mode

    mode_text: str = "quiet" if new_mode else "normal"

    logger.info(
        "group_mode_toggled",
        user_id=user.id,
        chat_id=chat.id,
        mode=mode_text,
    )

    if new_mode:
        await message.reply_text(
            text="\U0001f507 Quiet mode ON — I won't respond to mentions in this chat.",
        )
    else:
        await message.reply_text(
            text="\U0001f514 Quiet mode OFF — I'll respond to mentions as usual.",
        )
