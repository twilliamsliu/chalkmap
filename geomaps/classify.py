"""Sorting numbers into classes for a graduated-colour map: where the classes divide, and what to call them.

A class holds the values from its lower bound up to, not including, the next: with breaks 200 and 500,
199.9 is in the first class, 200 in the second, 500 in the third.
"""
from __future__ import annotations

import math

METHODS = ("manual", "equal", "quantile", "natural")
MIN_CLASSES, MAX_CLASSES = 2, 7
SIGNIFICANT = 3                                # digits kept when a break has to be rounded


def class_of(value: float, breaks: list) -> int:
    """The class a value falls in, counting from 0 for the lowest."""
    return sum(value >= bound for bound in breaks)


def rounded(value: float, digits: int = SIGNIFICANT) -> float:
    """`value` to that many significant digits; a whole number comes back as an int."""
    if value == 0 or not math.isfinite(value):
        return 0
    places = digits - 1 - math.floor(math.log10(abs(value)))
    out = round(value, places)
    return int(out) if out == int(out) else out


def round_between(low: float, high: float) -> float:
    """The roundest number above `low` and no greater than `high`: a break there divides the same
    values as one at `high`, and reads better in a legend."""
    if high == 0:
        return 0
    for places in range(-int(math.floor(math.log10(abs(high)))), 12):
        step = 10.0 ** -places
        candidate = math.floor(high / step) * step
        if candidate > low:
            out = round(candidate, max(places, 0))
            return int(out) if out == int(out) else out
    return high


def _starts(ordered: list, starts: list) -> list:
    """Breaks from where each class after the first begins in the sorted values: a round number between
    the class below's largest value and this class's smallest. Classes that would be empty are dropped."""
    breaks = []
    for at in starts:
        if 0 < at < len(ordered) and ordered[at] > ordered[at - 1]:
            bound = round_between(ordered[at - 1], ordered[at])
            if not breaks or bound > breaks[-1]:
                breaks.append(bound)
    return breaks


def equal(values: list, classes: int) -> list:
    """Classes of equal width from the smallest value to the largest."""
    low, high = min(values), max(values)
    if low == high:
        return []
    found = [rounded(low + (high - low) * step / classes) for step in range(1, classes)]
    return sorted({bound for bound in found if low < bound <= high})


def quantile(values: list, classes: int) -> list:
    """Classes holding as nearly the same number of values as their ties allow."""
    ordered = sorted(values)
    return _starts(ordered, [math.ceil(len(ordered) * step / classes) for step in range(1, classes)])


def natural(values: list, classes: int) -> list:
    """Natural breaks (Fisher-Jenks): the division into classes whose values lie closest to their own class's mean."""
    ordered = sorted(values)
    count = len(ordered)
    classes = min(classes, len(set(ordered)))
    if classes < 2:
        return []
    middle = sum(ordered) / count              # worked about the mean: large figures close together keep their differences
    sums, squares = [0.0], [0.0]
    for value in (v - middle for v in ordered):
        sums.append(sums[-1] + value)
        squares.append(squares[-1] + value * value)

    def spread(first: int, last: int) -> float:       # sum of squared deviations of ordered[first:last + 1]
        total, number = sums[last + 1] - sums[first], last + 1 - first
        return squares[last + 1] - squares[first] - total * total / number

    # cost[k][i]: the least spread of the first i + 1 values in k + 1 classes; begins[k][i]: where its last class starts
    cost = [[spread(0, i) for i in range(count)]]
    begins = [[0] * count]
    for k in range(1, classes):
        row, where = [math.inf] * count, [0] * count
        for i in range(k, count):
            for start in range(k, i + 1):
                total = cost[k - 1][start - 1] + spread(start, i)
                if total < row[i]:
                    row[i], where[i] = total, start
        cost.append(row)
        begins.append(where)
    starts, last = [], count - 1
    for k in range(classes - 1, 0, -1):
        starts.append(begins[k][last])
        last = begins[k][last] - 1
    return _starts(ordered, sorted(starts))


def breaks(values: list, method: str, classes: int, manual: list) -> list:
    """Where the classes divide, lowest first. Fewer than `classes` - 1 when the values do not fill that many classes."""
    if method == "manual":
        return list(manual)
    if not values:
        return []
    return {"equal": equal, "quantile": quantile, "natural": natural}[method](values, classes)


def written(value: float) -> str:
    """A number as a legend shows it: thousands separated, no trailing zeros."""
    if value == int(value):
        return f"{int(value):,}"
    text = f"{value:,.6f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def labels(bounds: list) -> list:
    """What to call each class. Divided at whole numbers they read "200 – 499", the way a textbook legend does,
    whether or not the figures are whole: one of 499.6 is drawn in that class. Divided anywhere else they read
    "1.5 – 未滿 2.5", there being no last number below 2.5 to name."""
    if not bounds:
        return ["全部"]
    whole = all(number == int(number) for number in bounds)
    out = [f"未滿 {written(bounds[0])}"]
    for low, high in zip(bounds, bounds[1:]):
        out.append(f"{written(low)} – {written(high - 1)}" if whole else f"{written(low)} – 未滿 {written(high)}")
    return [*out, f"{written(bounds[-1])} 以上"]
