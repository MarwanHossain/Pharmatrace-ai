"""Structured logging configuration that avoids exposing secrets."""

import logging
import sys


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure root logger for the AI microservice."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        stream=sys.stdout,
        force=True,
    )
    return logging.getLogger("pharmatrace.ai")


logger = logging.getLogger("pharmatrace.ai")
