"""Configuration: every baseline and every impact of a run.

Each setting is defined once, with its kind, limits and meaning. Both the checks on
construction and the JSON Schema are read from that definition."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from math import isfinite
from typing import Any

from per_capita.chance import TICK_LENGTHS

# What an inhibitor can have an impact on.
IMPACTED = {
    "skill": "Multiplies what becomes of the potential for skill.",
    "creativity": "Multiplies what becomes of the potential for creativity.",
    "hiring": "Multiplies the weight in a venture's wages.",
    "investor_funding": "Multiplies the chance that an investor funds this founder's venture.",
    "starting_money": "Multiplies the money at the start of the run.",
}

# Above this, sums of money stop being exact and can overflow.
_LARGEST = 1e12

_KINDS = {
    "integer": (int, "a whole number"),
    "number": ((int, float), "a number"),
    "string": (str, "text"),
}
_LIMITS = {
    "minimum": (lambda value, limit: value >= limit, "at least"),
    "maximum": (lambda value, limit: value <= limit, "at most"),
    "exclusiveMinimum": (lambda value, limit: value > limit, "above"),
}


def _check(name: str, value: Any, spec: Mapping[str, Any]) -> None:
    """Raise ValueError unless `value` is of the kind and within the limits `spec` states."""
    _check_kind(name, value, spec["type"])
    if "enum" in spec and value not in spec["enum"]:
        raise ValueError(f"{name} must be one of: {', '.join(spec['enum'])}")
    for limit, (holds, wording) in _LIMITS.items():
        if limit in spec and not holds(value, spec[limit]):
            raise ValueError(f"{name} must be {wording} {spec[limit]}, not {value!r}")


def _check_kind(name: str, value: Any, kind: str) -> None:
    python_type, wording = _KINDS[kind]
    if isinstance(value, bool) or not isinstance(value, python_type):
        raise ValueError(f"{name} must be {wording}, not {value!r}")
    if kind == "number" and not isfinite(value):
        raise ValueError(f"{name} must be a finite number, not {value!r}")


def _setting(kind: str, default: Any, description: str, **limits: Any) -> Any:
    return field(default=default, metadata={"type": kind, "description": description, **limits})


def _chance(default: float, description: str) -> Any:
    return _setting("number", default, description, minimum=0, maximum=1)


def _amount(default: float, description: str) -> Any:
    return _setting("number", default, description, minimum=0, maximum=_LARGEST)


_INHIBITOR = {
    "name": {
        "type": "string",
        "pattern": r"^[^+\s]([^+\n\r]*[^+\s])?$",
        "description": "What the inhibitor is called. Not empty, no + or line break, "
        "no space at either end.",
    },
    "share": {
        "type": "number",
        "minimum": 0,
        "maximum": 1,
        "description": "The chance that it applies to each individual of the starting population.",
    },
}
_IMPACT = {"type": "number", "minimum": 0, "maximum": 1e6}


@dataclass(frozen=True, slots=True)
class Inhibitor:
    """One factor of a background. `impacts` maps a name from IMPACTED to its multiplier;
    1 leaves the value unchanged."""

    name: str
    share: float
    impacts: Mapping[str, float]

    def __post_init__(self) -> None:
        _check("inhibitor name", self.name, _INHIBITOR["name"])
        if not re.fullmatch(_INHIBITOR["name"]["pattern"], self.name):
            raise ValueError(
                f"inhibitor name {self.name!r} must not be empty, contain + or a line break, "
                "or start or end with a space"
            )
        about = f"inhibitor {self.name!r}:"
        _check(f"{about} share", self.share, _INHIBITOR["share"])
        if not isinstance(self.impacts, Mapping):
            raise ValueError(f"{about} impacts must be a mapping of name to multiplier")
        for target, multiplier in self.impacts.items():
            if target not in IMPACTED:
                known = ", ".join(IMPACTED)
                raise ValueError(f"{about} unknown impact {target!r}, expected one of: {known}")
            _check(f"{about} impact on {target}", multiplier, _IMPACT)


@dataclass(frozen=True, slots=True)
class Config:
    """All amounts and chances are per year unless stated otherwise."""

    seed: int = _setting(
        "integer", 1, "Random seed. The same settings and seed give the same data.", minimum=0
    )
    years: int = _setting("integer", 50, "Length of the run in years.", minimum=1)
    tick_length: str = _setting("string", "month", "Length of one tick.", enum=list(TICK_LENGTHS))

    # Starting state
    population: int = _setting("integer", 200, "Number of individuals.", minimum=1)
    starting_money: float = _amount(12_000.0, "Money of each individual at the start.")
    starting_ventures: int = _setting(
        "integer", 5, "Ventures that exist at the start, each owned by one individual.", minimum=1
    )
    starting_venture_capital: float = _amount(0.0, "Money each starting venture holds.")
    inhibitors: tuple[Inhibitor, ...] = field(
        default=(),
        metadata={
            "type": "array",
            "description": "The factors a background can consist of. Several can apply at once. "
            "Names must be unique.",
        },
    )

    # Individuals
    living_cost: float = _amount(12_000.0, "What every individual has to spend, per year.")
    lifetime: float = _setting("number", 100.0, "Years of life.", exclusiveMinimum=0, maximum=1000)
    lifetime_loss_below_living_cost: float = _amount(
        0.5, "Years of life lost per year spent below the living cost."
    )
    idea_chance: float = _chance(0.05, "Chance per year of having an idea, at creativity 1.")
    job_change_chance: float = _chance(0.1, "Chance per year of changing employer.")
    reserve_years: float = _amount(
        1.0, "Years of living cost an individual keeps back. Money above it is spare."
    )

    # Ventures
    venture_cost: float = _setting(
        "number",
        50_000.0,
        "What a venture costs to start, once.",
        exclusiveMinimum=0,
        maximum=_LARGEST,
    )
    investor_chance: float = _chance(
        0.5, "Chance per attempt that an investor funds a venture, at promise 1."
    )
    printing_chance: float = _chance(
        0.1, "Chance per attempt that money is printed for what is still missing."
    )
    own_work_years: float = _amount(
        1.0, "Years of free time a founder can put into a venture in place of money."
    )
    wage_share: float = _chance(
        0.8, "Part of a venture's revenue paid as wages. The rest goes to its shareholders."
    )
    capital_spend: float = _chance(0.2, "Part of a venture's capital paid out as wages, per year.")

    def __post_init__(self) -> None:
        for setting in fields(self):
            if setting.name != "inhibitors":
                _check(setting.name, getattr(self, setting.name), setting.metadata)
        names = [inhibitor.name for inhibitor in self.inhibitors]
        for name in names:
            if names.count(name) > 1:
                raise ValueError(f"inhibitors: {name!r} more than once")


def parse_config(data: Mapping[str, Any]) -> Config:
    """Build a Config from plain data such as parsed JSON. Missing values take the default."""
    known = {setting.name for setting in fields(Config)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ValueError(f"unknown setting: {', '.join(unknown)}")
    values = dict(data)
    for setting in fields(Config):
        value = values.get(setting.name)
        if (
            setting.metadata["type"] == "integer"
            and isinstance(value, float)
            and value.is_integer()
        ):
            values[setting.name] = int(value)
    if "inhibitors" in values:
        values["inhibitors"] = _parse_inhibitors(values["inhibitors"])
    return Config(**values)


def _parse_inhibitors(items: Any) -> tuple[Inhibitor, ...]:
    if not isinstance(items, list | tuple) or not all(isinstance(i, Mapping) for i in items):
        raise ValueError("inhibitors must be a list of objects with name, share and impacts")
    return tuple(_parse_inhibitor(item) for item in items)


def _parse_inhibitor(item: Mapping[str, Any]) -> Inhibitor:
    about = f"inhibitor {item.get('name', '?')!r}:"
    expected = {"name", "share", "impacts"}
    if missing := sorted(expected - item.keys()):
        raise ValueError(f"{about} {', '.join(missing)} is missing")
    if unknown := sorted(item.keys() - expected):
        raise ValueError(f"{about} unknown field {', '.join(unknown)}")
    return Inhibitor(**item)


def config_schema() -> dict[str, Any]:
    """The JSON Schema of a configuration, read from the same definitions as the checks."""
    properties = {
        setting.name: {**setting.metadata, "default": setting.default} for setting in fields(Config)
    }
    properties["inhibitors"] |= {"default": [], "items": _inhibitor_schema()}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "per capita configuration",
        "description": Config.__doc__,
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
    }


def _inhibitor_schema() -> dict[str, Any]:
    impacts = {target: {**_IMPACT, "description": text} for target, text in IMPACTED.items()}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["name", "share", "impacts"],
        "properties": {
            **_INHIBITOR,
            "impacts": {
                "type": "object",
                "description": "Multipliers by what they apply to. 1 changes nothing.",
                "additionalProperties": False,
                "properties": impacts,
            },
        },
    }
