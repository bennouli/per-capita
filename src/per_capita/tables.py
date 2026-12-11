"""The recorded data: every table and column, defined once with its kind, unit and meaning."""

from dataclasses import dataclass, field
from typing import Any

# Raised whenever a table or column is added, removed, renamed or changes its meaning.
SCHEMA_VERSION = 2

# How the kinds are written in CSV files. Numbers are written as they are.
CSV = {"empty": "", "true": "true", "false": "false"}


@dataclass(frozen=True, slots=True)
class Column:
    name: str
    type: str  # integer, number, boolean or string
    description: str
    unit: str | None = None
    nullable: bool = False


@dataclass(frozen=True, slots=True)
class Table:
    schema: tuple[Column, ...]
    rows: list[tuple] = field(default_factory=list)

    @property
    def columns(self) -> tuple[str, ...]:
        return tuple(column.name for column in self.schema)

    def add(self, **values: Any) -> None:
        """Add one row. It must give a value for exactly the columns of this table."""
        if values.keys() != set(self.columns):
            wrong = sorted(values.keys() ^ set(self.columns))
            raise ValueError(f"row does not match the columns, check: {', '.join(wrong)}")
        self.rows.append(tuple(values[name] for name in self.columns))


def _money(name: str, description: str, per_tick: bool = False) -> Column:
    return Column(name, "number", description, "money per tick" if per_tick else "money")


def _id(name: str, description: str, nullable: bool = False) -> Column:
    return Column(name, "integer", description, nullable=nullable)


_TICK = Column("tick", "integer", "The tick the row describes. 0 is the state before the first.")
_BETWEEN_0_AND_1 = "from 0 to 1"

TABLES: dict[str, tuple[str, tuple[Column, ...]]] = {
    "world": (
        "One row per tick: totals of the whole simulation.",
        (
            _TICK,
            Column("year", "number", "Time since the start.", "years"),
            Column("population", "integer", "Individuals alive."),
            Column("ventures", "integer", "Ventures that exist."),
            Column("deaths", "integer", "Individuals who died in this tick."),
            _money("printed", "Money created in this tick."),
            _money("money_total", "All money held by individuals and ventures."),
        ),
    ),
    "individuals": (
        "One row per living individual per tick.",
        (
            _TICK,
            _id("id", "The individual. Ids are shared with ventures and never reused."),
            _id(
                "parent",
                "The individual this one replaced. Empty for the starting population.",
                True,
            ),
            Column(
                "background",
                "string",
                "Names of the inhibitors that apply, joined by +. Empty if none applies.",
                nullable=True,
            ),
            Column("age", "number", "Age.", "years"),
            Column(
                "lifetime",
                "number",
                "Age at which the individual dies. Once the age has reached it, "
                "this row is the individual's last.",
                "years",
            ),
            Column("skill_potential", "number", "Potential for skill.", _BETWEEN_0_AND_1),
            Column("creativity_potential", "number", "Potential for creativity.", _BETWEEN_0_AND_1),
            Column("skill", "number", "Skill potential after the background's impact."),
            Column("creativity", "number", "Creativity potential after the background's impact."),
            _money("money", "Money held at the end of the tick."),
            _id("employer", "The venture the individual works for."),
            _money("wage", "Wage received in this tick.", per_tick=True),
            _money("dividend", "Received as a shareholder in this tick.", per_tick=True),
            _money("spent", "Spent on the living cost in this tick.", per_tick=True),
            Column("below_living_cost", "boolean", "Could not pay the full living cost this tick."),
        ),
    ),
    "ventures": (
        "One row per venture per tick.",
        (
            _TICK,
            _id("id", "The venture."),
            _id("founder", "The individual who started it. May no longer be alive."),
            Column("promise", "number", "How good the idea looked.", _BETWEEN_0_AND_1),
            _money("capital", "Money the venture holds at the end of the tick."),
            Column("employees", "integer", "Individuals working for it in this tick."),
            _money("revenue", "Living-cost spending it took in this tick.", per_tick=True),
            _money("wages_paid", "Wages it paid in this tick.", per_tick=True),
            _money(
                "dividends_paid", "What it paid to its shareholders in this tick.", per_tick=True
            ),
        ),
    ),
    "shares": (
        "One row per shareholding per tick. The shares of a venture add up to 1.",
        (
            _TICK,
            _id("venture", "The venture."),
            _id("holder", "The individual who holds the share."),
            Column("share", "number", "The part of the venture held.", _BETWEEN_0_AND_1),
        ),
    ),
    "attempts": (
        "One row per attempt to turn an idea into a venture.",
        (
            Column("tick", "integer", "The tick of the attempt."),
            _id("founder", "The individual with the idea."),
            Column("promise", "number", "How good the idea looks.", _BETWEEN_0_AND_1),
            _money("own_money", "What the founder could pay from spare money."),
            _money("own_work", "What the founder could add by working in free time."),
            _id("investor", "The individual who agreed to invest. Empty if no one did.", True),
            _money("invested", "What the investor would pay."),
            _money("printed", "What would be printed."),
            Column(
                "started", "boolean", "Whether the whole cost was covered and the venture began."
            ),
            _id("venture", "The venture that began. Empty if none did.", True),
        ),
    ),
}


def new_tables() -> dict[str, Table]:
    return {name: Table(columns) for name, (_, columns) in TABLES.items()}


def tables_schema() -> dict[str, Any]:
    """A description of every table and column, as plain data."""
    return {
        "version": SCHEMA_VERSION,
        "csv": CSV,
        "tables": {
            name: {
                "description": description,
                "columns": [
                    {
                        "name": column.name,
                        "type": column.type,
                        "unit": column.unit,
                        "nullable": column.nullable,
                        "description": column.description,
                    }
                    for column in columns
                ],
            }
            for name, (description, columns) in TABLES.items()
        },
    }
