"""Checks on values read from a file (a recipe, its notes): shared, so that every part reads a number alike."""
from __future__ import annotations

import math


def is_number(value) -> bool:
    """A real number: not a truth value (which Python counts as one), and neither infinite nor NaN."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return isinstance(value, int) or math.isfinite(value)
