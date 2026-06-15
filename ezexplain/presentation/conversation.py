"""
Conversation state constants and the main ``ConversationHandler`` definition.

State machine
-------------
``IDLE``
    No active conversation.
``TOPIC_RECEIVED`` (1)
    User provided a topic; waiting for level choice.
``LEVEL_CHOSEN`` (2)
    Explanation was shown; waiting for an action (quiz / save / new topic).
``QUIZ_ACTIVE`` (3)
    Quiz in progress; waiting for answer callbacks.
``FEEDBACK_ACTIVE`` (4)
    Feedback in progress (reserved for future use).
"""

from __future__ import annotations

import structlog
from telegram import Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from ezexplain.common.constants import IDLE, TOPIC_RECEIVED, LEVEL_CHOSEN, QUIZ_ACTIVE

from ezexplain.presentation.handlers.explain import (
    handle_action_callback,
    handle_level_choice,
    handle_related_topic,
)
from ezexplain.presentation.handlers.quiz import answer_callback
from ezexplain.presentation.handlers.topic import (
    handle_demo_topic,
    handle_topic,
)

# Text input handler used in multiple states so users can type a new topic
# at any point instead of being trapped by the FSM.
_TEXT_HANDLER: MessageHandler = MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    handle_topic,
)

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Cancel command (fallback for all conversation states)
# ---------------------------------------------------------------------------


async def cancel_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    """Cancel the current conversation and reset user data."""
    logger.info(
        "conversation_cancelled",
        user_id=update.effective_user.id if update.effective_user else None,
    )
    context.user_data.clear()

    if update.message:
        await update.message.reply_text(
            "Alright, let's start over. Send me a topic whenever you're ready!",
        )
    elif update.callback_query:
        query = update.callback_query
        await query.answer()
        await query.edit_message_text(
            "Cancelled. Send me a topic whenever you're ready!",
        )

    return ConversationHandler.END


# ---------------------------------------------------------------------------
# ConversationHandler
# ---------------------------------------------------------------------------

explain_conversation: ConversationHandler = ConversationHandler(
    entry_points=[
        # Direct text messages (the primary way users ask for explanations)
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_topic,
        ),
        # Explicit /explain <topic> command
        CommandHandler("explain", handle_topic),
        # Demo topic button callbacks
        CallbackQueryHandler(
            handle_demo_topic,
            pattern=r"^demo_topic_",
        ),
        # Related-topic buttons (when clicked outside an active conversation)
        CallbackQueryHandler(
            handle_related_topic,
            pattern=r"^related_.+",
        ),
    ],
    states={
        TOPIC_RECEIVED: [
            # User chose a difficulty level
            CallbackQueryHandler(
                handle_level_choice,
                pattern=r"^level_",
            ),
            # Text message restarts topic input (overwrites previous topic)
            _TEXT_HANDLER,
        ],
        LEVEL_CHOSEN: [
            # Action buttons: quiz, save, new topic
            CallbackQueryHandler(
                handle_action_callback,
                pattern=r"^action_",
            ),
            # Related topic buttons
            CallbackQueryHandler(
                handle_related_topic,
                pattern=r"^related_.+",
            ),
            # Text message starts a new topic — prevents the user from being
            # trapped in the conversation after the first explanation.
            _TEXT_HANDLER,
        ],
        QUIZ_ACTIVE: [
            # Answer selection during quiz
            CallbackQueryHandler(
                answer_callback,
                pattern=r"^quiz_ans_",
            ),
            # Allow cancelling during quiz
            CallbackQueryHandler(
                handle_action_callback,
                pattern=r"^action_new$",
            ),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", cancel_command),
    ],
    name="explain_conversation",
    persistent=False,
)
