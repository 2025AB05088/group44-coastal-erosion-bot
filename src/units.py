"""Unit normalisation: every length is stored in metres.

Owner: M2
"""
# Spoken/written forms -> canonical unit
_ALIASES = {
    "m": "m", "metre": "m", "metres": "m", "meter": "m", "meters": "m", "mtr": "m", "mtrs": "m",
    "cm": "cm", "centimetre": "cm", "centimetres": "cm", "centimeter": "cm", "centimeters": "cm",
    "mm": "mm", "millimetre": "mm", "millimetres": "mm", "millimeter": "mm", "millimeters": "mm",
    "ft": "ft", "foot": "ft", "feet": "ft",
}
_TO_METRES = {"m": 1.0, "cm": 0.01, "mm": 0.001, "ft": 0.3048}

UNIT_WORDS = sorted(_ALIASES, key=len, reverse=True)  # longest first, for regex alternation


def normalise_unit(word: str | None) -> str | None:
    """'Metres' -> 'm', 'centimeters' -> 'cm'. Unknown -> None."""
    return _ALIASES.get(word.strip().lower()) if word else None


def to_metres(value: float, unit: str) -> float | None:
    """Convert a value to metres. Returns None for an unknown unit (never guesses)."""
    factor = _TO_METRES.get(normalise_unit(unit) or "")
    return None if factor is None else round(value * factor, 3)
