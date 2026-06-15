"""
Port interfaces for the domain layer.

These abstract base classes define the contract that infrastructure adapters
must implement.  The domain layer depends *on* these ports; concrete
implementations live outside the domain.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from uuid import UUID

from .entities import Bookmark, Explanation, Feedback, Quiz, ReviewSchedule, User


class UserRepository(ABC):
    """Persistence port for User entities."""

    @abstractmethod
    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        """Look up a user by their Telegram user ID."""

    @abstractmethod
    async def create(self, user: User) -> User:
        """Persist a new user and return it with any generated fields."""

    @abstractmethod
    async def update(self, user: User) -> User:
        """Persist changes to an existing user."""

    @abstractmethod
    async def update_last_active(self, telegram_id: int) -> None:
        """Touch the ``last_active`` timestamp for the given user."""

    @abstractmethod
    async def increment_queries(self, telegram_id: int) -> None:
        """Atomically increment the user's lifetime query counter."""

    @abstractmethod
    async def get_top_active(self, limit: int = 10) -> list[User]:
        """Return the most active users, ordered by total_queries descending."""


class ExplanationRepository(ABC):
    """Persistence port for Explanation entities."""

    @abstractmethod
    async def save(self, explanation: Explanation) -> Explanation:
        """Persist a new explanation or overwrite an existing one."""

    @abstractmethod
    async def get_by_id(self, id: UUID) -> Explanation | None:
        """Retrieve an explanation by its unique ID."""

    @abstractmethod
    async def get_by_user(
        self, user_id: UUID, limit: int, offset: int
    ) -> list[Explanation]:
        """Retrieve paginated explanations for a given user."""

    @abstractmethod
    async def search_by_topic(
        self, user_id: UUID, query: str
    ) -> list[Explanation]:
        """Search a user's explanations by topic text (case-insensitive LIKE)."""

    @abstractmethod
    async def count_by_user(self, user_id: UUID) -> int:
        """Return the total number of explanations a user has."""


class LibraryRepository(ABC):
    """Persistence port for user bookmarks (the "library")."""

    @abstractmethod
    async def add_bookmark(self, bookmark: Bookmark) -> Bookmark:
        """Save a new bookmark."""

    @abstractmethod
    async def remove_bookmark(self, user_id: UUID, explanation_id: UUID) -> None:
        """Delete a bookmark by user and explanation."""

    @abstractmethod
    async def get_user_bookmarks(
        self, user_id: UUID, page: int, per_page: int
    ) -> list[Bookmark]:
        """Return a paginated list of bookmarks for a user."""

    @abstractmethod
    async def search_bookmarks(
        self, user_id: UUID, tag: str
    ) -> list[Bookmark]:
        """Return all of a user's bookmarks that carry the given tag."""

    @abstractmethod
    async def count_bookmarks(self, user_id: UUID) -> int:
        """Return the total number of bookmarks a user has."""


class QuizRepository(ABC):
    """Persistence port for Quiz entities."""

    @abstractmethod
    async def save(self, quiz: Quiz) -> Quiz:
        """Persist a new quiz or overwrite an existing one."""

    @abstractmethod
    async def get_by_id(self, id: UUID) -> Quiz | None:
        """Retrieve a quiz by its unique ID."""

    @abstractmethod
    async def get_by_explanation(self, explanation_id: UUID) -> list[Quiz]:
        """Retrieve all quizzes associated with a given explanation."""

    @abstractmethod
    async def get_user_stats(self, user_id: UUID) -> dict:
        """Return aggregate quiz statistics for a user."""


class ReviewRepository(ABC):
    """Persistence port for spaced-repetition ReviewSchedule entities."""

    @abstractmethod
    async def save(self, schedule: ReviewSchedule) -> ReviewSchedule:
        """Persist a new review schedule entry."""

    @abstractmethod
    async def get_by_id(self, id: UUID) -> ReviewSchedule | None:
        """Retrieve a review schedule by its unique ID."""

    @abstractmethod
    async def get_by_user_and_explanation(
        self, user_id: UUID, explanation_id: UUID
    ) -> ReviewSchedule | None:
        """Retrieve a review schedule for a specific user and explanation."""

    @abstractmethod
    async def get_due(self, user_id: UUID) -> list[ReviewSchedule]:
        """Return all review schedules that are due for the given user."""

    @abstractmethod
    async def update(self, schedule: ReviewSchedule) -> ReviewSchedule:
        """Persist changes to an existing review schedule entry."""


class FeedbackRepository(ABC):
    """Persistence port for Feedback entities."""

    @abstractmethod
    async def save(self, feedback: Feedback) -> Feedback:
        """Persist a new feedback entry."""

    @abstractmethod
    async def get_by_explanation(self, explanation_id: UUID) -> list[Feedback]:
        """Retrieve all feedback entries for a given explanation."""

    @abstractmethod
    async def get_by_user(self, user_id: UUID) -> list[Feedback]:
        """Retrieve all feedback entries submitted by a given user."""

    @abstractmethod
    async def get_average_score(self, explanation_id: UUID) -> float | None:
        """Return the average feedback score for an explanation, or None if none."""

    @abstractmethod
    async def count_by_user(self, user_id: UUID) -> int:
        """Return the total number of feedback entries a user has submitted."""


class CacheService(ABC):
    """Port for a generic key-value cache (e.g. Redis, in-memory)."""

    @abstractmethod
    async def get(self, key: str) -> str | None:
        """Retrieve a value from the cache."""

    @abstractmethod
    async def set(self, key: str, value: str, ttl: int) -> None:
        """Store a value in the cache with a time-to-live in seconds."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Remove a key from the cache."""


class LlmService(ABC):
    """Port for interacting with a Large Language Model."""

    @abstractmethod
    async def chat(
        self,
        messages: list[dict],
        temperature: float,
        max_tokens: int,
    ) -> str:
        """Send a chat completion request to the LLM and return the response text."""

    @abstractmethod
    async def transcribe(self, audio_data: bytes) -> str:
        """Transcribe audio bytes into text using the LLM's audio capabilities."""
