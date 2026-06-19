"""
Inline keyboard builders for the presentation layer.
"""

from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

# ── Level helpers ───────────────────────────────────────────────────────────

LEVEL_CONFIG: dict[str, tuple[str, str]] = {
    "eli5": ("🧒", "ELI5"),
    "eli10": ("🧑", "ELI10"),
    "high_school": ("📚", "High School"),
    "university": ("🎓", "University"),
}


def level_icon(level: str) -> str:
    return LEVEL_CONFIG.get(level, ("📝", ""))[0]


def level_label(level: str) -> str:
    return LEVEL_CONFIG.get(level, ("", level))[1]


# ── Keyboards ───────────────────────────────────────────────────────────────


def level_picker_keyboard() -> InlineKeyboardMarkup:
    """2×2 grid of difficulty-level buttons."""
    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for val, (icon, label) in LEVEL_CONFIG.items():
        row.append(InlineKeyboardButton(f"{icon} {label}", callback_data=f"level_{val}"))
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
    row: list[InlineKeyboardButton] = []
    if show_quiz:
        row.append(InlineKeyboardButton("📝 Quiz Me", callback_data="action_quiz"))
    if show_save:
        row.append(InlineKeyboardButton("💾 Save to Library", callback_data="action_save"))
    if show_new:
        row.append(InlineKeyboardButton("🆕 New Topic", callback_data="action_new"))
    return InlineKeyboardMarkup([row])


def quiz_keyboard(question_index: int, options: list[str]) -> InlineKeyboardMarkup:
    labels = ("A", "B", "C", "D")
    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for i, opt in enumerate(options):
        row.append(InlineKeyboardButton(f"{labels[i]}: {opt}", callback_data=f"quiz_ans_{question_index}_{i}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton("❌ Cancel Quiz", callback_data="action_new")])
    return InlineKeyboardMarkup(buttons)


def feedback_keyboard() -> InlineKeyboardMarkup:
    row = [InlineKeyboardButton("⭐" * s, callback_data=f"feedback_rate_{s}") for s in range(1, 6)]
    return InlineKeyboardMarkup([row])


def library_keyboard(page: int, total_pages: int, item_count: int) -> InlineKeyboardMarkup:
    buttons: list[list[InlineKeyboardButton]] = []

    # Row 1: 1–5
    r1 = [InlineKeyboardButton(str(i), callback_data=f"lib_del_{i}") for i in range(1, min(6, item_count + 1))]
    if r1:
        buttons.append(r1)

    # Row 2: 6–10
    if item_count > 5:
        r2 = [InlineKeyboardButton(str(i), callback_data=f"lib_del_{i}") for i in range(6, item_count + 1)]
        buttons.append(r2)

    # Row 3: navigation
    nav: list[InlineKeyboardButton] = []
    if page > 1:
        nav.append(InlineKeyboardButton("◀ Prev", callback_data=f"page_{page - 1}"))
    nav.append(InlineKeyboardButton(f"📄 {page}/{total_pages}", callback_data="lib_page_info"))
    if page < total_pages:
        nav.append(InlineKeyboardButton("Next ▶", callback_data=f"page_{page + 1}"))
    buttons.append(nav)

    return InlineKeyboardMarkup(buttons)


def pagination_keyboard(page: int, total_pages: int) -> InlineKeyboardMarkup:
    if total_pages <= 1:
        return InlineKeyboardMarkup([])
    row: list[InlineKeyboardButton] = []
    if page > 1:
        row.append(InlineKeyboardButton("◀ Prev", callback_data=f"page_{page - 1}"))
    if page < total_pages:
        row.append(InlineKeyboardButton("Next ▶", callback_data=f"page_{page + 1}"))
    return InlineKeyboardMarkup([row] if row else [])


def related_topics_keyboard(topics: list[str]) -> InlineKeyboardMarkup:
    if not topics:
        return InlineKeyboardMarkup([])
    max_t = min(len(topics), 4)
    buttons = [
        InlineKeyboardButton(
            t,
            callback_data="related_" + t.replace(" ", "_").lower()[:64],
        )
        for t in topics[:max_t]
    ]
    return InlineKeyboardMarkup([buttons]) if buttons else InlineKeyboardMarkup([])


def demo_topic_keyboard() -> InlineKeyboardMarkup:
    topics = [
        "Quantum Computing", "Black Holes", "Photosynthesis",
        "Blockchain", "Evolution", "Relativity",
    ]
    buttons: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []
    for t in topics:
        cb = "demo_topic_" + t.replace(" ", "_").lower()[:64]
        row.append(InlineKeyboardButton(t, callback_data=cb))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)


def language_keyboard() -> InlineKeyboardMarkup:
    langs = [
        ("🇬🇧 English", "en"),
        ("🇷🇺 Русский", "ru"),
        ("🇺🇿 Oʻzbekcha", "uz"),
        ("🇪🇸 Español", "es"),
    ]
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(name, callback_data=f"lang_{code}")] for name, code in langs]
    )


def start_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🚀 Try it", callback_data="demo"),
            InlineKeyboardButton("❓ Help", callback_data="help"),
        ]
    ])
