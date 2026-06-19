"""Tests for the LLM module — structured output parsing and errors."""

import json

import pytest

from ezexplain.llm import (
    AllModelsExhausted,
    LlmError,
    extract_json,
    parse_comparison,
    parse_explanation,
    parse_quiz,
)


class TestLlmError:
    def test_llm_error_base(self):
        err = LlmError("something went wrong")
        assert str(err) == "something went wrong"
        assert isinstance(err, Exception)

    def test_all_models_exhausted(self):
        err = AllModelsExhausted("all models failed")
        assert str(err) == "all models failed"
        assert isinstance(err, LlmError)


class TestExtractJson:
    def test_valid_json(self):
        result = extract_json('{"a": 1}')
        assert result == {"a": 1}

    def test_json_in_markdown_code_block(self):
        text = """Here's the result:
```json
{"core_idea": "Idea", "explanation": "Body"}
```
"""
        result = extract_json(text)
        assert result == {"core_idea": "Idea", "explanation": "Body"}

    def test_json_in_fence_without_lang(self):
        text = "```\n{\"key\": \"val\"}\n```"
        result = extract_json(text)
        assert result == {"key": "val"}

    def test_first_brace_block(self):
        text = "Preamble {\"a\": 1, \"b\": 2} trailing text"
        result = extract_json(text)
        assert result == {"a": 1, "b": 2}

    def test_nested_braces(self):
        text = 'Outer {"a": {"b": 2}}'
        result = extract_json(text)
        assert result == {"a": {"b": 2}}

    def test_invalid_text_returns_none(self):
        assert extract_json("just plain text") is None

    def test_empty_string_returns_none(self):
        assert extract_json("") is None


class TestParseExplanation:
    def test_parse_valid_json(self):
        text = json.dumps({
            "core_idea": "Test idea",
            "explanation": "Test explanation",
            "key_takeaway": "Test takeaway",
            "analogy": "Test analogy",
            "related_topics": ["A", "B"],
        })
        result = parse_explanation(text)
        assert result["core_idea"] == "Test idea"
        assert result["explanation"] == "Test explanation"
        assert result["analogy"] == "Test analogy"
        assert "A" in result["related_topics"]

    def test_parse_json_in_markdown_code_block(self):
        text = """Here's the result:
```json
{"core_idea": "Idea", "explanation": "Body", "key_takeaway": "Key", "analogy": "Like...", "related_topics": ["X"]}
```
"""
        result = parse_explanation(text)
        assert result["core_idea"] == "Idea"
        assert result["explanation"] == "Body"

    def test_fallback_on_invalid_json(self):
        text = "This is just plain text without any JSON structure."
        result = parse_explanation(text)
        assert result["explanation"] == text[:2000]

    def test_empty_string(self):
        result = parse_explanation("")
        assert result["explanation"] == ""

    def test_parse_with_missing_fields(self):
        text = '{"core_idea": "Idea", "explanation": "Body"}'
        result = parse_explanation(text)
        assert result["core_idea"] == "Idea"
        assert result["key_takeaway"] == ""
        assert result["analogy"] == ""
        assert result["related_topics"] == []
        assert result["difficulty_assessment"] == ""

    def test_uses_explanation_as_fallback_for_core_idea(self):
        text = '{"explanation": "Body text", "key_takeaway": "Key"}'
        result = parse_explanation(text)
        assert result["core_idea"] == "Body text"


class TestParseQuiz:
    def test_parse_valid_quiz(self):
        data = {
            "questions": [
                {
                    "question": "What color is the sky?",
                    "options": ["Blue", "Red", "Green", "Yellow"],
                    "correct_index": 0,
                    "explanation": "Rayleigh scattering.",
                }
            ]
        }
        result = parse_quiz(json.dumps(data))
        assert result is not None
        assert len(result) == 1
        assert result[0]["question"] == "What color is the sky?"

    def test_parse_quiz_alternative_key(self):
        data = {
            "quiz_questions": [
                {
                    "question": "Q?",
                    "options": ["A", "B", "C", "D"],
                    "correct_index": 2,
                    "explanation": "E.",
                }
            ]
        }
        result = parse_quiz(json.dumps(data))
        assert result is not None
        assert len(result) == 1

    def test_invalid_input_returns_none(self):
        assert parse_quiz("not json") is None

    def test_empty_string_returns_none(self):
        assert parse_quiz("") is None

    def test_skip_questions_without_four_options(self):
        data = {
            "questions": [
                {
                    "question": "Q?",
                    "options": ["A", "B"],
                    "correct_index": 0,
                    "explanation": "E.",
                }
            ]
        }
        result = parse_quiz(json.dumps(data))
        assert result is None or len(result) == 0

    def test_invalid_correct_index_defaults_to_zero(self):
        data = {
            "questions": [
                {
                    "question": "Q?",
                    "options": ["A", "B", "C", "D"],
                    "correct_index": 99,
                    "explanation": "E.",
                }
            ]
        }
        result = parse_quiz(json.dumps(data))
        assert result is not None
        assert result[0]["correct_index"] == 0


class TestParseComparison:
    def test_parse_comparison(self):
        data = {
            "similarities": ["Both are A"],
            "differences": [{"aspect": "size", "a": "big", "b": "small"}],
            "connections": ["Related concept"],
        }
        result = parse_comparison(json.dumps(data))
        assert "Both are A" in result["similarities"]
        assert result["differences"][0]["aspect"] == "size"
        assert "Related concept" in result["connections"]

    def test_parse_comparison_uses_relationships_fallback(self):
        data = {
            "similarities": [],
            "differences": [],
            "relationships": ["Concept X links them"],
        }
        result = parse_comparison(json.dumps(data))
        assert "Concept X links them" in result["connections"]

    def test_parse_comparison_empty(self):
        result = parse_comparison("{}")
        assert result["similarities"] == []
        assert result["differences"] == []

    def test_parse_comparison_invalid(self):
        result = parse_comparison("nonsense")
        assert result["similarities"] == []
        assert result["differences"] == []
        assert result["connections"] == []
