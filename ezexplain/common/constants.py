"""
Application-wide constants used across all layers.
"""

# ---------------------------------------------------------------------------
# LLM / Model
# ---------------------------------------------------------------------------

FALLBACK_MODELS: list[str] = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "mixtral-8x7b-32768",
    "gemma2-9b-it",
]

DEFAULT_GROQ_MODEL: str = "llama-3.3-70b-versatile"

# ---------------------------------------------------------------------------
# Cache TTLs (seconds)
# ---------------------------------------------------------------------------

CACHE_TTL_EXPLAIN: int = 3600   # 1 hour
CACHE_TTL_COMPARE: int = 7200   # 2 hours
CACHE_TTL_SECONDS: int = 3600

# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------

MAX_TOPIC_LENGTH: int = 200
MAX_EXPLANATION_LENGTH: int = 4096
MAX_HISTORY_ITEMS: int = 20
QUIZ_DEFAULT_QUESTIONS: int = 5

# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------

RATE_LIMIT_PER_MINUTE: int = 10
RATE_LIMIT_PER_HOUR: int = 100

# ---------------------------------------------------------------------------
# Pagination
# ---------------------------------------------------------------------------

LIBRARY_DEFAULT_PER_PAGE: int = 5

# ---------------------------------------------------------------------------
# Conversation handler states
# ---------------------------------------------------------------------------

IDLE: int = 0
TOPIC_RECEIVED: int = 1
LEVEL_CHOSEN: int = 2
QUIZ_ACTIVE: int = 3
FEEDBACK_ACTIVE: int = 4
