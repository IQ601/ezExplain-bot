"""
Value objects for the domain layer.

These are immutable, self-validating types that carry domain semantics
rather than raw primitives.
"""

from __future__ import annotations

from enum import StrEnum


class DifficultyLevel(StrEnum):
    """Difficulty levels for explanations, ranging from beginner to advanced."""

    ELI5 = "eli5"
    ELI10 = "eli10"
    HIGH_SCHOOL = "high_school"
    UNIVERSITY = "university"

    @classmethod
    def from_str(cls, s: str) -> DifficultyLevel:
        """Parse a case-insensitive string into a DifficultyLevel.

        Args:
            s: The string to parse (e.g. ``"ELI5"``, ``"eli5"``, ``"High_School"``).

        Returns:
            The matching DifficultyLevel member.

        Raises:
            ValueError: If the string does not match any known level.
        """
        normalized = s.lower().replace("-", "_").replace(" ", "_")
        for member in cls:
            if member.value == normalized:
                return member
        raise ValueError(
            f"Unknown difficulty level: {s!r}. "
            f"Valid options: {', '.join(m.value for m in cls)}"
        )

    def icon(self) -> str:
        """Return an emoji that visually represents this difficulty level."""
        mapping: dict[DifficultyLevel, str] = {
            DifficultyLevel.ELI5: "\U0001f476",  # baby
            DifficultyLevel.ELI10: "\U0001f9d2",  # child
            DifficultyLevel.HIGH_SCHOOL: "\U0001f4da",  # books
            DifficultyLevel.UNIVERSITY: "\U0001f393",  # graduation cap
        }
        return mapping[self]

    def label(self) -> str:
        """Return a human-readable display name for this difficulty level."""
        mapping: dict[DifficultyLevel, str] = {
            DifficultyLevel.ELI5: "Explain Like I’m 5",
            DifficultyLevel.ELI10: "Explain Like I’m 10",
            DifficultyLevel.HIGH_SCHOOL: "High School",
            DifficultyLevel.UNIVERSITY: "University",
        }
        return mapping[self]


class Language(StrEnum):
    """Supported interface languages for explanations and bot interactions."""

    EN = "en"
    RU = "ru"
    UZ = "uz"
    ES = "es"

    @classmethod
    def from_telegram_code(cls, code: str) -> Language:
        """Map a Telegram language code to the closest supported Language.

        Telegram sends two-letter ISO 639-1 codes.  This method converts them
        into the supported set, defaulting to English for unknown codes.

        Args:
            code: A two-letter ISO 639-1 language code as returned by
                  ``telegram.User.language_code``.

        Returns:
            The mapped Language.
        """
        normalized = code.strip().lower()[:2]
        mapping: dict[str, Language] = {
            "en": Language.EN,
            "ru": Language.RU,
            "uz": Language.UZ,
            "es": Language.ES,
        }
        return mapping.get(normalized, Language.EN)


class LearningStyle(StrEnum):
    """Preferred learning / explanation style for a user."""

    VISUAL = "visual"
    TEXTUAL = "textual"
    ANALOGY = "analogy"
    DEEP = "deep"
