"""
Domain-specific exception classes.

Each error represents a well-known failure scenario in the domain layer,
allowing upstream handlers to catch and respond appropriately.
"""


class DomainError(Exception):
    """Base exception for all domain-level errors."""

    pass


class TopicUnclearError(DomainError):
    """Raised when the user's topic is too vague or ambiguous to process."""

    pass


class InvalidLevelError(DomainError):
    """Raised when an unsupported or unrecognized difficulty level is supplied."""

    pass


class TopicTooLongError(DomainError):
    """Raised when the requested topic exceeds the maximum allowed length."""

    pass


class UserNotFoundError(DomainError):
    """Raised when a user lookup (by telegram_id or user_id) yields no result."""

    pass
