"""Shared types used by every module. Change only after the whole team agrees."""
import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

try:
    from enum import StrEnum
except ImportError:  # Python 3.10 (StrEnum arrived in 3.11)
    from enum import Enum

    class StrEnum(str, Enum):
        def __str__(self) -> str:
            return self.value


class Status(StrEnum):
    """Outcome of every tool/back-end action. The bot must never report SUCCESS unless it really happened."""
    SUCCESS = "SUCCESS"
    SIMULATED = "SIMULATED"
    FAILED = "FAILED"
    PENDING_APPROVAL = "PENDING_APPROVAL"


# Slots needed before an observation can be validated and saved.
REQUIRED_SLOTS = ("station", "time", "type", "value", "unit")

# Intents the NLU module may return.
INTENTS = ("log_observation", "query_history", "submit_report", "correct_value",
           "resolve_flag", "help", "unknown")

# Measurement types the team surveys. All values are stored in metres.
MEASURE_TYPES = ("shoreline", "cliff_top", "beach_elevation")


def local_tz() -> ZoneInfo:
    """Time zone used to read and display field times (TIMEZONE in .env)."""
    return ZoneInfo(os.getenv("TIMEZONE", "Asia/Kolkata"))


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
