# app/core/logging.py
"""Logging configuration."""

import logging
import sys

from app.core.config import settings

logger = logging.getLogger("reviewer_matching_system")

# Level comes from the LOG_LEVEL setting, so we can run quiet in prod and verbose in dev.
level = getattr(logging, settings.log_level.upper(), logging.INFO)
logger.setLevel(level)

formatter = logging.Formatter(
    fmt="%(asctime)s | %(levelname)s | %(name)s | %(filename)s:%(lineno)d | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

console_handler = logging.StreamHandler(sys.stdout)
console_handler.setFormatter(formatter)
console_handler.setLevel(level)
logger.addHandler(console_handler)
