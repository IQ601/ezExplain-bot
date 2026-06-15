"""
Domain entities — rich Pydantic v2 models representing core business objects.

Each class is an aggregate root or value object that enforces its own
invariants via Pydantic field validators and types.
"""

from __future__ import annotations

from datetime import datetime
from typing import ClassVar
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

from .value_objects import DifficultyLevel, Language

# ---------------------------------------------------------------------------
# Topic
# ---------------------------------------------------------------------------


class Topic(BaseModel):
    """A subject or concept that a user can request an explanation for.

    Attributes:
        id: Unique identifier for the topic.
        name: Primary name of the topic.
        aliases: Alternative names or spellings for the topic.
        category: Optional category the topic belongs to (e.g. ``"science"``).
        popularity: Aggregate count of how often this topic has been requested.
    """

    id: UUID = Field(default_factory=uuid4)
    name: str
    aliases: list[str] = []
    category: str | None = None
    popularity: int = 0


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------


class User(BaseModel):
    """A Telegram user of the EzExplain bot.

    Attributes:
        id: Unique identifier for the user.
        telegram_id: Telegram user ID (unique per the platform).
        username: Telegram @username, if set.
        first_name: Telegram first name, if set.
        language: Preferred interface language.
        level_pref: Default difficulty level for explanations, if configured.
        created_at: When the user first interacted with the bot.
        last_active: When the user last sent a message.
        streak: Consecutive days of activity.
        total_queries: Lifetime count of explanation requests.
        achievements: Keys of achievements the user has earned.
        bookmarks_count: Cached count of saved bookmarks.
    """

    id: UUID = Field(default_factory=uuid4)
    telegram_id: int = Field(unique=True)
    username: str | None = None
    first_name: str | None = None
    language: Language = Language.EN
    level_pref: DifficultyLevel | None = None
    created_at: datetime = Field(default_factory=datetime.now)
    last_active: datetime = Field(default_factory=datetime.now)
    streak: int = 0
    total_queries: int = 0
    achievements: list[str] = []
    bookmarks_count: int = 0


# ---------------------------------------------------------------------------
# Explanation
# ---------------------------------------------------------------------------


class Explanation(BaseModel):
    """A generated explanation for a user's topic at a chosen difficulty level.

    Attributes:
        id: Unique identifier for the explanation.
        user_id: The user who requested it.
        topic: The original topic text.
        topic_language: ISO 639-1 code of the topic (default ``"en"``).
        level: Difficulty level at which the explanation was generated.
        content: The full explanation body text.
        core_idea: A one-sentence summary of the core idea.
        key_takeaway: The single most important thing to remember.
        analogy: An optional analogy used in the explanation.
        related_topics: List of related topic names suggested by the LLM.
        groq_model: The Groq model identifier used for generation.
        latency_ms: Time taken for the LLM call in milliseconds.
        tokens_used: Total tokens consumed for the generation.
        prompt_template_version: Version string of the prompt template used.
        feedback_score: Optional user rating (1-5), set after feedback is given.
        created_at: When the explanation was generated.
    """

    id: UUID = Field(default_factory=uuid4)
    user_id: UUID
    topic: str
    topic_language: str = "en"
    level: DifficultyLevel
    content: str
    core_idea: str = ""
    key_takeaway: str = ""
    analogy: str | None = None
    related_topics: list[str] = []
    groq_model: str = ""
    latency_ms: int = 0
    tokens_used: int = 0
    prompt_template_version: str = "1.0"
    feedback_score: float | None = None
    created_at: datetime = Field(default_factory=datetime.now)


# ---------------------------------------------------------------------------
# QuizQuestion
# ---------------------------------------------------------------------------


class QuizQuestion(BaseModel):
    """A single multiple-choice question embedded inside a Quiz.

    Attributes:
        id: Unique identifier for the question.
        question: The question text.
        options: Exactly four answer choices.
        correct_index: The zero-based index of the correct option (0-3).
        explanation: A brief explanation of why the answer is correct.
    """

    id: UUID = Field(default_factory=uuid4)
    question: str
    options: list[str]
    correct_index: int
    explanation: str

    @field_validator("options")
    @classmethod
    def _validate_options_count(cls, v: list[str]) -> list[str]:
        """Ensure exactly four answer options are provided."""
        if len(v) != 4:
            raise ValueError(
                f"A QuizQuestion must have exactly 4 options, got {len(v)}."
            )
        return v

    @field_validator("correct_index")
    @classmethod
    def _validate_correct_index(cls, v: int) -> int:
        """Ensure the correct answer index is between 0 and 3 inclusive."""
        if not (0 <= v <= 3):
            raise ValueError(
                f"correct_index must be between 0 and 3, got {v}."
            )
        return v


# ---------------------------------------------------------------------------
# Quiz
# ---------------------------------------------------------------------------


class Quiz(BaseModel):
    """A collection of quiz questions tied to a specific explanation.

    Attributes:
        id: Unique identifier for the quiz.
        explanation_id: The explanation this quiz belongs to.
        questions: The list of quiz questions.
        score: Number of correctly answered questions.
        total: Total number of questions in the quiz.
        completed: Whether the user has finished this quiz.
        created_at: When the quiz was created.
    """

    id: UUID = Field(default_factory=uuid4)
    explanation_id: UUID
    questions: list[QuizQuestion]
    score: int = 0
    total: int = 0
    completed: bool = False
    created_at: datetime = Field(default_factory=datetime.now)


# ---------------------------------------------------------------------------
# Feedback
# ---------------------------------------------------------------------------


class Feedback(BaseModel):
    """User feedback / rating for a single explanation.

    Attributes:
        id: Unique identifier for the feedback record.
        explanation_id: The explanation being rated.
        user_id: The user who submitted the rating.
        score: Rating score from 1 to 5 inclusive.
        comment: Optional free-text comment.
        created_at: When the feedback was submitted.
    """

    id: UUID = Field(default_factory=uuid4)
    explanation_id: UUID
    user_id: UUID
    score: int
    comment: str | None = None
    created_at: datetime = Field(default_factory=datetime.now)

    @field_validator("score")
    @classmethod
    def _validate_score_range(cls, v: int) -> int:
        """Ensure the feedback score is between 1 and 5 inclusive."""
        if not (1 <= v <= 5):
            raise ValueError(
                f"Feedback score must be between 1 and 5, got {v}."
            )
        return v


# ---------------------------------------------------------------------------
# Bookmark
# ---------------------------------------------------------------------------


class Bookmark(BaseModel):
    """A saved explanation in a user's personal library.

    Attributes:
        id: Unique identifier for the bookmark.
        user_id: The user who saved the explanation.
        explanation_id: The saved explanation.
        tags: Optional list of user-defined tags for organisation.
        notes: Optional personal notes about the saved explanation.
        created_at: When the bookmark was created.
    """

    id: UUID = Field(default_factory=uuid4)
    user_id: UUID
    explanation_id: UUID
    tags: list[str] = []
    notes: str | None = None
    created_at: datetime = Field(default_factory=datetime.now)


# ---------------------------------------------------------------------------
# ReviewSchedule
# ---------------------------------------------------------------------------


class ReviewSchedule(BaseModel):
    """Spaced-repetition schedule for a saved explanation.

    Implements a simplified SM-2 algorithm state for scheduling reviews.

    Attributes:
        id: Unique identifier for the schedule entry.
        user_id: The user who owns the schedule.
        explanation_id: The explanation to be reviewed.
        interval: Current interval in days until the next review.
        ease_factor: The ease multiplier used by the SM-2 algorithm.
        next_review: The scheduled date of the next review.
        repetitions: How many times this item has been successfully reviewed.
    """

    id: UUID = Field(default_factory=uuid4)
    user_id: UUID
    explanation_id: UUID
    interval: int = 1
    ease_factor: float = 2.5
    next_review: datetime
    repetitions: int = 0


# ---------------------------------------------------------------------------
# Achievement
# ---------------------------------------------------------------------------


class Achievement(BaseModel):
    """A single achievement definition with optional unlock timestamp.

    Attributes:
        key: Machine-readable identifier for the achievement.
        name: Human-readable short name.
        description: What the user did to earn this achievement.
        icon: Emoji icon representing the achievement.
        unlocked_at: When the user unlocked it, or ``None`` if not yet earned.
    """

    key: str
    name: str
    description: str
    icon: str
    unlocked_at: datetime | None = None


# ---------------------------------------------------------------------------
# Achievement definitions
# ---------------------------------------------------------------------------

ACHIEVEMENTS: dict[str, tuple[str, str, str]] = {
    "curious_mind": ("Curious Mind", "First 10 explanations", "\U0001f9e0"),
    "streak_7": ("Hot Streak", "7 days in a row", "\U0001f525"),
    "perfect_score": ("Perfect Score", "10/10 on any quiz", "\U0001f3af"),
    "scholar": ("Scholar", "50 saved explanations", "\U0001f4da"),
    "explorer": ("Explorer", "Topics from 5+ categories", "\U0001f5c2️"),
    "deep_diver": ("Deep Diver", "University-level on a hard topic", "\U0001f9ea"),
    "teacher": ("Teacher", "Shared 5 explanations in groups", "\U0001f91d"),
}
"""Mapping of achievement keys to ``(name, description, icon)`` tuples.

Each entry can be used to quickly create an :class:`Achievement` instance::

    key, (name, desc, icon) = next(iter(ACHIEVEMENTS.items()))
    ach = Achievement(key=key, name=name, description=desc, icon=icon)
"""
