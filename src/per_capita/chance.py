"""Chances: how a baseline is shifted by impacts and converted to a tick length."""

from collections.abc import Iterable
from math import prod

_TICKS_PER_YEAR = {"day": 365, "week": 52, "month": 12, "year": 1}
TICK_LENGTHS = tuple(_TICKS_PER_YEAR)


def ticks_per_year(tick_length: str) -> int:
    try:
        return _TICKS_PER_YEAR[tick_length]
    except KeyError:
        known = ", ".join(_TICKS_PER_YEAR)
        raise ValueError(f"unknown tick length {tick_length!r}, expected one of: {known}") from None


def per_tick(yearly: float, ticks: int) -> float:
    """Convert a yearly chance so that `ticks` tries in a row give the yearly chance again."""
    return 1 - (1 - yearly) ** (1 / ticks)


def shifted(baseline: float, impacts: Iterable[float]) -> float:
    """Shift a baseline chance: every impact scales it, and it never exceeds certainty."""
    return min(1.0, baseline * prod(impacts))
