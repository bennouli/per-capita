"""Configuration: every baseline and every impact of a run. Validated on construction."""

from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Any

from per_capita.chance import ticks_per_year

# The rules and values an inhibitor can have an impact on.
IMPACTED = ("skill", "creativity", "hiring", "investor_funding", "starting_money")

_CHANCES = (
    "idea_chance",
    "investor_chance",
    "printing_chance",
    "job_change_chance",
    "wage_share",
    "capital_spend",
)
_AT_LEAST_ONE = ("years", "population", "starting_ventures")
_POSITIVE = ("lifetime", "venture_cost")
_NOT_NEGATIVE = (
    "living_cost",
    "starting_money",
    "starting_venture_capital",
    "lifetime_loss_below_living_cost",
    "reserve_years",
    "own_work_years",
)


@dataclass(frozen=True, slots=True)
class Inhibitor:
    """One factor of a background. `share` is the part of the starting population it applies to;
    `impacts` maps a name from IMPACTED to the multiplier it applies (1 leaves it unchanged)."""

    name: str
    share: float
    impacts: Mapping[str, float]

    def __post_init__(self) -> None:
        if not 0 <= self.share <= 1:
            raise ValueError(f"inhibitor {self.name!r}: share must be between 0 and 1")
        for target, multiplier in self.impacts.items():
            if target not in IMPACTED:
                known = ", ".join(IMPACTED)
                raise ValueError(
                    f"inhibitor {self.name!r}: unknown impact {target!r}, expected one of: {known}"
                )
            if multiplier < 0:
                raise ValueError(
                    f"inhibitor {self.name!r}: impact on {target} must not be negative"
                )


@dataclass(frozen=True, slots=True)
class Config:
    """All amounts and chances are per year unless stated otherwise."""

    seed: int = 1
    years: int = 50
    tick_length: str = "month"

    # Starting state
    population: int = 200
    starting_money: float = 12_000.0
    starting_ventures: int = 5
    starting_venture_capital: float = 0.0
    inhibitors: tuple[Inhibitor, ...] = ()

    # Individuals
    living_cost: float = 12_000.0
    lifetime: float = 100.0
    lifetime_loss_below_living_cost: float = 0.5  # years lost per year below living cost
    idea_chance: float = 0.05  # at creativity 1
    job_change_chance: float = 0.1
    reserve_years: float = 1.0  # years of living cost kept back; money above it is spare

    # Ventures
    venture_cost: float = 50_000.0  # once, per venture
    investor_chance: float = 0.5  # per attempt, at promise 1
    printing_chance: float = 0.1  # per attempt
    own_work_years: float = 1.0  # years of free time a founder can put in instead of money
    wage_share: float = 0.8  # part of revenue paid as wages; the rest goes to shareholders
    capital_spend: float = 0.2  # part of a venture's capital paid out as wages

    def __post_init__(self) -> None:
        ticks_per_year(self.tick_length)
        _check(self, _CHANCES, lambda v: 0 <= v <= 1, "must be between 0 and 1")
        _check(self, _AT_LEAST_ONE, lambda v: v >= 1, "must be at least 1")
        _check(self, _POSITIVE, lambda v: v > 0, "must be above 0")
        _check(self, _NOT_NEGATIVE, lambda v: v >= 0, "must not be negative")


def _check(config: Config, names: tuple[str, ...], valid, problem: str) -> None:
    for name in names:
        if not valid(getattr(config, name)):
            raise ValueError(f"{name} {problem}")


def parse_config(data: Mapping[str, Any]) -> Config:
    """Build a Config from plain data such as parsed JSON. Missing values take the default."""
    known = {field.name for field in fields(Config)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ValueError(f"unknown setting: {', '.join(unknown)}")
    values = dict(data)
    if "inhibitors" in values:
        values["inhibitors"] = tuple(_parse_inhibitor(item) for item in values["inhibitors"])
    return Config(**values)


def _parse_inhibitor(item: Mapping[str, Any]) -> Inhibitor:
    try:
        return Inhibitor(**item)
    except TypeError as error:
        raise ValueError(f"inhibitor {item.get('name', '?')!r}: {error}") from None
