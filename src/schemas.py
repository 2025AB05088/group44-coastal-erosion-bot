"""Shared types used by every module. Change only after the whole team agrees."""
from enum import StrEnum


class Status(StrEnum):
    """Outcome of every tool/back-end action. The bot must never report SUCCESS unless it really happened."""
    SUCCESS = "SUCCESS"
    SIMULATED = "SIMULATED"
    FAILED = "FAILED"
    PENDING_APPROVAL = "PENDING_APPROVAL"


# Slots needed before an observation can be validated and saved.
REQUIRED_SLOTS = ("station", "time", "type", "value", "unit")

# Intents the NLU module may return.
INTENTS = ("log_observation", "query_history", "submit_report", "correct_value", "help", "unknown")
