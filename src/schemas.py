"""Shared types for every module. Agree on changes with the whole team first."""

import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

try:
    from enum import StrEnum
except ImportError:  # Python 3.10 needs this fallback because StrEnum arrived in 3.11.
    from enum import Enum

    class StrEnum(str, Enum):
        def __str__(self) -> str:
            return self.value


class Status(StrEnum):
    """Record each tool or backend outcome. Use SUCCESS only when the action happened."""

    SUCCESS = "SUCCESS"
    SIMULATED = "SIMULATED"
    FAILED = "FAILED"
    PENDING_APPROVAL = "PENDING_APPROVAL"


# An observation needs these fields before it can be validated and saved.
REQUIRED_SLOTS = ("station", "time", "type", "value", "unit")

# Intents the NLU module may return.
INTENTS = (
    "log_observation",
    "query_history",
    "submit_report",
    "cancel_draft",
    "skip_save",
    "correct_value",
    "resolve_flag",
    "help",
    "unknown",
)

# Measurement types the team surveys. All values are stored in metres.
MEASURE_TYPES = ("shoreline", "cliff_top", "beach_elevation")


def local_tz() -> ZoneInfo:
    """Use TIMEZONE (set in .env) to interpret and display field times."""
    return ZoneInfo(os.getenv("TIMEZONE", "Asia/Kolkata"))


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
