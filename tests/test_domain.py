"""Tests for the domain layer — entities, value objects, errors."""

import uuid
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from ezexplain.domain.entities import (
    User,
    Explanation,
    Topic,
    Quiz,
    QuizQuestion,
    Bookmark,
    ReviewSchedule,
    Feedback,
    Achievement,
    ACHIEVEMENTS,
)
from ezexplain.domain.value_objects import DifficultyLevel, Language, LearningStyle
from ezexplain.domain.errors import (
    DomainError,
    TopicUnclearError,
    InvalidLevelError,
    TopicTooLongError,
    UserNotFoundError,
)


# ── Value Objects ──────────────────────────────────────────────────────


class TestDifficultyLevel:
    def test_from_str_valid(self):
        assert DifficultyLevel.from_str("eli5") == DifficultyLevel.ELI5
        assert DifficultyLevel.from_str("eli10") == DifficultyLevel.ELI10
        assert DifficultyLevel.from_str("high_school") == DifficultyLevel.HIGH_SCHOOL
        assert DifficultyLevel.from_str("university") == DifficultyLevel.UNIVERSITY
        assert DifficultyLevel.from_str("ELI5") == DifficultyLevel.ELI5
        assert DifficultyLevel.from_str("High_School") == DifficultyLevel.HIGH_SCHOOL

    def test_from_str_invalid_raises(self):
        with pytest.raises(ValueError, match="Unknown difficulty level"):
            DifficultyLevel.from_str("invalid")

    def test_icon(self):
        assert DifficultyLevel.ELI5.icon()
        assert DifficultyLevel.ELI10.icon()
        assert DifficultyLevel.HIGH_SCHOOL.icon()
        assert DifficultyLevel.UNIVERSITY.icon()

    def test_label(self):
        assert "Explain" in DifficultyLevel.ELI5.label()
        assert "High School" == DifficultyLevel.HIGH_SCHOOL.label()
        assert "University" == DifficultyLevel.UNIVERSITY.label()


class TestLanguage:
    def test_from_telegram_code(self):
        assert Language.from_telegram_code("en") == Language.EN
        assert Language.from_telegram_code("ru") == Language.RU
        assert Language.from_telegram_code("uz") == Language.UZ
        assert Language.from_telegram_code("es") == Language.ES

    def test_unknown_code_falls_back_to_en(self):
        assert Language.from_telegram_code("fr") == Language.EN
        assert Language.from_telegram_code("de") == Language.EN
        assert Language.from_telegram_code("") == Language.EN

    def test_case_insensitive(self):
        assert Language.from_telegram_code("RU") == Language.RU
        assert Language.from_telegram_code("UZ") == Language.UZ


# ── Entities ───────────────────────────────────────────────────────────


class TestUserEntity:
    def test_minimal_creation(self):
        user = User(telegram_id=12345)
        assert user.telegram_id == 12345
        assert user.total_queries == 0
        assert user.streak == 0
        assert user.language == Language.EN
        assert user.achievements == []
        assert isinstance(user.id, uuid.UUID)
        assert isinstance(user.created_at, datetime)

    def test_full_creation(self):
        now = datetime.now(timezone.utc)
        uid = uuid.uuid4()
        user = User(
            id=uid,
            telegram_id=99999,
            username="test_user",
            first_name="Test",
            language=Language.RU,
            level_pref=DifficultyLevel.UNIVERSITY,
            created_at=now,
            last_active=now,
            streak=5,
            total_queries=42,
            achievements=["curious_mind"],
            bookmarks_count=3,
        )
        assert user.id == uid
        assert user.username == "test_user"
        assert user.level_pref == DifficultyLevel.UNIVERSITY
        assert user.total_queries == 42

    def test_telegram_id_required(self):
        with pytest.raises(ValidationError):
            User()


class TestExplanationEntity:
    def test_minimal_creation(self):
        user_id = uuid.uuid4()
        expl = Explanation(
            user_id=user_id,
            topic="gravity",
            level=DifficultyLevel.ELI5,
            content="Gravity pulls things down.",
        )
        assert expl.topic == "gravity"
        assert expl.level == DifficultyLevel.ELI5
        assert expl.core_idea == ""
        assert expl.related_topics == []
        assert isinstance(expl.id, uuid.UUID)

    def test_full_creation(self):
        expl = Explanation(
            user_id=uuid.uuid4(),
            topic="photosynthesis",
            topic_language="en",
            level=DifficultyLevel.ELI10,
            content="Plants use sunlight to make food.",
            core_idea="Plants are solar-powered chefs",
            key_takeaway="Sunlight + water + air = plant food",
            analogy="Like a kitchen that runs on sunshine",
            related_topics=["Sunlight", "Chlorophyll"],
            latency_ms=450,
            tokens_used=120,
        )
        assert expl.analogy == "Like a kitchen that runs on sunshine"
        assert "Sunlight" in expl.related_topics

    def test_level_and_topic_required(self):
        with pytest.raises(ValidationError):
            Explanation(user_id=uuid.uuid4(), content="test")


class TestQuizQuestion:
    def test_valid_question(self):
        q = QuizQuestion(
            question="What color is the sky?",
            options=["Blue", "Red", "Green", "Yellow"],
            correct_index=0,
            explanation="The sky appears blue due to Rayleigh scattering.",
        )
        assert q.correct_index == 0
        assert len(q.options) == 4

    def test_less_than_4_options_fails(self):
        with pytest.raises(ValidationError):
            QuizQuestion(
                question="Test?",
                options=["A", "B", "C"],
                correct_index=0,
                explanation="Nope.",
            )

    def test_invalid_correct_index_fails(self):
        with pytest.raises(ValidationError):
            QuizQuestion(
                question="Test?",
                options=["A", "B", "C", "D"],
                correct_index=5,
                explanation="Nope.",
            )


class TestFeedbackEntity:
    def test_valid_feedback(self):
        fb = Feedback(
            explanation_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            score=4,
        )
        assert fb.score == 4

    def test_score_too_low_fails(self):
        with pytest.raises(ValidationError):
            Feedback(
                explanation_id=uuid.uuid4(),
                user_id=uuid.uuid4(),
                score=0,
            )

    def test_score_too_high_fails(self):
        with pytest.raises(ValidationError):
            Feedback(
                explanation_id=uuid.uuid4(),
                user_id=uuid.uuid4(),
                score=6,
            )


class TestAchievements:
    def test_all_achievements_defined(self):
        assert "curious_mind" in ACHIEVEMENTS
        assert "streak_7" in ACHIEVEMENTS
        assert "perfect_score" in ACHIEVEMENTS
        assert "scholar" in ACHIEVEMENTS
        assert "explorer" in ACHIEVEMENTS
        assert "deep_diver" in ACHIEVEMENTS
        assert "teacher" in ACHIEVEMENTS

    def test_each_achievement_has_name_and_icon(self):
        for key, (name, desc, icon) in ACHIEVEMENTS.items():
            assert isinstance(name, str) and len(name) > 0
            assert isinstance(desc, str) and len(desc) > 0
            assert isinstance(icon, str) and len(icon) > 0


# ── Errors ─────────────────────────────────────────────────────────────


class TestDomainErrors:
    def test_error_hierarchy(self):
        assert issubclass(TopicUnclearError, DomainError)
        assert issubclass(InvalidLevelError, DomainError)
        assert issubclass(TopicTooLongError, DomainError)
        assert issubclass(UserNotFoundError, DomainError)

    def test_error_message(self):
        err = TopicUnclearError("I don't know what that is")
        assert str(err) == "I don't know what that is"
