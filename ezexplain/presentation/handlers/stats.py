"""
User statistics command handler.

``stats_command`` fetches and displays the user's learning statistics
(explanations requested, streak, bookmarks, achievements).
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.presentation.formatters import (
    escape_markdown,
    format_stats,
    get_text,
)

logger: Any = structlog.get_logger(__name__)


async def stats_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the ``/stats`` command — show user learning statistics.

    Retrieves stats from the user orchestrator and formats them with
    appropriate emoji icons.
    """
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]

    user_repo: Any | None = context.bot_data.get("user_repo")
    library_orc: Any | None = context.bot_data.get("library_orchestrator")
    if not user_repo:
        logger.error("user_repo_not_found", user_id=telegram_id)
        error_text: str = get_text("errors.generic", lang)
        await message.reply_text(
            text=escape_markdown(error_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    try:
        # Fetch user data
        domain_user = await user_repo.get_by_telegram_id(telegram_id)
        if domain_user is None:
            stats_text = format_stats(
                total_queries=0,
                streak=0,
                bookmarks=0,
                achievements=0,
                lang=lang,
            )
            await message.reply_text(
                text=stats_text,
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            return

        bookmarks_count: int = 0
        if library_orc:
            bookmarks_count = await library_orc.get_bookmark_count(
                telegram_id=telegram_id,
            )

        total_queries: int = getattr(domain_user, "total_queries", 0)
        streak: int = getattr(domain_user, "streak", 0)
        achievements_list: list = getattr(domain_user, "achievements", []) or []
        achievements_count: int = len(achievements_list)

        # Format the stats message
        stats_text: str = format_stats(
            total_queries=total_queries,
            streak=streak,
            bookmarks=bookmarks_count,
            achievements=achievements_count,
            lang=lang,
        )

        await message.reply_text(
            text=stats_text,
            parse_mode=ParseMode.MARKDOWN_V2,
        )

        logger.info(
            "stats_shown",
            user_id=telegram_id,
            total_queries=total_queries,
            streak=streak,
        )

    except Exception:
        logger.exception("stats_fetch_failed", user_id=telegram_id)
        error_text = get_text("errors.generic", lang)
        await message.reply_text(
            text=escape_markdown(error_text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
