"""First readings of the recorded data. How the data is best interpreted is still open."""

from collections.abc import Sequence
from math import ceil


def top_share(money: Sequence[float], fraction: float) -> float:
    """The part of all money held by the richest `fraction` of holders (at least one)."""
    total = sum(money)
    if not total:
        return 0.0
    count = max(1, ceil(len(money) * fraction))
    return sum(sorted(money, reverse=True)[:count]) / total
