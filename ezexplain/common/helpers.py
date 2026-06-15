import re
import math


def split_message(text: str, max_len: int = 4096) -> list[str]:
    """Split a long message on paragraph breaks so each part fits within max_len."""
    if len(text) <= max_len:
        return [text]

    parts: list[str] = []
    while len(text) > max_len:
        chunk = text[:max_len]
        last_break = chunk.rfind("\n\n")
        if last_break == -1 or last_break < max_len // 2:
            last_break = chunk.rfind("\n")
        if last_break == -1 or last_break < max_len // 2:
            last_break = chunk.rfind(" ")
        if last_break == -1 or last_break < max_len // 2:
            last_break = max_len

        parts.append(text[:last_break].strip())
        text = text[last_break:].strip()

    if text:
        parts.append(text)

    return parts


def escape_markdown(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2 format."""
    special_chars = r"_*[]()~`>#+-=|{}.!"
    return re.sub(r"([" + re.escape(special_chars) + r"])", r"\\\1", text)


def truncate_topic(text: str, max_len: int = 200) -> str:
    """Truncate text to max_len, preserving word boundaries."""
    text = text.strip()
    if len(text) <= max_len:
        return text
    truncated = text[: max_len - 1]
    last_space = truncated.rfind(" ")
    if last_space != -1:
        truncated = truncated[:last_space]
    return truncated.strip() + "…"


def format_elapsed(seconds: int) -> str:
    """Format a duration in seconds into a human-friendly relative string."""
    if seconds < 0:
        seconds = 0
    if seconds < 60:
        return "just now"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes}m ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}h ago"
    days = hours // 24
    if days < 30:
        return f"{days}d ago"
    months = days // 30
    if months < 12:
        return f"{months}mo ago"
    years = months // 12
    return f"{years}y ago"


def slugify(text: str) -> str:
    """Convert text to a URL-friendly slug: lowercase, strip, spaces to underscores."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s-]+", "_", text)
    return text.strip("_")
