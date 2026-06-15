"""Tests for the structured output parser."""

import json

from ezexplain.infrastructure.llm.structured_output import StructuredOutputParser


class TestStructuredOutputParser:
    def test_parse_valid_json(self):
        text = json.dumps({
            "core_idea": "Test idea",
            "explanation": "Test explanation",
            "key_takeaway": "Test takeaway",
            "analogy": "Test analogy",
            "related_topics": ["A", "B"],
        })
        result = StructuredOutputParser.parse_explanation(text)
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
        result = StructuredOutputParser.parse_explanation(text)
        assert result["core_idea"] == "Idea"
        assert result["explanation"] == "Body"

    def test_parse_json_with_extra_text(self):
        text = 'Some preamble text {"core_idea": "Idea", "explanation": "Body", "key_takeaway": "Key", "related_topics": []} trailing text'
        result = StructuredOutputParser.parse_explanation(text)
        assert result["core_idea"] == "Idea"
        assert result["explanation"] == "Body"

    def test_fallback_on_invalid_json(self):
        text = "This is just plain text without any JSON structure."
        result = StructuredOutputParser.parse_explanation(text)
        assert result["core_idea"] == ""
        assert result["explanation"] == text
        assert result["analogy"] is None

    def test_empty_string(self):
        result = StructuredOutputParser.parse_explanation("")
        assert result["core_idea"] == ""
        assert result["explanation"] == ""

    def test_parse_with_missing_fields(self):
        text = '{"core_idea": "Idea", "explanation": "Body"}'
        result = StructuredOutputParser.parse_explanation(text)
        assert result["core_idea"] == "Idea"
        assert result["key_takeaway"] == ""
        assert result["analogy"] is None
        assert result["related_topics"] == []
