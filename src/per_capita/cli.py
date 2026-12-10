"""Command-line entry point. Local only: reading the config and writing the data happens here,
so the rest of the package stays free of file access and can run in the browser."""

import argparse
import csv
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from per_capita.config import config_schema, parse_config
from per_capita.measure import top_share
from per_capita.simulation import run
from per_capita.tables import CSV, Table, tables_schema


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="per-capita", description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, help="JSON file with settings; defaults otherwise")
    parser.add_argument("--out", type=Path, default=Path("out"), help="folder for the CSV files")
    parser.add_argument("--years", type=int, help="overrides the config")
    parser.add_argument("--seed", type=int, help="overrides the config")
    parser.add_argument("--schemas", type=Path, help="write the schema files here and stop")
    args = parser.parse_args(argv)
    if args.schemas:
        _write_json(args.schemas / "config.schema.json", config_schema())
        _write_json(args.schemas / "tables.json", tables_schema())
        return

    settings = json.loads(args.config.read_text()) if args.config else {}
    settings |= {
        name: getattr(args, name) for name in ("years", "seed") if getattr(args, name) is not None
    }
    try:
        config = parse_config(settings)
    except ValueError as error:
        raise SystemExit(f"invalid config: {error}") from None

    tables = run(config)
    _write_json(args.out / "tables.json", tables_schema())
    for name, table in tables.items():
        with (args.out / f"{name}.csv").open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(table.columns)
            writer.writerows([_cell(value) for value in row] for row in table.rows)
    print(_report(tables, config.years, args.out))


def _cell(value: Any) -> Any:
    """Checked by identity: as dictionary keys, True and False would also match 1 and 0."""
    if value is None:
        return CSV["empty"]
    if value is True:
        return CSV["true"]
    if value is False:
        return CSV["false"]
    return value


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def _report(tables: dict[str, Table], years: int, out: Path) -> str:
    world, individuals = tables["world"], tables["individuals"]
    first, last = (
        dict(zip(world.columns, row, strict=True)) for row in world.rows[:: len(world.rows) - 1]
    )
    tick, money = individuals.columns.index("tick"), individuals.columns.index("money")
    share = {
        when: top_share([row[money] for row in individuals.rows if row[tick] == at], 0.1)
        for when, at in (("start", first["tick"]), ("end", last["tick"]))
    }
    printed = sum(row[world.columns.index("printed")] for row in world.rows)
    return "\n".join(
        [
            f"{years} years, {last['tick']} ticks, {last['population']} individuals",
            f"ventures: {first['ventures']} at the start, {last['ventures']} at the end",
            f"money: {first['money_total']:,.0f} at the start, {last['money_total']:,.0f} at the"
            f" end, {printed:,.0f} printed",
            f"richest 10% hold {share['start']:.1%} of all money at the start,"
            f" {share['end']:.1%} at the end",
            f"data written to {out}/",
        ]
    )
