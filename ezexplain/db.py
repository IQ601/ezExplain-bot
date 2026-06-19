"""
Database module — raw aiosqlite, no ORM.

Simpler and more explicit than SQLAlchemy. All queries are parameterised.
Every public function creates its own connection (fast with SQLite WAL mode).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import aiosqlite
import structlog

logger = structlog.get_logger(__name__)

DB_PATH = Path("data") / "ezexplain.db"

# ── Schema ──────────────────────────────────────────────────────────────────

_SCHEMA: list[str] = [
    """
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
    """,
    """
    CREATE TABLE IF NOT EXISTS explanations (
        id TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        topic TEXT NOT NULL,
        topic_language TEXT DEFAULT 'en',
        level TEXT NOT NULL,
        content TEXT NOT NULL,
        core_idea TEXT,
        key_takeaway TEXT,
        analogy TEXT,
        related_topics TEXT DEFAULT '[]',
        model_used TEXT,
        latency_ms INTEGER,
        tokens_used INTEGER,
        feedback_score REAL,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (user_id) REFERENCES users(telegram_id)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_explanations_user
        ON explanations(user_id)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_explanations_created
        ON explanations(created_at)
    """,
    """
    CREATE TABLE IF NOT EXISTS bookmarks (
        id TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        explanation_id TEXT NOT NULL,
        tags TEXT DEFAULT '[]',
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (user_id) REFERENCES users(telegram_id),
        FOREIGN KEY (explanation_id) REFERENCES explanations(id),
        UNIQUE(user_id, explanation_id)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_bookmarks_user
        ON bookmarks(user_id)
    """,
    """
    CREATE TABLE IF NOT EXISTS quizzes (
        id TEXT PRIMARY KEY,
        explanation_id TEXT NOT NULL,
        questions TEXT NOT NULL,
        score INTEGER DEFAULT 0,
        total INTEGER DEFAULT 0,
        completed INTEGER DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (explanation_id) REFERENCES explanations(id)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_quizzes_expl
        ON quizzes(explanation_id)
    """,
    """
    CREATE TABLE IF NOT EXISTS feedback (
        id TEXT PRIMARY KEY,
        explanation_id TEXT NOT NULL,
        user_id INTEGER NOT NULL,
        score INTEGER NOT NULL,
        comment TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (explanation_id) REFERENCES explanations(id),
        FOREIGN KEY (user_id) REFERENCES users(telegram_id)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_feedback_expl
        ON feedback(explanation_id)
    """,
]


# ── Lifecycle ───────────────────────────────────────────────────────────────


async def init_db() -> None:
    """Create all tables and indexes if they do not exist.

    If the database has the old SQLAlchemy-based schema (detected by the
    presence of the ``review_schedules`` table), all tables are dropped
    first so the new simpler schema can be created fresh.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(DB_PATH)) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA foreign_keys=ON")

        # Check for old schema — `review_schedules` only existed in the old ORM
        cur = await db.execute_fetchall(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='review_schedules'"
        )
        if cur:
            logger.warning("old_schema_detected_dropping_and_recreating_tables")
            tables = [
                "feedback", "review_schedules", "quizzes",
                "bookmarks", "explanations", "users",
            ]
            for t in tables:
                await db.execute(f"DROP TABLE IF EXISTS {t}")
            await db.commit()

        for stmt in _SCHEMA:
            await db.execute(stmt)
        await db.commit()
    logger.info("database_initialised", path=str(DB_PATH))


async def close_db() -> None:
    """No-op with raw aiosqlite — connections are short-lived."""
    logger.info("database_closed")


# ── Helpers ─────────────────────────────────────────────────────────────────


def _row_as_dict(row: aiosqlite.Row | None) -> dict[str, Any] | None:
    """Convert a row to a plain dict, decoding JSON columns."""
    if row is None:
        return None
    d: dict[str, Any] = dict(row)
    for col in ("related_topics", "tags", "questions"):
        if col in d and isinstance(d[col], str):
            try:
                d[col] = json.loads(d[col])
            except (json.JSONDecodeError, TypeError):
                pass
    return d


def _dicts(rows: list[aiosqlite.Row]) -> list[dict[str, Any]]:
    """Return all rows as dicts."""
    return [_row_as_dict(r) for r in rows]


# ── Users ───────────────────────────────────────────────────────────────────


async def get_or_create_user(
    telegram_id: int,
    username: str | None = None,
    first_name: str | None = None,
    language: str = "en",
) -> dict[str, Any]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        db.row_factory = aiosqlite.Row
        row = await db.execute_fetchall(
            "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
        )
        if row:
            return _row_as_dict(row[0])

        await db.execute(
            """INSERT INTO users (telegram_id, username, first_name, language)
               VALUES (?, ?, ?, ?)""",
            (telegram_id, username, first_name, language),
        )
        await db.commit()

        row = await db.execute_fetchall(
            "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
        )
        return _row_as_dict(row[0])


async def update_user(telegram_id: int, **kwargs: Any) -> None:
    cols = ", ".join(f"{k} = ?" for k in kwargs)
    vals = list(kwargs.values()) + [telegram_id]
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            f"UPDATE users SET {cols} WHERE telegram_id = ?", vals
        )
        await db.commit()


async def increment_queries(telegram_id: int) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            """UPDATE users
               SET total_queries = total_queries + 1,
                   last_active = datetime('now')
               WHERE telegram_id = ?""",
            (telegram_id,),
        )
        await db.commit()


# ── Explanations ────────────────────────────────────────────────────────────


async def save_explanation(data: dict[str, Any]) -> str:
    """Insert an explanation row. Returns the id."""
    async with aiosqlite.connect(str(DB_PATH)) as db:
        related = json.dumps(data.get("related_topics", []))
        await db.execute(
            """INSERT INTO explanations
               (id, user_id, topic, topic_language, level, content,
                core_idea, key_takeaway, analogy, related_topics,
                model_used, latency_ms, tokens_used)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                data["id"], data["user_id"], data["topic"],
                data.get("topic_language", "en"), data["level"],
                data["content"], data.get("core_idea", ""),
                data.get("key_takeaway", ""), data.get("analogy", ""),
                related, data.get("model_used", ""),
                data.get("latency_ms"), data.get("tokens_used"),
            ),
        )
        await db.commit()
        return data["id"]


async def get_explanation(explanation_id: str) -> dict[str, Any] | None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute_fetchall(
            "SELECT * FROM explanations WHERE id = ?", (explanation_id,)
        )
        return _row_as_dict(cur[0]) if cur else None


async def get_user_explanations(
    user_id: int, limit: int = 10, offset: int = 0
) -> list[dict[str, Any]]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute_fetchall(
            """SELECT * FROM explanations
               WHERE user_id = ?
               ORDER BY created_at DESC
               LIMIT ? OFFSET ?""",
            (user_id, limit, offset),
        )
        return _dicts(cur)


async def count_user_explanations(user_id: int) -> int:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cur = await db.execute_fetchall(
            "SELECT COUNT(*) AS cnt FROM explanations WHERE user_id = ?",
            (user_id,),
        )
        return cur[0][0] if cur else 0


# ── Bookmarks / Library ─────────────────────────────────────────────────────


async def add_bookmark(
    bookmark_id: str, user_id: int, explanation_id: str
) -> bool:
    """Returns True if inserted, False if already existed."""
    async with aiosqlite.connect(str(DB_PATH)) as db:
        try:
            await db.execute(
                "INSERT INTO bookmarks (id, user_id, explanation_id) VALUES (?, ?, ?)",
                (bookmark_id, user_id, explanation_id),
            )
            await db.execute(
                "UPDATE users SET bookmarks_count = bookmarks_count + 1 WHERE telegram_id = ?",
                (user_id,),
            )
            await db.commit()
            return True
        except Exception:
            await db.rollback()
            return False


async def remove_bookmark(user_id: int, explanation_id: str) -> bool:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cur = await db.execute_fetchall(
            "DELETE FROM bookmarks WHERE user_id = ? AND explanation_id = ?",
            (user_id, explanation_id),
        )
        deleted = db.total_changes > 0
        if deleted:
            await db.execute(
                "UPDATE users SET bookmarks_count = MAX(0, bookmarks_count - 1) WHERE telegram_id = ?",
                (user_id,),
            )
        await db.commit()
        return deleted


async def get_bookmarks(
    user_id: int, page: int = 1, per_page: int = 10
) -> tuple[list[dict[str, Any]], int]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        db.row_factory = aiosqlite.Row

        cnt = await db.execute_fetchall(
            "SELECT COUNT(*) AS cnt FROM bookmarks WHERE user_id = ?",
            (user_id,),
        )
        total = cnt[0][0] if cnt else 0

        offset = (page - 1) * per_page
        cur = await db.execute_fetchall(
            """SELECT b.*, e.topic, e.level, e.created_at AS expl_created
               FROM bookmarks b
               JOIN explanations e ON b.explanation_id = e.id
               WHERE b.user_id = ?
               ORDER BY b.created_at DESC
               LIMIT ? OFFSET ?""",
            (user_id, per_page, offset),
        )
        return _dicts(cur), total


async def count_bookmarks(user_id: int) -> int:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cur = await db.execute_fetchall(
            "SELECT COUNT(*) AS cnt FROM bookmarks WHERE user_id = ?",
            (user_id,),
        )
        return cur[0][0] if cur else 0


# ── Quizzes ─────────────────────────────────────────────────────────────────


async def save_quiz(data: dict[str, Any]) -> str:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        questions_json = json.dumps(data["questions"])
        await db.execute(
            """INSERT INTO quizzes
               (id, explanation_id, questions, total)
               VALUES (?, ?, ?, ?)""",
            (data["id"], data["explanation_id"], questions_json, data["total"]),
        )
        await db.commit()
        return data["id"]


async def get_quiz(quiz_id: str) -> dict[str, Any] | None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute_fetchall(
            "SELECT * FROM quizzes WHERE id = ?", (quiz_id,)
        )
        return _row_as_dict(cur[0]) if cur else None


async def update_quiz_score(quiz_id: str, score: int, completed: bool = False) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "UPDATE quizzes SET score = ?, completed = ? WHERE id = ?",
            (score, 1 if completed else 0, quiz_id),
        )
        await db.commit()


# ── Feedback ────────────────────────────────────────────────────────────────


async def save_feedback(data: dict[str, Any]) -> str:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            """INSERT INTO feedback
               (id, explanation_id, user_id, score, comment)
               VALUES (?, ?, ?, ?, ?)""",
            (data["id"], data["explanation_id"], data["user_id"],
             data["score"], data.get("comment")),
        )
        # Update the explanation's average feedback score
        await db.execute(
            """UPDATE explanations SET feedback_score = (
                   SELECT ROUND(AVG(score), 1) FROM feedback
                   WHERE explanation_id = ?
               ) WHERE id = ?""",
            (data["explanation_id"], data["explanation_id"]),
        )
        await db.commit()
        return data["id"]
