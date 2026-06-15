"""
Library command and pagination handlers.

``library_command`` shows the user's saved explanations with pagination.
``library_page_callback`` handles page navigation.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.domain.value_objects import DifficultyLevel
from ezexplain.presentation.formatters import escape_markdown, get_text
from ezexplain.presentation.keyboards import pagination_keyboard

logger: Any = structlog.get_logger(__name__)

_ITEMS_PER_PAGE: int = 5


async def library_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the ``/library`` command — show saved explanations.

    Fetches user bookmarks from the library orchestrator with pagination
    and displays them as a numbered list with Prev / Next buttons.
    """
    user = update.effective_user
    chat = update.effective_chat
    message = update.message
    if not user or not chat or not message:
        return

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]
    page: int = 1

    await _send_library_page(telegram_id, chat.id, lang, page, context)


async def library_page_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle pagination button presses for the library view.

    Expects callback data in the format ``page_{number}``.
    """
    query = update.callback_query
    if not query or not query.data:
        return

    user = update.effective_user
    chat = update.effective_chat
    await query.answer()

    if not user or not chat:
        return

    telegram_id: int = user.id
    lang: str = (user.language_code or "en")[:2]

    # Parse page number from callback data: "page_2"
    try:
        page: int = int(query.data.replace("page_", ""))
        if page < 1:
            page = 1
    except (ValueError, IndexError):
        logger.warning("invalid_page_callback", data=query.data)
        return

    await _send_library_page(
        telegram_id,
        chat.id,
        lang,
        page,
        context,
        edit_message_id=query.message.message_id if query.message else None,
    )


async def _send_library_page(
    telegram_id: int,
    chat_id: int,
    lang: str,
    page: int,
    context: ContextTypes.DEFAULT_TYPE,
    edit_message_id: int | None = None,
) -> None:
    """Build and send / edit a library page.

    Args:
        telegram_id: Telegram user ID.
        chat_id: Chat to send the message to.
        lang: User's language code.
        page: Page number (1-indexed).
        context: The handler context (provides ``bot_data``).
        edit_message_id: If set, edit this message instead of sending a new one.
    """
    library_orchestrator: Any | None = context.bot_data.get("library_orchestrator")
    if not library_orchestrator:
        logger.error("library_orchestrator_not_found", user_id=telegram_id)
        error_text: str = get_text("errors.generic", lang)
        if edit_message_id:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=edit_message_id,
                text=escape_markdown(error_text),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
        else:
            await context.bot.send_message(
                chat_id=chat_id,
                text=escape_markdown(error_text),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
        return

    try:
        # Fetch bookmarks for the requested page
        bookmarks: list[Any]
        total_pages: int

        result = await library_orchestrator.get_library(
            telegram_id=telegram_id,
            page=page,
            per_page=_ITEMS_PER_PAGE,
        )

        # get_library returns (bookmarks, total_count) — compute page count
        if isinstance(result, tuple):
            bookmarks, total_count = result
            total_pages = max(1, (total_count + _ITEMS_PER_PAGE - 1) // _ITEMS_PER_PAGE)
        elif isinstance(result, dict):
            bookmarks = result.get("bookmarks", [])
            total_pages = result.get("total_pages", 1)
        else:
            bookmarks = list(result) if result else []
            total_pages = 1

        if total_pages < 1:
            total_pages = 1

        # Build the message text
        lines: list[str] = [
            f"\U0001f4da *{get_text('library.title', lang)}*",
        ]

        if not bookmarks:
            empty_text: str = get_text("library.empty", lang)
            lines.append("")
            lines.append(empty_text)
        else:
            # Fetch explanations to get topic / level for each bookmark
            explanation_repo = context.bot_data.get("explanation_repo")
            lines.append("")
            for i, bm in enumerate(bookmarks, start=1):
                topic = "Unknown"
                level_icon = "\U0001f4dd"
                date_str = ""

                # Use the bookmark's own created_at as fallback
                bm_created = getattr(bm, "created_at", None)
                if bm_created:
                    date_str = str(bm_created)[:10]

                if explanation_repo:
                    exp_id = getattr(bm, "explanation_id", None)
                    if exp_id:
                        exp = await explanation_repo.get_by_id(exp_id)
                        if exp:
                            topic = getattr(exp, "topic", topic)
                            level_val = getattr(exp, "level", None)
                            if level_val is not None:
                                try:
                                    dl = DifficultyLevel(level_val) if isinstance(level_val, str) else level_val
                                    level_icon = dl.icon()
                                except (ValueError, AttributeError):
                                    level_icon = "\U0001f4dd"

                lines.append(
                    f"{i}. {level_icon} *{escape_markdown(topic[:60])}*"
                )
                if date_str:
                    lines.append(f"   _{date_str}_")
                lines.append("")

        page_info: str = get_text("library.page", lang, current=page, total=total_pages)
        lines.append(f"_{escape_markdown(page_info)}_")

        text: str = "\n".join(lines)
        pagination: Any = pagination_keyboard(page, total_pages)

        if edit_message_id:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=edit_message_id,
                text=text,
                parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=pagination,
            )
        else:
            await context.bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=pagination,
            )

        logger.info(
            "library_page_shown",
            user_id=telegram_id,
            page=page,
            total_pages=total_pages,
            bookmark_count=len(bookmarks),
        )

    except Exception:
        logger.exception("library_fetch_failed", user_id=telegram_id, page=page)
        error_text = get_text("errors.generic", lang)
        if edit_message_id:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=edit_message_id,
                text=escape_markdown(error_text),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
        else:
            await context.bot.send_message(
                chat_id=chat_id,
                text=escape_markdown(error_text),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
