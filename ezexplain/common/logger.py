"""Logging setup — uses structlog with console-friendly output."""

from __future__ import annotations

import logging
import structlog


def setup_logging(level: str = "INFO") -> None:
    """Configure structlog for structured console logging.

    Uses ``structlog.stdlib.LoggerFactory`` so that structlog loggers
    wrap standard ``logging.Logger`` instances — required by the
    ``filter_by_level`` processor (which needs ``.disabled`` / ``.setLevel()``).
    """
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # Set the root logger level so stdlib loggers (incl. PTB, httpx) are
    # filtered consistently with structlog.
    logging.getLogger().setLevel(level)
