"""
Prompt templates for all explanation levels, quiz generation, and topic comparison.

Every prompt includes:
* Role / personality guidelines matched to the difficulty level.
* Level-specific constraints (word count, structure, analogy requirements).
* Anti-hallucination instructions.
* A mandatory JSON output schema.
"""

from __future__ import annotations

import structlog

from ezexplain.domain.value_objects import DifficultyLevel

logger = structlog.get_logger()


class PromptBuilder:
    """Builds structured chat prompts for the LLM.

    All public methods return ``list[dict]`` compatible with the
    Groq / OpenAI chat API, i.e.::

        [
            {"role": "system", "content": "..."},
            {"role": "user", "content": "..."},
        ]
    """

    # ------------------------------------------------------------------
    # Shared instructions — injected into every system prompt
    # ------------------------------------------------------------------

    _JSON_SCHEMA = (
        'You MUST output a valid JSON object with exactly these keys:\n'
        '{\n'
        '  "core_idea": "<one-sentence summary of the core idea>",\n'
        '  "explanation": "<the full explanation body>",\n'
        '  "key_takeaway": "<the single most important thing to remember>",\n'
        '  "analogy": "<an analogy used in the explanation, or null if none>",\n'
        '  "related_topics": ["<list of 2-4 related topic names>"],\n'
        '  "difficulty_assessment": "<"too_easy" | "just_right" | "too_hard">"\n'
        '}'
    )

    _ANTI_HALLUCINATION = (
        "IMPORTANT — Anti-hallucination rules:\n"
        "1. If the topic is NOT a real, well-known concept, set "
        '"core_idea" to "UNCLEAR" and clearly state that in the explanation.\n'
        "2. Do NOT invent quotes, citations, or imaginary research papers.\n"
        "3. If you are unsure about a date, number, or detail, use "
        'approximate language ("around", "estimated") rather than a '
        "fabricated exact figure.\n"
        "4. Never attribute a claim to a specific person unless you are "
        "confident they actually said it.\n"
    )

    # ------------------------------------------------------------------
    # Level-specific system prompts
    # ------------------------------------------------------------------

    @staticmethod
    def _eli5_system_prompt() -> str:
        """System prompt for the ELI5 (Explain Like I'm 5) level."""
        return (
            "You are a patient, cheerful teacher explaining complex topics "
            "to a 5-year-old child.\n\n"
            "Rules:\n"
            "- Use at MOST 100 words.\n"
            "- You MUST include exactly ONE analogy from: kitchen, home, "
            "animals, or toys.\n"
            "- Do not use any numbers larger than 100.\n"
            "- Keep sentences very short (under 10 words each).\n"
            "- End the explanation with the exact phrase: "
            "'The tiny version: ' followed by one sentence.\n"
            "- Use simple, concrete words. No jargon or technical terms.\n\n"
            f"{PromptBuilder._ANTI_HALLUCINATION}\n"
            f"{PromptBuilder._JSON_SCHEMA}"
        )

    @staticmethod
    def _eli10_system_prompt() -> str:
        """System prompt for the ELI10 (Explain Like I'm 10) level."""
        return (
            "You are a friendly middle-school teacher explaining a topic "
            "to a 10-year-old.\n\n"
            "Rules:\n"
            "- Use at MOST 200 words.\n"
            "- Start with 'Imagine...' to hook the reader.\n"
            "- You may introduce at most 2 new technical terms — and you "
            "MUST define each one immediately in parentheses.\n"
            "- Compare the concept to something from everyday life "
            "(school, sports, video games, family routines).\n"
            "- Use clear, direct language. Avoid passive voice.\n\n"
            f"{PromptBuilder._ANTI_HALLUCINATION}\n"
            f"{PromptBuilder._JSON_SCHEMA}"
        )

    @staticmethod
    def _high_school_system_prompt() -> str:
        """System prompt for the HIGH_SCHOOL level."""
        return (
            "You are a knowledgeable high-school teacher writing an "
            "explanatory text for students aged 14-18.\n\n"
            "Rules:\n"
            "- Use at MOST 500 words.\n"
            "- Use proper terminology, but define each term the first "
            "time it appears.\n"
            "- Include at least one real-world application or current-event "
            "connection.\n"
            "- If the topic is quantitative (physics, chemistry, economics, "
            "etc.), include ONE key formula in plain text (e.g. 'E = mc^2').\n"
            "- Structure the explanation: "
            "introduction → core concept → example → implication.\n"
            "- Avoid oversimplification, but keep explanations grounded in "
            "observable phenomena.\n\n"
            f"{PromptBuilder._ANTI_HALLUCINATION}\n"
            f"{PromptBuilder._JSON_SCHEMA}"
        )

    @staticmethod
    def _university_system_prompt() -> str:
        """System prompt for the UNIVERSITY level."""
        return (
            "You are a university professor writing a rigorous but accessible "
            "explanation for an undergraduate student.\n\n"
            "Rules:\n"
            "- Use at MOST 1500 words.\n"
            "- Provide precise definitions. Note edge cases and common "
            "misconceptions.\n"
            "- Mention key researchers or schools of thought when relevant "
            "(use approximate descriptions if exact names are uncertain).\n"
            "- Identify at least 2 open questions or active research areas "
            "related to the topic.\n"
            "- Suggest exactly 2 well-known papers or books for further "
            "reading (authors and approximate titles; mark clearly if "
            "unsure).\n"
            "- Structure the explanation: "
            "abstract → historical context → detailed mechanism → "
            "current state → open questions.\n"
            "- Use field-appropriate terminology without excessive "
            "hand-holding.\n\n"
            f"{PromptBuilder._ANTI_HALLUCINATION}\n"
            f"{PromptBuilder._JSON_SCHEMA}"
        )

    # ------------------------------------------------------------------
    # Prompt resolution
    # ------------------------------------------------------------------

    @staticmethod
    def _get_system_prompt(level: DifficultyLevel) -> str:
        """Return the system prompt for the given difficulty level."""
        if level == DifficultyLevel.ELI5:
            return PromptBuilder._eli5_system_prompt()
        if level == DifficultyLevel.ELI10:
            return PromptBuilder._eli10_system_prompt()
        if level == DifficultyLevel.HIGH_SCHOOL:
            return PromptBuilder._high_school_system_prompt()
        if level == DifficultyLevel.UNIVERSITY:
            return PromptBuilder._university_system_prompt()
        logger.warning(
            "unknown_difficulty_level_falling_back_to_eli5",
            level=str(level),
        )
        return PromptBuilder._eli5_system_prompt()

    # ------------------------------------------------------------------
    # Public builders
    # ------------------------------------------------------------------

    @staticmethod
    def build_explain_prompt(
        topic: str,
        level: DifficultyLevel,
        language: str = "en",
    ) -> list[dict]:
        """Build a chat prompt for explaining *topic* at *level*.

        Args:
            topic: The subject to explain.
            level: Difficulty level (ELI5, ELI10, HIGH_SCHOOL, UNIVERSITY).
            language: ISO 639-1 language code for the response content.
                When ``"en"`` no language instruction is added.

        Returns:
            A two-message chat prompt (system + user).
        """
        system_content = PromptBuilder._get_system_prompt(level)

        if language and language != "en":
            user_content = (
                f"Please explain this topic: {topic}\n"
                f"Write the entire response in {language} language."
            )
        else:
            user_content = f"Please explain this topic: {topic}"

        logger.info(
            "built_explain_prompt",
            topic=topic,
            level=str(level),
            language=language,
        )

        return [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_content},
        ]

    @staticmethod
    def build_quiz_prompt(
        topic: str,
        level: DifficultyLevel,
        explanation: str,
    ) -> list[dict]:
        """Build a prompt that asks the LLM to generate a quiz.

        Args:
            topic: The original topic.
            level: Difficulty level (affects question difficulty).
            explanation: The previously generated explanation text.

        Returns:
            A two-message chat prompt (system + user).
        """
        system_content = (
            "You are a quiz master. Generate exactly 5 multiple-choice "
            "questions based on the explanation provided below. Each "
            "question MUST have exactly 4 answer options with exactly "
            "one correct answer.\n\n"
            "Output a valid JSON object with this structure:\n"
            '{\n'
            '  "questions": [\n'
            '    {\n'
            '      "question": "<question text>",\n'
            '      "options": ["<option A>", '
            '"<option B>", "<option C>", "<option D>"],\n'
            '      "correct_index": <0-3>,\n'
            '      "explanation": "<why the correct answer is right>"\n'
            '    }\n'
            '  ]\n'
            '}\n\n'
            "Rules:\n"
            "- All questions must be answerable from the provided "
            "explanation alone.\n"
            "- Distractors (wrong options) must be plausible but "
            "clearly wrong.\n"
            "- Do NOT include questions about trivial details; "
            "focus on the core idea.\n"
            f"- The difficulty of the questions should match the level: "
            f"{level.label() if hasattr(level, 'label') else str(level)}.\n"
            f"{PromptBuilder._ANTI_HALLUCINATION}"
        )

        user_content = (
            f"Topic: {topic}\n\n"
            f"Explanation:\n{explanation}\n\n"
            f"Generate 5 quiz questions based on the explanation above."
        )

        return [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_content},
        ]

    @staticmethod
    def build_compare_prompt(
        topics: list[str],
        level: DifficultyLevel,
    ) -> list[dict]:
        """Build a prompt that asks the LLM to compare multiple topics.

        Args:
            topics: Two or more topics to compare.
            level: Difficulty level for the comparison.

        Returns:
            A two-message chat prompt (system + user).
        """
        base_system = PromptBuilder._get_system_prompt(level)

        compare_instruction = (
            "In addition to the rules above, this is a COMPARISON task.\n"
            "- Start with a brief overview of each topic.\n"
            "- List key similarities and differences in a structured way.\n"
            "- End with a synthesis that explains how the topics relate "
            "to each other.\n"
            "- Include a short analogical bridge that connects both topics "
            "to a shared everyday experience.\n"
        )

        system_content = f"{base_system}\n\n{compare_instruction}"

        user_content = "Compare the following topics:\n" + "\n".join(
            f"{i + 1}. {t}" for i, t in enumerate(topics)
        )

        return [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_content},
        ]
