"""Unit normalisation: every length is stored in metres.

Owner: M2
"""


def to_metres(value: float, unit: str) -> float | None:
    """Convert a length to metres. Return None for an unknown unit (never guess).

    TODO(M2): support m, metre(s), meter(s), cm, mm, ft; reject anything else.
    """
    return value if unit == "m" else None
