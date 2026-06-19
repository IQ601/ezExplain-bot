"""
Application builder — wires all components together.

Creates and returns a fully configured PTB Application with a simple
router-based dispatch system (no ConversationHandler).
"""

from __future__ import annotations

import structlog
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    InlineQueryHandler,
    MessageHandler,
    filters,
)

from config import settings

# Infrastructure
from ezexplain.cache import Cache
from ezexplain.db import init_db
from ezexplain.llm import GroqClient, FallbackChain

# Router
from ezexplain.router import route_callback, route_inline, route_text, route_voice

# Commands
from ezexplain.features.explain import handle_topic, handle_history
from ezexplain.features.quiz import handle_quiz_command
from ezexplain.features.compare import handle_compare_command
from ezexplain.features.library import handle_library_command
from ezexplain.features.feedback import handle_feedback_command
from ezexplain.features.user import (
    handle_start,
    handle_help,
    handle_stats,
    handle_language_command,
    handle_mode_command,
)

# Error handler
from ezexplain.error_handler import global_error_handler

logger = structlog.get_logger(__name__)


async def build_application() -> Application:
    """Create and wire the PTB Application with all components."""
    # ── 1. PTB Application ──────────────────────────────────────────────
    app: Application = (
        ApplicationBuilder()
        .token(settings.telegram_token)
        .build()
    )

    # ── 2. Infrastructure ───────────────────────────────────────────────
    groq = GroqClient()
    fallback = FallbackChain(groq)
    cache = Cache()

    await init_db()

    try:
        await cache.connect()
        logger.info("redis_cache_connected")
    except Exception:
        logger.warning("redis_cache_unavailable_continuing_without")

    # ── 3. Store in bot_data ────────────────────────────────────────────
    app.bot_data["llm"] = fallback
    app.bot_data["groq_client"] = groq
    app.bot_data["cache"] = cache

    # ── 4. Handler registration ─────────────────────────────────────────
    # All commands are registered as standalone CommandHandlers.
    # They always work — even when a conversation is active — because PTB
    # dispatches to the first matching handler and CommandHandlers match
    # by exact command name.
    app.add_handler(CommandHandler("start", handle_start))
    app.add_handler(CommandHandler("help", handle_help))
    app.add_handler(CommandHandler("explain", handle_topic))
    app.add_handler(CommandHandler("quiz", handle_quiz_command))
    app.add_handler(CommandHandler("compare", handle_compare_command))
    app.add_handler(CommandHandler("library", handle_library_command))
    app.add_handler(CommandHandler("history", handle_history))
    app.add_handler(CommandHandler("stats", handle_stats))
    app.add_handler(CommandHandler("feedback", handle_feedback_command))
    app.add_handler(CommandHandler("language", handle_language_command))
    app.add_handler(CommandHandler("mode", handle_mode_command))

    # Text messages — routed through the state machine
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, route_text))

    # Voice messages
    app.add_handler(MessageHandler(filters.VOICE, route_voice))

    # Callback queries — dispatched by prefix in route_callback
    # Single handler catches ALL callback data patterns
    app.add_handler(CallbackQueryHandler(route_callback))

    # Inline queries
    app.add_handler(InlineQueryHandler(route_inline))

    # Language callback (comes from /language button)
    # This is a callback, but we register it as a CommandHandler
    # via the universal CallbackQueryHandler above. No extra handler needed.

    # Error handler
    app.add_error_handler(global_error_handler)

    return app
