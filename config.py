from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    # Required (both free) — get TELEGRAM_TOKEN from @BotFather, GROQ_API_KEY from console.groq.com
    telegram_token: str
    groq_api_key: str

    # Free-tier Groq model — blazing fast, no credit card needed
    groq_model: str = "llama-3.3-70b-versatile"

    # Storage: SQLite by default — zero setup, no server, completely free
    database_url: str = "sqlite+aiosqlite:///data/ezexplain.db"

    # Redis is optional — bot works without it (caching just degrades gracefully)
    redis_url: str = "redis://localhost:6379/0"

    log_level: str = "INFO"
    environment: str = "development"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)
