"""
Inline keyboard builders for the presentation layer.

Every function returns an ``InlineKeyboardMarkup`` that can be sent directly
as ``reply_markup`` to any Telegram message.
"""

from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from ezexplain.domain.value_objects import DifficultyLevel

# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def level_picker_keyboard() -> InlineKeyboardMarkup:
    """2x2 grid of difficulty-level buttons.

    Each button has callback data ``level_{value}`` (e.g. ``level_eli5``).
    """
    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for level in DifficultyLevel:
        row.append(
            InlineKeyboardButton(
                text=f"{level.icon()} {level.label()}",
                callback_data=f"level_{level.value}",
            )
        )
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)


def action_keyboard(
    show_quiz: bool = True,
    show_save: bool = True,
    show_new: bool = True,
) -> InlineKeyboardMarkup:
    """Single row of action buttons below an explanation.

    Args:
        show_quiz: Include the *Quiz Me* button.
        show_save: Include the *Save* button.
        show_new: Include the *New Topic* button.

    Returns:
        An inline keyboard with the requested action buttons.
    """
    row: list[InlineKeyboardButton] = []
    if show_quiz:
        row.append(
            InlineKeyboardButton(text="Quiz Me", callback_data="action_quiz")
        )
    if show_save:
        row.append(
            InlineKeyboardButton(
                text="Save to Library",
                callback_data="action_save",
            )
        )
    if show_new:
        row.append(
            InlineKeyboardButton(text="New Topic", callback_data="action_new")
        )
    return InlineKeyboardMarkup([row])


def quiz_keyboard(
    question_index: int,
    options: list[str],
) -> InlineKeyboardMarkup:
    """Option buttons for a single quiz question.

    Each option is prefixed with A/B/C/D and has callback data of the form
    ``quiz_ans_{question_index}_{option_index}``.

    Args:
        question_index: Zero-based index of the current question.
        options: Exactly four answer strings.

    Returns:
        An inline keyboard with four option buttons in a 2x2 grid.
    """
    labels = ("A", "B", "C", "D")
    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for i, option in enumerate(options):
        row.append(
            InlineKeyboardButton(
                text=f"{labels[i]}: {option}",
                callback_data=f"quiz_ans_{question_index}_{i}",
            )
        )
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append(
        [
            InlineKeyboardButton(
                text="Cancel Quiz",
                callback_data="action_new",
            )
        ]
    )
    return InlineKeyboardMarkup(buttons)


def feedback_keyboard() -> InlineKeyboardMarkup:
    """1-5 star rating buttons.

    Each button has callback data ``feedback_rate_{score}``.
    """
    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for score in range(1, 6):
        stars = "⭐" * score
        row.append(
            InlineKeyboardButton(
                text=stars,
                callback_data=f"feedback_rate_{score}",
            )
        )
        if len(row) == 5:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)


def pagination_keyboard(
    page: int,
    total_pages: int,
) -> InlineKeyboardMarkup:
    """Previous / Next navigation for paginated lists.

    Args:
        page: Current page number (1-indexed).
        total_pages: Total number of pages available.

    Returns:
        An inline keyboard with Prev/Next buttons, or an empty keyboard
        when there is only one page.
    """
    if total_pages <= 1:
        return InlineKeyboardMarkup([])

    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []

    if page > 1:
        row.append(
            InlineKeyboardButton(
                text="Previous",
                callback_data=f"page_{page - 1}",
            )
        )
    if page < total_pages:
        row.append(
            InlineKeyboardButton(
                text="Next",
                callback_data=f"page_{page + 1}",
            )
        )
    if row:
        buttons.append(row)

    return InlineKeyboardMarkup(buttons)


def related_topics_keyboard(
    topics: list[str],
) -> InlineKeyboardMarkup:
    """Row of buttons for suggested related topics.

    Each button has callback data ``related_{topic}`` where spaces are
    replaced with underscores.

    Args:
        topics: Up to 4 related topic names.

    Returns:
        An inline keyboard with one button per topic.
    """
    if not topics:
        return InlineKeyboardMarkup([])

    max_topics = min(len(topics), 4)
    buttons: list[InlineKeyboardButton] = []
    for topic in topics[:max_topics]:
        callback = "related_" + topic.replace(" ", "_").lower()[:64]
        buttons.append(
            InlineKeyboardButton(
                text=topic,
                callback_data=callback,
            )
        )

    wrapped: list[list[InlineKeyboardButton]] = []
    if buttons:
        wrapped.append(buttons)
    return InlineKeyboardMarkup(wrapped)


def demo_topic_keyboard() -> InlineKeyboardMarkup:
    """Suggested topic buttons for first-time / demo users."""
    topics = [
        "Quantum Computing",
        "Black Holes",
        "Photosynthesis",
        "Blockchain",
        "Evolution",
        "Relativity",
    ]
    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for topic in topics:
        callback = "demo_topic_" + topic.replace(" ", "_").lower()[:64]
        row.append(
            InlineKeyboardButton(
                text=topic,
                callback_data=callback,
            )
        )
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)


def language_keyboard() -> InlineKeyboardMarkup:
    """Language picker with flags."""
    languages: list[tuple[str, str, str]] = [
        ("English", "en", "\U0001f1fa\U0001f1f8"),
        ("Russian", "ru", "\U0001f1f7\U0001f1fa"),
        ("Uzbek", "uz", "\U0001f1fa\U0001f1ff"),
        ("Spanish", "es", "\U0001f1ea\U0001f1f8"),
    ]
    buttons: list[list[InlineKeyboardButton]] = []
    for name, code, flag in languages:
        buttons.append(
            [
                InlineKeyboardButton(
                    text=f"{flag} {name}",
                    callback_data=f"lang_{code}",
                )
            ]
        )
    return InlineKeyboardMarkup(buttons)


def start_keyboard() -> InlineKeyboardMarkup:
    """Welcome screen action buttons."""
    buttons: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text="Try it",
                callback_data="demo",
            ),
            InlineKeyboardButton(
                text="Help",
                callback_data="help",
            ),
        ],
    ]
    return InlineKeyboardMarkup(buttons)
