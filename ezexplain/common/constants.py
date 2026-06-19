"""Shared constants."""

# Models tried in order when generating explanations
FALLBACK_MODELS: list[str] = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "mixtral-8x7b-32768",
    "gemma2-9b-it",
]

DEFAULT_GROQ_MODEL: str = "llama-3.3-70b-versatile"
