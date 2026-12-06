"""Normalise length units. We store all measurements in metres.


"""

# Common ways people say or write each unit.
_ALIASES = {
    "m": "m",
    "metre": "m",
    "metres": "m",
    "meter": "m",
    "meters": "m",
    "mtr": "m",
    "mtrs": "m",
    "cm": "cm",
    "centimetre": "cm",
    "centimetres": "cm",
    "centimeter": "cm",
    "centimeters": "cm",
    "mm": "mm",
    "millimetre": "mm",
    "millimetres": "mm",
    "millimeter": "mm",
    "millimeters": "mm",
    "ft": "ft",
    "foot": "ft",
    "feet": "ft",
}
_TO_METRES = {"m": 1.0, "cm": 0.01, "mm": 0.001, "ft": 0.3048}

# The regex tries longer spellings first.
UNIT_WORDS = sorted(_ALIASES, key=len, reverse=True)


def normalise_unit(word: str | None) -> str | None:
    """Map 'Metres' to 'm', 'centimeters' to 'cm', and unknown units to None."""
    return _ALIASES.get(word.strip().lower()) if word else None


def to_metres(value: float, unit: str) -> float | None:
    """Convert a measurement to metres, returning None if the unit is unknown."""
    factor = _TO_METRES.get(normalise_unit(unit) or "")
    return None if factor is None else round(value * factor, 3)
