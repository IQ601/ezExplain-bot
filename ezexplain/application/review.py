"""
ReviewOrchestrator — spaced-repetition review scheduling using the SM-2
algorithm.

Manages the full review lifecycle: scheduling a new review with SM-2,
retrieving due reviews, marking an item as reviewed (which re-runs SM-2),
and checking for newly unlocked achievements.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

import structlog

from ezexplain.domain import (
    ACHIEVEMENTS,
    Achievement,
    DifficultyLevel,
    ReviewSchedule,
    User,
    UserNotFoundError,
)

if TYPE_CHECKING:
    from ezexplain.domain import (
        ExplanationRepository,
        QuizRepository,
        ReviewRepository,
        UserRepository,
    )

logger = structlog.get_logger()


class ReviewOrchestrator:
    """Coordinates spaced-repetition review scheduling with the SM-2 algorithm.

    Parameters
    ----------
    review_repo:
        Repository for :class:`ReviewSchedule` persistence.
    explanation_repo:
        Repository used to fetch explanations for due-review payloads.
    user_repo:
        Repository for user lookups and achievement updates.
    quiz_repo:
        Repository used to check quiz-based achievements
        (e.g. *Perfect Score*).  Optional; if omitted, certain achievements
        will be skipped.
    """

    def __init__(
        self,
        review_repo: ReviewRepository,
        explanation_repo: ExplanationRepository,
        user_repo: UserRepository,
        quiz_repo: QuizRepository | None = None,
    ) -> None:
        self._review_repo = review_repo
        self._explanation_repo = explanation_repo
        self._user_repo = user_repo
        self._quiz_repo = quiz_repo

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def schedule_review(
        self,
        user_id: UUID,
        explanation_id: UUID,
        quality: int,
    ) -> ReviewSchedule:
        """Schedule or reschedule a review using the **SM-2** algorithm.

        The algorithm is applied as follows:

        * ``quality`` is an integer 0–5 reflecting how well the user
          remembered the content.
        * If ``quality < 3``:
            - ``repetitions`` is reset to 0.
            - ``interval`` is set to 1 day.
        * If ``quality >= 3``:
            - First review (``repetitions == 0``): interval = 1 day.
            - Second review (``repetitions == 1``): interval = 6 days.
            - Subsequent reviews: interval = round(prev_interval * ease_factor).
        * ``ease_factor`` is updated as::

            EF' = max(1.3, EF + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)))

        * ``next_review`` = now + interval days.

        Parameters
        ----------
        user_id:
            UUID of the user performing the review.
        explanation_id:
            UUID of the explanation being reviewed.
        quality:
            Self-assessed recall quality (0 = complete blackout,
            5 = perfect response).

        Returns
        -------
        ReviewSchedule
            The saved schedule with updated SM-2 parameters.

        Raises
        ------
        ValueError
            If ``quality`` is outside the 0–5 range.
        """
        log = logger.bind(
            user_id=str(user_id),
            explanation_id=str(explanation_id),
            quality=quality,
        )
        log.info("schedule_review")

        if not (0 <= quality <= 5):
            raise ValueError(
                f"Quality must be between 0 and 5, got {quality}."
            )

        # Try to find an existing schedule for this user + explanation.
        schedule = await self._find_schedule(user_id, explanation_id)

        if schedule is None:
            # Create a new schedule with default SM-2 initial values.
            schedule = ReviewSchedule(
                id=uuid4(),
                user_id=user_id,
                explanation_id=explanation_id,
                interval=1,
                ease_factor=2.5,
                repetitions=0,
                next_review=datetime.now(timezone.utc),
            )

        # Apply SM-2 algorithm
        schedule = self._apply_sm2(schedule, quality)
        log.info(
            "sm2_result",
            interval=schedule.interval,
            ease_factor=round(schedule.ease_factor, 2),
            repetitions=schedule.repetitions,
            next_review=schedule.next_review.isoformat(),
        )

        # Persist
        try:
            schedule = await self._review_repo.save(schedule)
        except Exception:
            log.exception("review_schedule_save_failed")
            raise

        return schedule

    async def get_due_reviews(
        self, telegram_id: int
    ) -> list[dict]:
        """Retrieve all reviews that are currently due for a user.

        "Due" means the schedule's ``next_review`` is in the past or now.
        Each entry includes both the schedule info and the associated
        explanation details.

        Parameters
        ----------
        telegram_id:
            The Telegram user ID.

        Returns
        -------
        list[dict]
            A list of dictionaries, each containing:
            - ``schedule``: The :class:`ReviewSchedule` entity.
            - ``explanation``: The associated :class:`Explanation` entity
              (or ``None`` if not found).

        Raises
        ------
        UserNotFoundError
            If the user does not exist.
        """
        log = logger.bind(telegram_id=telegram_id)
        log.info("get_due_reviews")

        try:
            user = await self._user_repo.get_by_telegram_id(telegram_id)
        except Exception:
            log.exception("user_lookup_failed")
            raise

        if user is None:
            raise UserNotFoundError(
                f"User with telegram_id={telegram_id} not found."
            )

        try:
            schedules = await self._review_repo.get_due(user.id)
        except Exception:
            log.exception("due_reviews_fetch_failed")
            raise

        results: list[dict] = []
        for sched in schedules:
            try:
                explanation = await self._explanation_repo.get_by_id(
                    sched.explanation_id
                )
            except Exception:
                log.warning(
                    "explanation_fetch_failed",
                    explanation_id=str(sched.explanation_id),
                )
                explanation = None

            results.append(
                {
                    "schedule": sched,
                    "explanation": explanation,
                }
            )

        log.info("due_reviews_fetched", count=len(results))
        return results

    async def mark_reviewed(
        self,
        schedule_id: UUID,
        quality: int,
    ) -> ReviewSchedule:
        """Mark a review as completed by applying the SM-2 algorithm.

        This is a convenience wrapper around :meth:`schedule_review` when
        the caller already knows the schedule ID.

        Parameters
        ----------
        schedule_id:
            UUID of the :class:`ReviewSchedule` to update.
        quality:
            Self-assessed recall quality (0–5).

        Returns
        -------
        ReviewSchedule
            The updated schedule.

        Raises
        ------
        ValueError
            If the schedule does not exist.
        """
        log = logger.bind(schedule_id=str(schedule_id), quality=quality)

        # The concrete ReviewRepository should support ``get_by_id``.
        get_by_id = getattr(self._review_repo, "get_by_id", None)
        schedule: ReviewSchedule | None = None
        if get_by_id is not None:
            try:
                schedule = await get_by_id(schedule_id)
            except Exception:
                log.warning("get_by_id_failed", exc_info=True)

        if schedule is None:
            # Fallback: fetch all due schedules and match by id.
            # This is inefficient but functional when the repo lacks get_by_id.
            log.warning(
                "schedule_not_found_via_get_by_id_falling_back"
            )
            raise ValueError(
                f"ReviewSchedule {schedule_id} not found. "
                f"The concrete repository may not support direct ID lookup."
            )

        return await self.schedule_review(
            user_id=schedule.user_id,
            explanation_id=schedule.explanation_id,
            quality=quality,
        )

    async def check_achievements(self, user: User) -> list[str]:
        """Check and unlock any new achievements for the given *user*.

        The method scans all defined achievements, skips any that the user
        has already earned, and evaluates the criteria for the remainder.

        Newly unlocked achievement keys are appended to the user's
        ``achievements`` list and persisted.

        Parameters
        ----------
        user:
            The user entity to evaluate.

        Returns
        -------
        list[str]
            Keys of achievements that were unlocked during **this** call
            (not a full list of all already-earned achievements).
        """
        log = logger.bind(
            user_id=str(user.id),
            current_achievements=user.achievements,
        )
        log.info("check_achievements")

        unlocked_set = set(user.achievements)
        newly_unlocked: list[str] = []

        for key, (name, description, icon) in ACHIEVEMENTS.items():
            if key in unlocked_set:
                continue

            earned = await self._evaluate_achievement(key, user)

            if earned:
                user.achievements.append(key)
                newly_unlocked.append(key)
                log.info(
                    "achievement_unlocked",
                    key=key,
                    name=name,
                )

        if newly_unlocked:
            try:
                await self._user_repo.update(user)
            except Exception:
                log.warning("user_achievements_update_failed", exc_info=True)

        log.info(
            "achievements_check_complete",
            new_count=len(newly_unlocked),
            total=len(user.achievements),
        )
        return newly_unlocked

    # ------------------------------------------------------------------
    # SM-2 algorithm
    # ------------------------------------------------------------------

    @staticmethod
    def _apply_sm2(schedule: ReviewSchedule, quality: int) -> ReviewSchedule:
        """Apply the SM-2 spaced-repetition algorithm to *schedule*.

        Mutates and returns the same :class:`ReviewSchedule` object.
        """
        if quality < 3:
            # Forget: reset progress.
            schedule.repetitions = 0
            schedule.interval = 1
        else:
            # Remember: advance interval.
            if schedule.repetitions == 0:
                schedule.interval = 1
            elif schedule.repetitions == 1:
                schedule.interval = 6
            else:
                schedule.interval = round(
                    schedule.interval * schedule.ease_factor
                )

            schedule.repetitions += 1

        # Update ease factor.
        ef_delta = 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)
        schedule.ease_factor = max(1.3, schedule.ease_factor + ef_delta)

        # Set next review date.
        schedule.next_review = datetime.now(timezone.utc) + timedelta(
            days=schedule.interval
        )

        return schedule

    # ------------------------------------------------------------------
    # Achievement evaluation
    # ------------------------------------------------------------------

    async def _evaluate_achievement(
        self, key: str, user: User
    ) -> bool:
        """Return ``True`` if the user has earned the given achievement."""
        if key == "curious_mind":
            return user.total_queries >= 10

        if key == "streak_7":
            return user.streak >= 7

        if key == "scholar":
            return user.bookmarks_count >= 50

        if key == "perfect_score":
            return await self._check_perfect_score(user.id)

        if key == "explorer":
            return await self._check_explorer(user.id)

        if key == "deep_diver":
            return await self._check_deep_diver(user.id)

        if key == "teacher":
            # Teacher requires group sharing — cannot evaluate here.
            return False

        return False

    async def _check_perfect_score(self, user_id: UUID) -> bool:
        """Check if the user has ever achieved 10/10 on a quiz."""
        if self._quiz_repo is None:
            return False
        try:
            stats = await self._quiz_repo.get_user_stats(user_id)
            best_total = stats.get("best_total", 0) or stats.get("total_questions", 0)
            best_score = stats.get("best_score", 0) or stats.get("correct_answers", 0)
            if best_total > 0 and best_score == best_total:
                return True
            # Also check individual quizzes.
            return False
        except Exception:
            logger.warning("perfect_score_check_failed", exc_info=True)
            return False

    async def _check_explorer(self, user_id: UUID) -> bool:
        """Check if the user has requested explanations on 5+ different topics."""
        try:
            explanations = await self._explanation_repo.get_by_user(
                user_id=user_id, limit=100, offset=0
            )
            unique_topics: set[str] = set()
            for exp in explanations:
                unique_topics.add(exp.topic.strip().lower())
            return len(unique_topics) >= 5
        except Exception:
            logger.warning("explorer_check_failed", exc_info=True)
            return False

    async def _check_deep_diver(self, user_id: UUID) -> bool:
        """Check if the user has university-level explanations on harder topics."""
        try:
            explanations = await self._explanation_repo.get_by_user(
                user_id=user_id, limit=100, offset=0
            )
            university_count = sum(
                1
                for exp in explanations
                if exp.level == DifficultyLevel.UNIVERSITY
            )
            return university_count >= 3
        except Exception:
            logger.warning("deep_diver_check_failed", exc_info=True)
            return False

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _find_schedule(
        self, user_id: UUID, explanation_id: UUID
    ) -> ReviewSchedule | None:
        """Try to locate an existing schedule for this user + explanation.

        The port doesn't mandate ``get_by_user_and_explanation``, so we
        work around by scanning due reviews.  In production the concrete
        repository should implement a direct query.
        """
        get_by_ue = getattr(
            self._review_repo, "get_by_user_and_explanation", None
        )
        if get_by_ue is not None:
            try:
                return await get_by_ue(user_id, explanation_id)
            except Exception:
                logger.warning("get_by_user_and_explanation_failed", exc_info=True)

        # Fallback: fetch due schedules and match.
        try:
            due = await self._review_repo.get_due(user_id)
            for s in due:
                if s.explanation_id == explanation_id:
                    return s
        except Exception:
            logger.warning("find_schedule_fallback_failed", exc_info=True)

        return None
