"""
Library feature — browse bookmarks, delete them, paginate.
"""

from __future__ import annotations

from typing import Any

import structlog
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from ezexplain.db import get_bookmarks, remove_bookmark
from ezexplain.keyboards import level_icon, library_keyboard
from ezexplain.render import escape, get_text

logger = structlog.get_logger(__name__)

ITEMS_PER_PAGE = 10


async def handle_library_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /library — show the first page of saved bookmarks."""
    user = update.effective_user
    message = update.message
    if not user or not message:
        return

    lang = (user.language_code or "en")[:2]
    await _send_library_page(user.id, message.chat_id, lang, 1, context)


async def handle_library_page(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle pagination callback (page_{n})."""
    query = update.callback_query
    if not query or not query.data:
        return

    if query.data == "lib_page_info":
        await query.answer()
        return

    await query.answer()

    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return

    lang = (user.language_code or "en")[:2]
    try:
        page = int(query.data.replace("page_", ""))
        if page < 1:
            page = 1
    except (ValueError, IndexError):
        return

    await _send_library_page(
        user.id, chat.id, lang, page, context,
        edit_message_id=query.message.message_id if query.message else None,
    )


async def handle_library_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle delete callback (lib_del_{index})."""
    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return

    lang = (user.language_code or "en")[:2]

    try:
        item_index = int(query.data.replace("lib_del_", ""))
    except (ValueError, IndexError):
        return

    page_bookmarks = context.user_data.get("library_page_bookmarks")
    if not page_bookmarks or item_index < 1 or item_index > len(page_bookmarks):
        await _safe_edit(query, text=escape(get_text("errors.generic", lang)), parse_mode=ParseMode.MARKDOWN_V2)
        return

    bm = page_bookmarks[item_index - 1]
    explanation_id = bm.get("explanation_id", "")
    if not explanation_id:
        return

    try:
        await remove_bookmark(user.id, explanation_id)
        current_page = context.user_data.get("library_page_current", 1)
        logger.info("bookmark_deleted", user_id=user.id, explanation_id=explanation_id)

        await _send_library_page(
            user.id, chat.id, lang, current_page, context,
            edit_message_id=query.message.message_id if query.message else None,
        )
    except Exception:
        logger.exception("bookmark_delete_failed")
        await _safe_edit(query, text=escape(get_text("errors.generic", lang)), parse_mode=ParseMode.MARKDOWN_V2)


async def _send_library_page(
    telegram_id: int,
    chat_id: int,
    lang: str,
    page: int,
    context: ContextTypes.DEFAULT_TYPE,
    edit_message_id: int | None = None,
) -> None:
    """Build and send/edit a library page."""
    try:
        bookmarks, total_count = await get_bookmarks(telegram_id, page, ITEMS_PER_PAGE)
        total_pages = max(1, (total_count + ITEMS_PER_PAGE - 1) // ITEMS_PER_PAGE)

        # Store current page data for delete callback
        page_infos = [
            {"explanation_id": b.get("explanation_id", ""), "topic": b.get("topic", "?")}
            for b in bookmarks
        ]
        context.user_data["library_page_bookmarks"] = page_infos
        context.user_data["library_page_current"] = page

        # Build message
        lines = [f"📚 *{escape(get_text('library.title', lang))}*", ""]

        if not bookmarks:
            lines.append(escape(get_text("library.empty", lang)))
        else:
            for i, bm in enumerate(bookmarks, start=1):
                topic = bm.get("topic", "Unknown")
                icon = level_icon(bm.get("level", ""))
                date_str = (bm.get("created_at") or "")[:10]
                lines.append(f"{i}\\. {icon} *{escape(topic[:60])}*")
                if date_str:
                    lines.append(f"   _\\[{escape(date_str)}\\]_")
                lines.append("")

        page_text = get_text("library.page", lang, current=str(page), total=str(total_pages))
        lines.append(f"_{escape(page_text)}_")
        lines.append("")
        lines.append("_Tap a number to remove that item\\._")

        text = "\n".join(lines)
        kb = library_keyboard(page, total_pages, len(bookmarks))

        if edit_message_id:
            await context.bot.edit_message_text(
                chat_id=chat_id, message_id=edit_message_id,
                text=text, parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=kb,
            )
        else:
            await context.bot.send_message(
                chat_id=chat_id, text=text,
                parse_mode=ParseMode.MARKDOWN_V2,
                reply_markup=kb,
            )

    except Exception:
        logger.exception("library_fetch_failed")
        error_text = escape(get_text("errors.generic", lang))
        if edit_message_id:
            try:
                await context.bot.edit_message_text(
                    chat_id=chat_id, message_id=edit_message_id,
                    text=error_text, parse_mode=ParseMode.MARKDOWN_V2,
                )
            except Exception:
                pass
        else:
            try:
                await context.bot.send_message(
                    chat_id=chat_id, text=error_text,
                    parse_mode=ParseMode.MARKDOWN_V2,
                )
            except Exception:
                pass


async def _safe_edit(query: Any, **kwargs: Any) -> None:
    try:
        await query.edit_message_text(**kwargs)
    except Exception:
        logger.debug("safe_edit_swallowed", exc_info=True)
