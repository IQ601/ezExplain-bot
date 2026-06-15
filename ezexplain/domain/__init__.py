"""
Domain layer for EzExplain.

Exports all domain entities, value objects, errors, and port interfaces
so that higher-level layers can import from a single location::

    from ezexplain.domain import User, Explanation, DifficultyLevel, ...
"""

from .entities import (
    ACHIEVEMENTS,
    Achievement,
    Bookmark,
    Explanation,
    Feedback,
    Quiz,
    QuizQuestion,
    ReviewSchedule,
    Topic,
    User,
)
from .errors import (
    DomainError,
    InvalidLevelError,
    TopicTooLongError,
    TopicUnclearError,
    UserNotFoundError,
)
from .ports import (
    CacheService,
    ExplanationRepository,
    FeedbackRepository,
    LibraryRepository,
    LlmService,
    QuizRepository,
    ReviewRepository,
    UserRepository,
)
from .value_objects import (
    DifficultyLevel,
    Language,
    LearningStyle,
)

__all__ = [
    # entities
    "Topic",
    "User",
    "Explanation",
    "QuizQuestion",
    "Quiz",
    "Feedback",
    "Bookmark",
    "ReviewSchedule",
    "Achievement",
    "ACHIEVEMENTS",
    # errors
    "DomainError",
    "TopicUnclearError",
    "InvalidLevelError",
    "TopicTooLongError",
    "UserNotFoundError",
    # value objects
    "DifficultyLevel",
    "Language",
    "LearningStyle",
    # ports
    "UserRepository",
    "ExplanationRepository",
    "LibraryRepository",
    "QuizRepository",
    "ReviewRepository",
    "FeedbackRepository",
    "CacheService",
    "LlmService",
]
