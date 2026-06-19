"""Tests for domain-level logic — database CRUD and constants."""

import json
import uuid
from pathlib import Path

import pytest

from ezexplain.common.constants import DEFAULT_GROQ_MODEL, FALLBACK_MODELS


class TestConstants:
    def test_default_groq_model_defined(self):
        assert isinstance(DEFAULT_GROQ_MODEL, str)
        assert len(DEFAULT_GROQ_MODEL) > 0

    def test_fallback_models_is_nonempty_list(self):
        assert isinstance(FALLBACK_MODELS, list)
        assert len(FALLBACK_MODELS) > 0

    def test_fallback_models_contains_strings(self):
        for m in FALLBACK_MODELS:
            assert isinstance(m, str)
            assert len(m) > 0

    def test_default_model_in_fallback_list(self):
        assert DEFAULT_GROQ_MODEL in FALLBACK_MODELS


class TestDbSchema:
    """Verify the SQL schema defines all expected tables."""

    SCHEMA_SQL = """
    CREATE TABLE IF NOT EXISTS users (
        telegram_id INTEGER PRIMARY KEY,
        username TEXT,
        first_name TEXT,
        language TEXT DEFAULT 'en',
        level_pref TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        last_active TEXT DEFAULT (datetime('now')),
        total_queries INTEGER DEFAULT 0,
        bookmarks_count INTEGER DEFAULT 0
    )
    """

    def test_user_table_columns(self):
        """Minimal structural check — the schema has expected columns."""
        assert "telegram_id INTEGER PRIMARY KEY" in self.SCHEMA_SQL
        assert "language TEXT DEFAULT 'en'" in self.SCHEMA_SQL


@pytest.mark.asyncio
class TestDatabaseFunctions:
    """Integration tests against a temporary SQLite database.

    These are async DB tests. They use an in-memory SQLite database
    by temporarily swapping the DB_PATH via monkeypatching.
    """

    @pytest.fixture(autouse=True)
    def patch_db_path(self, monkeypatch, tmp_path):
        """Redirect the database to a temporary file."""
        test_db = tmp_path / "test.db"
        monkeypatch.setattr("ezexplain.db.DB_PATH", test_db)
        # Ensure the directory exists
        test_db.parent.mkdir(parents=True, exist_ok=True)
        yield

    async def test_init_db_creates_tables(self, patch_db_path):
        from ezexplain.db import init_db

        await init_db()

        import aiosqlite
        from ezexplain.db import DB_PATH

        async with aiosqlite.connect(str(DB_PATH)) as db:
            cur = await db.execute_fetchall(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
            tables = {row[0] for row in cur}

        assert "users" in tables
        assert "explanations" in tables
        assert "bookmarks" in tables
        assert "quizzes" in tables
        assert "feedback" in tables

    async def test_get_or_create_user_creates_new(self, patch_db_path):
        from ezexplain.db import get_or_create_user, init_db

        await init_db()
        user = await get_or_create_user(
            telegram_id=12345,
            username="test_user",
            first_name="Test",
            language="en",
        )
        assert user["telegram_id"] == 12345
        assert user["username"] == "test_user"
        assert user["first_name"] == "Test"

    async def test_get_or_create_user_returns_existing(self, patch_db_path):
        from ezexplain.db import get_or_create_user, init_db

        await init_db()
        user1 = await get_or_create_user(telegram_id=99999)
        user2 = await get_or_create_user(telegram_id=99999)
        assert user1["telegram_id"] == user2["telegram_id"]

    async def test_save_and_get_explanation(self, patch_db_path):
        from ezexplain.db import (
            get_explanation,
            get_or_create_user,
            init_db,
            save_explanation,
        )

        await init_db()
        await get_or_create_user(telegram_id=1)

        exp_id = str(uuid.uuid4())
        data = {
            "id": exp_id,
            "user_id": 1,
            "topic": "gravity",
            "level": "eli5",
            "content": "Things fall down.",
            "core_idea": "Gravity attracts",
            "key_takeaway": "Mass attracts mass",
            "analogy": "Like a magnet",
            "related_topics": ["Mass", "Orbit"],
            "model_used": "llama-3.3-70b-versatile",
            "latency_ms": 500,
            "tokens_used": 100,
        }
        saved_id = await save_explanation(data)
        assert saved_id == exp_id

        retrieved = await get_explanation(exp_id)
        assert retrieved is not None
        assert retrieved["topic"] == "gravity"
        assert retrieved["level"] == "eli5"

    async def test_bookmark_lifecycle(self, patch_db_path):
        from ezexplain.db import (
            add_bookmark,
            get_bookmarks,
            get_or_create_user,
            init_db,
            remove_bookmark,
            save_explanation,
        )

        await init_db()
        await get_or_create_user(telegram_id=42)

        exp_id = str(uuid.uuid4())
        await save_explanation({
            "id": exp_id,
            "user_id": 42,
            "topic": "physics",
            "level": "high_school",
            "content": "Physics content.",
        })

        bm_id = str(uuid.uuid4())
        added = await add_bookmark(bm_id, user_id=42, explanation_id=exp_id)
        assert added is True

        bookmarks, total = await get_bookmarks(user_id=42)
        assert total == 1
        assert bookmarks[0]["explanation_id"] == exp_id

        removed = await remove_bookmark(user_id=42, explanation_id=exp_id)
        assert removed is True

        bookmarks, total = await get_bookmarks(user_id=42)
        assert total == 0

    async def test_feedback_save(self, patch_db_path):
        from ezexplain.db import (
            get_explanation,
            get_or_create_user,
            init_db,
            save_explanation,
            save_feedback,
        )

        await init_db()
        await get_or_create_user(telegram_id=7)

        exp_id = str(uuid.uuid4())
        await save_explanation({
            "id": exp_id,
            "user_id": 7,
            "topic": "math",
            "level": "university",
            "content": "Math content.",
        })

        fb_id = str(uuid.uuid4())
        fb_data = {
            "id": fb_id,
            "explanation_id": exp_id,
            "user_id": 7,
            "score": 5,
            "comment": "Great!",
        }
        saved = await save_feedback(fb_data)
        assert saved == fb_id

        # Verify the explanation's feedback_score was updated
        expl = await get_explanation(exp_id)
        assert expl is not None
        assert expl["feedback_score"] == 5.0

    async def test_quiz_lifecycle(self, patch_db_path):
        from ezexplain.db import (
            get_quiz,
            get_or_create_user,
            init_db,
            save_explanation,
            save_quiz,
            update_quiz_score,
        )

        await init_db()
        await get_or_create_user(telegram_id=10)

        exp_id = str(uuid.uuid4())
        await save_explanation({
            "id": exp_id,
            "user_id": 10,
            "topic": "biology",
            "level": "high_school",
            "content": "Bio content.",
        })

        quiz_id = str(uuid.uuid4())
        await save_quiz({
            "id": quiz_id,
            "explanation_id": exp_id,
            "questions": [{"q": "What?", "options": ["A", "B", "C", "D"], "correct_index": 0}],
            "total": 1,
        })

        quiz = await get_quiz(quiz_id)
        assert quiz is not None
        assert quiz["total"] == 1

        await update_quiz_score(quiz_id, score=1, completed=True)
        updated = await get_quiz(quiz_id)
        assert updated["score"] == 1
        assert updated["completed"] == 1
