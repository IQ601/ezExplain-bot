import asyncio

from ezexplain.common.logger import setup_logging
from config import settings
from ezexplain.app import build_application
from ezexplain.db import close_db


def main() -> None:
    """Start the EzExplain Telegram bot."""
    setup_logging(settings.log_level)

    app = asyncio.run(build_application())

    try:
        app.run_polling(
            allowed_updates=[
                "message",
                "callback_query",
                "inline_query",
                "chosen_inline_result",
                "voice",
            ]
        )
    finally:
        asyncio.run(close_db())


if __name__ == "__main__":
    main()
