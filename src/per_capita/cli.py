"""Command-line entry point. Local only: reading the config and writing the data happens here,
so the rest of the package stays free of file access and can run in the browser."""

import argparse
import csv
import json
import os
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from per_capita import __version__
from per_capita.config import Config, config_schema, parse_config
from per_capita.measure import top_share
from per_capita.simulation import run
from per_capita.tables import CSV, SCHEMA_VERSION, Table, tables_schema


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

    settings = _read_settings(args.config) if args.config else {}
    settings |= {
        name: getattr(args, name) for name in ("years", "seed") if getattr(args, name) is not None
    }
    try:
        config = parse_config(settings)
    except ValueError as error:
        raise SystemExit(f"invalid config: {error}") from None

    _prepare(args.out)
    tables = run(config)
    _write_json(args.out / "run.json", _run_record(config))
    _write_json(args.out / "tables.json", tables_schema())
    for name, table in tables.items():
        with (args.out / f"{name}.csv").open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(table.columns)
            writer.writerows([_cell(value) for value in row] for row in table.rows)
    print(_report(tables, config.years, args.out))


def _read_settings(path: Path) -> dict:
    try:
        settings = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise SystemExit(f"cannot read config {path}: {error}") from None
    if not isinstance(settings, dict):
        raise SystemExit(f"invalid config: {path} must hold a JSON object of settings")
    return settings


def _prepare(out: Path) -> None:
    """Make sure the output folder can be written to before any time is spent on the run."""
    try:
        out.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise SystemExit(f"cannot write to {out}: {error}") from None
    if not os.access(out, os.W_OK):
        raise SystemExit(f"cannot write to {out}: permission denied")


def _run_record(config: Config) -> dict:
    """What produced the data. The config part can be used as a config file again."""
    return {
        "per_capita_version": __version__,
        "tables_version": SCHEMA_VERSION,
        "config": asdict(config),
    }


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
            f"richest 10% of individuals hold {share['start']:.1%} of individuals' money"
            f" at the start, {share['end']:.1%} at the end",
            f"data written to {out}/",
        ]
    )
