"""
SQLAlchemy 2.0 ORM models matching the domain entities.

Uses ``mapped_column()`` declarative syntax throughout.  Each model maps to
a database table and includes relationships, indexes, and foreign keys.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class UserModel(Base):
    """ORM model for the ``users`` table."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        type_=Uuid, primary_key=True, default=uuid.uuid4
    )
    telegram_id: Mapped[int] = mapped_column(
        Integer, unique=True, nullable=False
    )
    username: Mapped[str | None] = mapped_column(
        String(255), nullable=True, default=None
    )
    first_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True, default=None
    )
    language: Mapped[str] = mapped_column(
        String(10), nullable=False, default="en"
    )
    level_pref: Mapped[str | None] = mapped_column(
        String(50), nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now, server_default=func.now()
    )
    last_active: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now, server_default=func.now()
    )
    streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_queries: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    achievements: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list
    )
    bookmarks_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )

    # relationships
    explanations = relationship(
        "ExplanationModel", back_populates="user", lazy="selectin"
    )
    bookmarks = relationship(
        "BookmarkModel", back_populates="user", lazy="selectin"
    )
    reviews = relationship(
        "ReviewScheduleModel", back_populates="user", lazy="selectin"
    )

    __table_args__ = (
        Index("idx_users_telegram_id", "telegram_id"),
    )


class ExplanationModel(Base):
    """ORM model for the ``explanations`` table."""

    __tablename__ = "explanations"

    id: Mapped[uuid.UUID] = mapped_column(
        type_=Uuid, primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        type_=Uuid,
        nullable=False,
    )
    topic: Mapped[str] = mapped_column(String(500), nullable=False)
    topic_language: Mapped[str] = mapped_column(
        String(10), nullable=False, default="en"
    )
    level: Mapped[str] = mapped_column(String(50), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    core_idea: Mapped[str] = mapped_column(Text, nullable=False, default="")
    key_takeaway: Mapped[str] = mapped_column(
        Text, nullable=False, default=""
    )
    analogy: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    related_topics: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list
    )
    groq_model: Mapped[str] = mapped_column(
        String(255), nullable=False, default=""
    )
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_used: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    feedback_score: Mapped[float | None] = mapped_column(
        Float, nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now, server_default=func.now()
    )

    # relationships
    user = relationship("UserModel", back_populates="explanations", lazy="selectin")
    bookmarks = relationship(
        "BookmarkModel", back_populates="explanation", lazy="selectin"
    )
    quizzes = relationship(
        "QuizModel", back_populates="explanation", lazy="selectin"
    )
    reviews = relationship(
        "ReviewScheduleModel", back_populates="explanation", lazy="selectin"
    )
    feedback = relationship(
        "FeedbackModel", back_populates="explanation", lazy="selectin"
    )

    __table_args__ = (
        Index("idx_explanations_user_id", "user_id"),
        Index("idx_explanations_created_at", "created_at"),
        Index("idx_explanations_user_created", "user_id", "created_at"),
    )


class BookmarkModel(Base):
    """ORM model for the ``bookmarks`` table."""

    __tablename__ = "bookmarks"

    id: Mapped[uuid.UUID] = mapped_column(
        type_=Uuid, primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        type_=Uuid,
        nullable=False,
    )
    explanation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("explanations.id", ondelete="CASCADE"),
        type_=Uuid,
        nullable=False,
    )
    tags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now, server_default=func.now()
    )

    # relationships
    user = relationship("UserModel", back_populates="bookmarks", lazy="selectin")
    explanation = relationship(
        "ExplanationModel", back_populates="bookmarks", lazy="selectin"
    )

    __table_args__ = (
        Index("idx_bookmarks_user_id", "user_id"),
        Index("idx_bookmarks_explanation_id", "explanation_id"),
        Index(
            "idx_bookmarks_user_explanation",
            "user_id",
            "explanation_id",
            unique=True,
        ),
    )


class QuizModel(Base):
    """ORM model for the ``quizzes`` table."""

    __tablename__ = "quizzes"

    id: Mapped[uuid.UUID] = mapped_column(
        type_=Uuid, primary_key=True, default=uuid.uuid4
    )
    explanation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("explanations.id", ondelete="CASCADE"),
        type_=Uuid,
        nullable=False,
    )
    questions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now, server_default=func.now()
    )

    # relationships
    explanation = relationship(
        "ExplanationModel", back_populates="quizzes", lazy="selectin"
    )

    __table_args__ = (
        Index("idx_quizzes_explanation_id", "explanation_id"),
    )


class ReviewScheduleModel(Base):
    """ORM model for the ``review_schedules`` table."""

    __tablename__ = "review_schedules"

    id: Mapped[uuid.UUID] = mapped_column(
        type_=Uuid, primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        type_=Uuid,
        nullable=False,
    )
    explanation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("explanations.id", ondelete="CASCADE"),
        type_=Uuid,
        nullable=False,
    )
    interval: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    ease_factor: Mapped[float] = mapped_column(
        Float, nullable=False, default=2.5
    )
    next_review: Mapped[datetime] = mapped_column(
        DateTime, nullable=False
    )
    repetitions: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )

    # relationships
    user = relationship("UserModel", back_populates="reviews", lazy="selectin")
    explanation = relationship(
        "ExplanationModel", back_populates="reviews", lazy="selectin"
    )

    __table_args__ = (
        Index("idx_review_schedules_user_id", "user_id"),
        Index("idx_review_schedules_next_review", "next_review"),
    )


class FeedbackModel(Base):
    """ORM model for the ``feedback`` table."""

    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = mapped_column(
        type_=Uuid, primary_key=True, default=uuid.uuid4
    )
    explanation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("explanations.id", ondelete="CASCADE"),
        type_=Uuid,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        type_=Uuid,
        nullable=False,
    )
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now, server_default=func.now()
    )

    # relationships
    explanation = relationship(
        "ExplanationModel", back_populates="feedback", lazy="selectin"
    )

    __table_args__ = (
        Index("idx_feedback_explanation_id", "explanation_id"),
        Index("idx_feedback_user_id", "user_id"),
    )
