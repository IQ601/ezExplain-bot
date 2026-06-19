"""Tests for the render module — message formatting."""

import pytest

from ezexplain.render import escape, split_message


class TestEscape:
    def test_escapes_underscore(self):
        assert escape("_italic_") == "\\_italic\\_"

    def test_escapes_asterisk(self):
        assert escape("*bold*") == "\\*bold\\*"

    def test_escapes_brackets_and_parens(self):
        assert escape("[link](url)") == "\\[link\\]\\(url\\)"

    def test_plain_text_unchanged(self):
        assert escape("hello world") == "hello world"

    def test_empty_string(self):
        assert escape("") == ""

    def test_mixed_content(self):
        result = escape("Hello _world_ *test*")
        assert "\\_" in result
        assert "\\*" in result

    def test_escapes_all_special_chars(self):
        special = "_*[]()~`>#+-=|{}.!"
        result = escape(special)
        for c in special:
            assert f"\\{c}" in result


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

    def test_exact_boundary_no_split(self):
        text = "A" * 100
        chunks = split_message(text, max_len=100)
        assert len(chunks) == 1
