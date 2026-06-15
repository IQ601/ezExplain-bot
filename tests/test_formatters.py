"""Tests for presentation formatters and helpers."""

import pytest

from ezexplain.presentation.formatters import escape_markdown, split_message
from ezexplain.common.helpers import truncate_topic, format_elapsed, slugify


class TestEscapeMarkdown:
    def test_escapes_special_chars(self):
        assert escape_markdown("_italic_") == "\\_italic\\_"
        assert escape_markdown("*bold*") == "\\*bold\\*"
        assert escape_markdown("[link](url)") == "\\[link\\]\\(url\\)"

    def test_plain_text_unchanged(self):
        assert escape_markdown("hello world") == "hello world"

    def test_empty_string(self):
        assert escape_markdown("") == ""

    def test_mixed_content(self):
        result = escape_markdown("Hello _world_ *test*")
        assert "\\_" in result
        assert "\\*" in result


class TestSplitMessage:
    def test_short_text_no_split(self):
        chunks = split_message("Hello, world!", max_len=4096)
        assert len(chunks) == 1
        assert chunks[0] == "Hello, world!"

    def test_splits_on_paragraph(self):
        text = "A" * 100 + "\n\n" + "B" * 100
        chunks = split_message(text, max_len=150)
        assert len(chunks) == 2

    def test_splits_on_sentence_when_no_paragraph(self):
        text = ("A" * 200 + ". ") + ("B" * 200 + ".")
        chunks = split_message(text, max_len=150)
        assert len(chunks) >= 2

    def test_force_splits_long_words(self):
        text = "A" * 500
        chunks = split_message(text, max_len=100)
        assert len(chunks) >= 5

    def test_empty_text(self):
        assert split_message("") == [""]


class TestHelpers:
    def test_truncate_topic_short(self):
        assert truncate_topic("hello") == "hello"

    def test_truncate_topic_long(self):
        long = "A" * 250
        result = truncate_topic(long)
        assert len(result) == 200
        assert result.endswith("…") or result.endswith("...")

    def test_truncate_topic_empty(self):
        assert truncate_topic("") == ""

    def test_format_elapsed_seconds(self):
        assert "just now" in format_elapsed(0)
        assert "just now" in format_elapsed(30)

    def test_format_elapsed_minutes(self):
        result = format_elapsed(120)
        assert "2m" in result or "2 m" in result

    def test_format_elapsed_hours(self):
        result = format_elapsed(7200)
        assert "2h" in result or "2 h" in result

    def test_format_elapsed_days(self):
        result = format_elapsed(172800)
        assert "2d" in result or "2 d" in result or "2 day" in result

    def test_slugify(self):
        assert slugify("Hello World") == "hello_world"
        assert slugify("  Spaces  ") == "spaces"
        assert slugify("UPPER lower") == "upper_lower"
