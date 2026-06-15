"""
History command handler.

``history_command`` fetches and displays the user's recently requested
explanations.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.presentation.formatters import escape_markdown, get_text

logger: Any = structlog.get_logger(__name__)

_MAX_HISTORY_ITEMS: int = 10


async def history_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the ``/history`` command — show recent explanations.

    Fetches the last *N* explanations from the user history via the explain
    orchestrator and displays them as a formatted list with level icons.
    """
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]

    orchestrator: Any | None = context.bot_data.get("explain_orchestrator")
    if not orchestrator:
        logger.error("explain_orchestrator_not_found", user_id=telegram_id)
        error_text: str = get_text("errors.generic", lang)
        await message.reply_text(
            text=escape_markdown(error_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    try:
        history: list[Any] = await orchestrator.get_history(
            telegram_id=telegram_id,
            limit=_MAX_HISTORY_ITEMS,
        )

        # Build the response
        lines: list[str] = [
            f"\U0001f4cb *{get_text('history.title', lang)}*",
        ]

        if not history:
            empty_text: str = get_text("history.empty", lang)
            lines.append("")
            lines.append(escape_markdown(empty_text))
        else:
            lines.append("")
            for idx, entry in enumerate(history, start=1):
                topic: str = getattr(entry, "topic", getattr(entry, "name", "Unknown"))
                level_icon: str = "\U0001f4dd"
                level_name: str = ""
                timestamp: str = ""

                # Try to extract level icon
                level_val: Any = getattr(entry, "level", None)
                if level_val is not None:
                    level_str: str = str(level_val)
                    try:
                        from ezexplain.domain.value_objects import DifficultyLevel
                        dl = DifficultyLevel.from_str(level_str)
                        level_icon = dl.icon()
                        level_name = dl.label()
                    except ValueError:
                        pass

                # Try to extract timestamp
                ts: Any = getattr(entry, "created_at", None)
                if ts is not None:
                    ts_str: str = str(ts)
                    timestamp = ts_str[:10] if len(ts_str) > 10 else ts_str

                line_parts: list[str] = [
                    f"{idx}. {level_icon} *{escape_markdown(topic[:80])}*"
                ]
                if level_name:
                    line_parts.append(f" ({escape_markdown(level_name)})")
                if timestamp:
                    line_parts.append(f" — _{timestamp}_")

                lines.append("".join(line_parts))
                lines.append("")

        text: str = "\n".join(lines)

        await message.reply_text(
            text=text,
            parse_mode=ParseMode.MARKDOWN_V2,
            disable_web_page_preview=True,
        )

        logger.info(
            "history_shown",
            user_id=telegram_id,
            count=len(history),
        )

    except Exception:
        logger.exception("history_fetch_failed", user_id=telegram_id)
        error_text = get_text("errors.generic", lang)
        await message.reply_text(
            text=escape_markdown(error_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
