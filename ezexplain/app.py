"""
Application builder — wires all components together.

Creates and returns a fully configured PTB Application with all
infrastructure, repositories, orchestrators, and handlers registered.
"""

import logging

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

# ── Infrastructure ──────────────────────────────────────────────────────────
from ezexplain.infrastructure.llm.groq_client import GroqClient
from ezexplain.infrastructure.llm.fallback_chain import FallbackChain
from ezexplain.infrastructure.cache.redis_cache import RedisCacheService
from ezexplain.infrastructure.persistence.database import init_db

# ── Repositories ────────────────────────────────────────────────────────────
from ezexplain.infrastructure.persistence.repositories.explanation_repo import (
    SqlExplanationRepository,
)
from ezexplain.infrastructure.persistence.repositories.feedback_repo import (
    SqlFeedbackRepository,
)
from ezexplain.infrastructure.persistence.repositories.library_repo import (
    SqlLibraryRepository,
)
from ezexplain.infrastructure.persistence.repositories.quiz_repo import (
    SqlQuizRepository,
)
from ezexplain.infrastructure.persistence.repositories.user_repo import (
    SqlUserRepository,
)

# ── Orchestrators ───────────────────────────────────────────────────────────
from ezexplain.application.compare import CompareOrchestrator
from ezexplain.application.explain import ExplainOrchestrator
from ezexplain.application.feedback import FeedbackOrchestrator
from ezexplain.application.library import LibraryOrchestrator
from ezexplain.application.quiz import QuizOrchestrator

# ── Command handlers ────────────────────────────────────────────────────────
from ezexplain.presentation.handlers.compare import compare_command
from ezexplain.presentation.handlers.feedback import feedback_command
from ezexplain.presentation.handlers.history import history_command
from ezexplain.presentation.handlers.language import language_command
from ezexplain.presentation.handlers.library import library_command
from ezexplain.presentation.handlers.quiz import quiz_command
from ezexplain.presentation.handlers.start import help_command, start_command
from ezexplain.presentation.handlers.stats import stats_command
from ezexplain.presentation.handlers.group import mode_command

# ── Conversation handler (FSM) ──────────────────────────────────────────────
from ezexplain.presentation.conversation import explain_conversation

# ── Callback query handlers ─────────────────────────────────────────────────
from ezexplain.presentation.handlers.explain import (
    handle_action_callback,
    handle_level_choice,
    handle_related_topic,
)
from ezexplain.presentation.handlers.topic import handle_demo_callback
from ezexplain.presentation.handlers.feedback import feedback_callback
from ezexplain.presentation.handlers.language import language_callback
from ezexplain.presentation.handlers.library import library_page_callback
from ezexplain.presentation.handlers.quiz import answer_callback

# ── Message / Inline / Error handlers ───────────────────────────────────────
from ezexplain.presentation.handlers.error_handler import global_error_handler
from ezexplain.presentation.handlers.inline import inline_query
from ezexplain.presentation.handlers.voice import handle_voice

logger = logging.getLogger(__name__)


async def build_application() -> Application:
    """Create and wire the PTB Application with all components.

    Initialization order
    --------------------
    1.  Create the PTB ``Application``.
    2.  Initialize infrastructure (Groq client, fallback chain, database,
        Redis cache).
    3.  Create all repository instances.
    4.  Create all orchestrator instances.
    5.  Store everything in ``app.bot_data``.
    6.  Register **all** handlers (commands, conversation, callbacks,
        messages, inline, error).
    7.  Return the wired ``Application``.

    Redis is treated as optional — if the connection fails the application
    continues to function without caching.
    """
    # ── 1. PTB Application ──────────────────────────────────────────────
    app: Application = (
        ApplicationBuilder()
        .token(settings.telegram_token)
        .build()
    )

    # ── 2. Infrastructure ───────────────────────────────────────────────
    groq = GroqClient()
    fallback = FallbackChain(groq)
    cache = RedisCacheService()

    await init_db()

    try:
        await cache.connect()
        logger.info("Redis cache connected successfully")
    except Exception:
        logger.warning(
            "Redis cache unavailable — continuing without caching",
            exc_info=True,
        )
        cache = None

    # ── 3. Repositories ─────────────────────────────────────────────────
    # Each repository manages its own database sessions internally via
    # ``get_session()``, so no external session is needed here.
    user_repo = SqlUserRepository()
    explanation_repo = SqlExplanationRepository()
    library_repo = SqlLibraryRepository()
    quiz_repo = SqlQuizRepository()
    feedback_repo = SqlFeedbackRepository()

    # ── 4. Orchestrators ────────────────────────────────────────────────
    explain_orc = ExplainOrchestrator(
        fallback, user_repo, explanation_repo, cache
    )
    quiz_orc = QuizOrchestrator(fallback, quiz_repo, explanation_repo)
    compare_orc = CompareOrchestrator(fallback, cache)
    library_orc = LibraryOrchestrator(
        library_repo, explanation_repo, user_repo
    )
    feedback_orc = FeedbackOrchestrator(
        feedback_repo, explanation_repo, user_repo
    )

    # ── 5. bot_data ─────────────────────────────────────────────────────
    app.bot_data["explain_orchestrator"] = explain_orc
    app.bot_data["quiz_orchestrator"] = quiz_orc
    app.bot_data["compare_orchestrator"] = compare_orc
    app.bot_data["library_orchestrator"] = library_orc
    app.bot_data["feedback_orchestrator"] = feedback_orc
    app.bot_data["groq_client"] = groq
    app.bot_data["cache"] = cache
    app.bot_data["user_repo"] = user_repo
    app.bot_data["explanation_repo"] = explanation_repo

    # ── 6. Handler registration ─────────────────────────────────────────
    # -- Command handlers ------------------------------------------------
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("quiz", quiz_command))
    app.add_handler(CommandHandler("compare", compare_command))
    app.add_handler(CommandHandler("library", library_command))
    app.add_handler(CommandHandler("history", history_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("feedback", feedback_command))
    app.add_handler(CommandHandler("language", language_command))
    app.add_handler(CommandHandler("mode", mode_command))

    # -- Conversation handler (FSM) --------------------------------------
    # Must be registered before individual CallbackQueryHandlers so that
    # PTB gives it first chance at matching incoming callback updates.
    app.add_handler(explain_conversation)

    # -- Callback query handlers -----------------------------------------
    app.add_handler(
        CallbackQueryHandler(handle_action_callback, pattern="^action_")
    )
    app.add_handler(
        CallbackQueryHandler(handle_level_choice, pattern="^level_")
    )
    app.add_handler(
        CallbackQueryHandler(handle_demo_callback, pattern="^demo")
    )
    app.add_handler(
        CallbackQueryHandler(handle_related_topic, pattern="^related_")
    )
    app.add_handler(
        CallbackQueryHandler(library_page_callback, pattern="^page_")
    )
    app.add_handler(
        CallbackQueryHandler(answer_callback, pattern="^answer_")
    )
    app.add_handler(
        CallbackQueryHandler(
            feedback_callback, pattern="^feedback_"
        )
    )
    app.add_handler(
        CallbackQueryHandler(
            language_callback, pattern="^language_"
        )
    )

    # -- Message handler (voice) ------------------------------------------
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))

    # -- Inline query handler ---------------------------------------------
    app.add_handler(InlineQueryHandler(inline_query))

    # -- Error handler (catch-all) ----------------------------------------
    app.add_error_handler(global_error_handler)

    # ── 7. Return ───────────────────────────────────────────────────────
    return app
