"""How years are written in what the program prints: the Western calendar (西元), or the Republic's (民國).

The program's own words (the sources under a map) are written in Western years, each followed by 年:
"2025 年 3 月版", "1991–2020 年月平均", "2024–2026 年版". `written` turns those into the user's choice. An
agency's edition code ("1140318 版") has no 年 after it and is left as it is; so is anything the user typed.
"""
from __future__ import annotations

import re

WESTERN, MINGUO = "western", "minguo"
CHOICES = (WESTERN, MINGUO)
FIRST_MINGUO_YEAR = 1912                       # 民國元年
# A year of four digits, or a span of two, followed by 年 (with or without a space): never part of a longer number.
YEARS = re.compile(r"(?<!\d)(\d{4})(?:–(\d{4}))?(?!\d)(?=\s?年)")


def _minguo(match: re.Match) -> str:
    first, last = int(match.group(1)), match.group(2)
    if first < FIRST_MINGUO_YEAR:
        return match.group(0)
    span = f"{first - FIRST_MINGUO_YEAR + 1}" + (f"–{int(last) - FIRST_MINGUO_YEAR + 1}" if last else "")
    return f"民國 {span}"


def written(text: str, choice: str) -> str:
    """`text` with its years as `choice` writes them."""
    return YEARS.sub(_minguo, text) if choice == MINGUO else text
