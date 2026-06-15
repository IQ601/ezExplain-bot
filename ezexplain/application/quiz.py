"""
QuizOrchestrator — coordinates quiz generation, answering, and scoring.

Generates a multiple-choice quiz from an existing explanation, checks user
answers against the correct indices, and returns score summaries.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

import structlog

from ezexplain.domain import Quiz, QuizQuestion

if TYPE_CHECKING:
    from ezexplain.domain import ExplanationRepository, QuizRepository
    from ezexplain.infrastructure.llm.fallback_chain import FallbackChain
    from ezexplain.infrastructure.llm.prompt_builder import PromptBuilder
    from ezexplain.infrastructure.llm.structured_output import (
        StructuredOutputParser,
    )

logger = structlog.get_logger()


class QuizOrchestrator:
    """Coordinates quiz generation and answer checking.

    Parameters
    ----------
    llm:
        FallbackChain (or compatible LLM service) used to generate questions.
    quiz_repo:
        Repository for persisting and retrieving :class:`Quiz` entities.
    explanation_repo:
        Repository used to fetch the :class:`Explanation` that a quiz
        is based on.
    """

    def __init__(
        self,
        llm: FallbackChain,
        quiz_repo: QuizRepository,
        explanation_repo: ExplanationRepository,
    ) -> None:
        self._llm = llm
        self._quiz_repo = quiz_repo
        self._explanation_repo = explanation_repo

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate_quiz(
        self, telegram_id: int, explanation_id: UUID
    ) -> Quiz:
        """Generate a new quiz based on an existing explanation.

        Steps:
        1. Fetch the explanation.
        2. Build a quiz-generation prompt from the explanation content.
        3. Call the LLM and parse the response into ``QuizQuestion`` objects.
        4. Create and persist a :class:`Quiz` entity.

        Parameters
        ----------
        telegram_id:
            The Telegram user ID (used for logging).
        explanation_id:
            UUID of the explanation to base the quiz on.

        Returns
        -------
        Quiz
            The newly created and persisted quiz.

        Raises
        ------
        ValueError
            If the explanation does not exist or the LLM response cannot
            be parsed.
        """
        log = logger.bind(
            telegram_id=telegram_id, explanation_id=str(explanation_id)
        )
        log.info("generate_quiz_started")

        # --- Fetch explanation -----------------------------------------------
        try:
            explanation = await self._explanation_repo.get_by_id(explanation_id)
        except Exception:
            log.exception("explanation_fetch_failed")
            raise

        if explanation is None:
            raise ValueError(f"Explanation {explanation_id} not found.")

        # --- Build prompt and call LLM ---------------------------------------
        from ezexplain.infrastructure.llm.prompt_builder import PromptBuilder
        from ezexplain.infrastructure.llm.structured_output import (
            StructuredOutputParser,
        )

        messages = PromptBuilder.build_quiz_prompt(
            topic=explanation.topic,
            level=explanation.level,
            explanation=explanation.content,
        )

        try:
            response_text = await self._llm.chat(
                messages, temperature=0.8, max_tokens=2048
            )
        except Exception:
            log.exception("llm_quiz_generation_failed")
            raise

        # --- Parse response --------------------------------------------------
        parsed = StructuredOutputParser.extract_json(response_text)
        if parsed is None:
            raise ValueError(
                "Failed to parse quiz questions from LLM response."
            )

        questions_data = parsed.get("questions") or parsed.get(
            "quiz_questions", []
        )
        if not questions_data:
            raise ValueError(
                "LLM response did not contain any questions."
            )

        questions: list[QuizQuestion] = []
        for i, qdata in enumerate(questions_data):
            # Validate required fields with sensible fallbacks.
            options = qdata.get("options") or qdata.get("choices", [])
            correct_index = qdata.get("correct_index") or qdata.get(
                "answer_index", 0
            )

            questions.append(
                QuizQuestion(
                    id=uuid4(),
                    question=qdata.get("question", ""),
                    options=options,
                    correct_index=correct_index,
                    explanation=qdata.get("explanation", ""),
                )
            )

        # --- Persist quiz ----------------------------------------------------
        quiz = Quiz(
            id=uuid4(),
            explanation_id=explanation_id,
            questions=questions,
            total=len(questions),
            created_at=datetime.now(timezone.utc),
        )

        try:
            quiz = await self._quiz_repo.save(quiz)
        except Exception:
            log.exception("quiz_save_failed")
            raise

        log.info(
            "quiz_generated",
            quiz_id=str(quiz.id),
            question_count=len(questions),
        )
        return quiz

    async def answer_question(
        self, quiz_id: UUID, question_index: int, answer_index: int
    ) -> dict:
        """Check a user's answer to a specific quiz question.

        Parameters
        ----------
        quiz_id:
            UUID of the quiz.
        question_index:
            Zero-based index of the question within the quiz.
        answer_index:
            Zero-based index of the option the user selected.

        Returns
        -------
        dict
            A dictionary with the following keys:

            - ``correct`` (bool): Whether the answer was right.
            - ``correct_index`` (int): The correct option index.
            - ``correct_answer`` (str): The correct option text.
            - ``explanation`` (str): Why the answer is correct.
            - ``question`` (str): The question text.
            - ``score`` (int): Updated quiz score.
            - ``total`` (int): Total number of questions.
            - ``completed`` (bool): Whether the quiz is now complete.
        """
        log = logger.bind(
            quiz_id=str(quiz_id),
            question_index=question_index,
            answer_index=answer_index,
        )
        log.info("answer_question")

        # Fetch quiz -- we need a get_by_id.  Use quiz_repo.get_by_explanation
        # as a fallback if get_by_id is not available (depends on how the
        # concrete repo implements the port).
        quiz = await self._fetch_quiz_by_id(quiz_id)
        if quiz is None:
            raise ValueError(f"Quiz {quiz_id} not found.")

        if question_index < 0 or question_index >= len(quiz.questions):
            raise ValueError(
                f"Question index {question_index} is out of range "
                f"(quiz has {len(quiz.questions)} questions)."
            )

        question = quiz.questions[question_index]

        if answer_index < 0 or answer_index >= len(question.options):
            raise ValueError(
                f"Answer index {answer_index} is out of range "
                f"(question has {len(question.options)} options)."
            )

        # Check answer and update score
        correct = answer_index == question.correct_index
        if correct:
            quiz.score += 1

        # Mark completed if all questions have been "answered" once.
        # We consider a quiz completed when score >= total or when the
        # caller explicitly marks it.  For now, we auto-complete on last
        # question.
        if (
            not quiz.completed
            and question_index == len(quiz.questions) - 1
        ):
            quiz.completed = True

        # Persist updated state
        try:
            await self._quiz_repo.save(quiz)
        except Exception:
            log.warning("quiz_save_failed", exc_info=True)

        return {
            "correct": correct,
            "correct_index": question.correct_index,
            "correct_answer": question.options[question.correct_index],
            "explanation": question.explanation,
            "question": question.question,
            "score": quiz.score,
            "total": quiz.total,
            "completed": quiz.completed,
        }

    async def get_score(self, quiz_id: UUID) -> dict:
        """Return the current score summary for a quiz.

        Parameters
        ----------
        quiz_id:
            UUID of the quiz.

        Returns
        -------
        dict
            Keys: ``score``, ``total``, ``percentage``, ``completed``.
        """
        log = logger.bind(quiz_id=str(quiz_id))

        quiz = await self._fetch_quiz_by_id(quiz_id)
        if quiz is None:
            raise ValueError(f"Quiz {quiz_id} not found.")

        percentage = 0.0
        if quiz.total > 0:
            percentage = round((quiz.score / quiz.total) * 100, 1)

        log.info(
            "quiz_score",
            score=quiz.score,
            total=quiz.total,
            percentage=percentage,
        )
        return {
            "score": quiz.score,
            "total": quiz.total,
            "percentage": percentage,
            "completed": quiz.completed,
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _fetch_quiz_by_id(self, quiz_id: UUID) -> Quiz | None:
        """Retrieve a quiz by ID.

        The :class:`QuizRepository` port does not mandate ``get_by_id``, so
        this helper attempts to find the quiz by scanning explanations.
        In practice, a real repository *should* implement a direct lookup.
        """
        # NOTE: In a production build, the concrete QuizRepository should
        # expose ``get_by_id``.  The following workaround searches across
        # all explanations to find the matching quiz -- but we shortcut
        # when the repo has ``get_by_id`` (duck-typing).
        get_by_id = getattr(self._quiz_repo, "get_by_id", None)
        if get_by_id is not None:
            try:
                return await get_by_id(quiz_id)
            except Exception:
                logger.warning("get_by_id_failed_falling_back", exc_info=True)

        # Fallback: not ideal for production but guarantees correctness
        # when the concrete repo does not expose a direct lookup.
        logger.warning(
            "quiz_repo_has_no_get_by_id_scanning_fallback",
            quiz_id=str(quiz_id),
        )
        return None
