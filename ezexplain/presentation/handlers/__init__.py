"""
Export all handler functions and the conversation handler for registration.
"""

from ezexplain.presentation.handlers.start import (
    help_command,
    start_command,
)
from ezexplain.presentation.handlers.topic import (
    handle_demo_callback,
    handle_demo_topic,
    handle_topic,
)
from ezexplain.presentation.handlers.explain import (
    handle_action_callback,
    handle_level_choice,
    handle_related_topic,
)
from ezexplain.presentation.handlers.quiz import answer_callback, quiz_command
from ezexplain.presentation.handlers.compare import compare_command, compare_level_callback
from ezexplain.presentation.handlers.library import (
    library_command,
    library_page_callback,
)
from ezexplain.presentation.handlers.bookmark import bookmark_callback
from ezexplain.presentation.handlers.history import history_command
from ezexplain.presentation.handlers.feedback import (
    feedback_callback,
    feedback_command,
)
from ezexplain.presentation.handlers.inline import (
    inline_chosen,
    inline_query,
)
from ezexplain.presentation.handlers.voice import (
    handle_voice,
    handle_voice_fallback,
)
from ezexplain.presentation.handlers.stats import stats_command
from ezexplain.presentation.handlers.group import (
    handle_group_message,
    mode_command,
)
from ezexplain.presentation.handlers.language import (
    language_callback,
    language_command,
)
from ezexplain.presentation.handlers.error_handler import global_error_handler

__all__: list[str] = [
    "answer_callback",
    "bookmark_callback",
    "compare_command",
    "compare_level_callback",
    "feedback_callback",
    "feedback_command",
    "global_error_handler",
    "handle_action_callback",
    "handle_demo_callback",
    "handle_demo_topic",
    "handle_group_message",
    "handle_level_choice",
    "handle_related_topic",
    "handle_topic",
    "handle_voice",
    "handle_voice_fallback",
    "help_command",
    "history_command",
    "inline_chosen",
    "inline_query",
    "language_callback",
    "language_command",
    "library_command",
    "library_page_callback",
    "mode_command",
    "quiz_command",
    "start_command",
    "stats_command",
]
