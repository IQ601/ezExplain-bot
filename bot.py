import asyncio

from ezexplain.common.logger import setup_logging
from config import settings
from ezexplain.app import build_application
from ezexplain.infrastructure.persistence.database import close_db


def main() -> None:
    """Start the EzExplain Telegram bot.

    Uses ``asyncio.run()`` for async initialization (DB, Redis), then
    hands control to PTB's sync ``run_polling()`` which manages its own
    event loop internally.
    """
    setup_logging(settings.log_level)
    app = asyncio.run(build_application())
    try:
        app.run_polling(
            allowed_updates=[
                "message",
                "callback_query",
                "inline_query",
                "voice",
            ]
        )
    finally:
        asyncio.run(close_db())


if __name__ == "__main__":
    main()
