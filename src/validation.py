"""Validation rules engine: flag inconsistent measurements before a report is accepted.

Owner: M4
Each rule is a function (obs, tide, history) -> flag dict or None, e.g.
    {"rule": "TIDE_WINDOW", "severity": "flag", "message": "Shoreline taken at 1.9 m tide (limit 1.0 m)"}
"""

# TODO(M4): add rule functions and list them here:
#   station_exists, not_in_future, unit_and_range, tide_window, plausibility_vs_last, duplicate
RULES = []


def validate(obs: dict, tide: dict, history: list[dict]) -> list[dict]:
    """Run every rule. An empty list means the observation is clean."""
    return [flag for rule in RULES if (flag := rule(obs, tide, history))]
