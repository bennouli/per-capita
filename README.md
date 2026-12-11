# per capita

A data-only simulator of how wealth distribution develops in a population.

This repository is the Python runner. It holds a first working prototype of the simulation.

## Requirements

- [uv](https://docs.astral.sh/uv/)
- Python 3.14 (uv installs it if missing)

## Setup

```sh
uv sync
```

## Commands

| Task | Command |
|---|---|
| Run a simulation with the defaults | `uv run per-capita` |
| Run with your own settings | `uv run per-capita --config my.json --out out/my` |
| Run the tests | `uv run pytest` |
| Check the code | `uv run ruff check` |
| Format the code | `uv run ruff format` |

## Layout

| Path | Purpose |
|---|---|
| `src/per_capita/config.py` | Every setting of a run, defined once with kind, limits and default. |
| `src/per_capita/tables.py` | Every recorded table and column, defined once. |
| `schemas/` | The generated schema files for settings and tables. |
| `src/per_capita/chance.py` | How a baseline is shifted by impacts and converted to the tick length. |
| `src/per_capita/simulation.py` | The rules. `run(config)` returns all recorded data. |
| `src/per_capita/measure.py` | First readings of the data. |
| `src/per_capita/cli.py` | Command-line entry point, for local runs only. |
| `tests/` | Tests. |
| `GLOSSARY.md` | The terms the code uses. |
| `out/` | Simulation output. Not tracked by git. |

## Running a simulation

```sh
uv run per-capita --years 50 --seed 1
```

This writes one CSV file per table into `out/` and prints a short summary. The same settings and seed always give the same data. Each individual's potential, starting age and background are drawn independently of everything else, so two runs with the same seed start with the same people even when other settings differ.

Settings come from a JSON file. Any setting left out keeps its default. Every setting, with its kind, limits, default and meaning, is in `schemas/config.schema.json`. All amounts and chances are per year and are converted to the tick length.

A setting that is misspelt, of the wrong kind or out of range stops the run with a message naming it. So does a config file that cannot be read or an output folder that cannot be written to, before the simulation starts.

```json
{
  "years": 50,
  "tick_length": "month",
  "population": 200,
  "printing_chance": 0.1,
  "inhibitors": [
    {"name": "low family means", "share": 0.4, "impacts": {"starting_money": 0.1, "investor_funding": 0.5}},
    {"name": "minority origin", "share": 0.2, "impacts": {"hiring": 0.7, "investor_funding": 0.6}}
  ]
}
```

An inhibitor applies to each individual of the starting population with the chance given as `share`, so the part it really reaches varies a little, more so in a small population. An individual can have several. Names must be unique and must not contain `+`. Each impact is a multiplier on one of: `skill`, `creativity`, `hiring`, `investor_funding`, `starting_money`. The numbers above are made up to show the format; they are not taken from data.

### What is recorded

Every table has one row per item per tick, starting with tick 0, the state before anything happens.

| File | One row per | Holds |
|---|---|---|
| `world.csv` | tick | population, number of ventures, deaths, money printed, total money |
| `individuals.csv` | individual and tick | background, age, lifetime, potential, skill, creativity, money, employer, wage, dividend, spending, whether below living cost |
| `ventures.csv` | venture and tick | founder, promise, capital, employees, revenue, wages and dividends paid |
| `shares.csv` | shareholding and tick | venture, holder, share |
| `attempts.csv` | attempt to start a venture | founder, promise, where the funding came from, whether it started |

Every column, with its kind, unit, meaning and whether it can be empty, is in `schemas/tables.json`. Each run writes a copy as `tables.json` next to its CSV files, with a version number that is raised whenever the tables change. Each run also writes `run.json`: the tool version and the complete settings it ran with, including the seed. Its `config` part can be used as a config file to repeat the run. In the CSV files an empty cell means no value, and true/false is written as `true` and `false`.

### Schemas

| File | Describes | Format |
|---|---|---|
| `schemas/config.schema.json` | The settings | JSON Schema, draft 2020-12 |
| `schemas/tables.json` | The recorded tables and columns | A plain list per table: name, type, unit, nullable, description |

Both files are generated from the definitions in `config.py` and `tables.py`, which are also what the code checks against. After changing a setting or a column, regenerate them; a test fails if they are out of date.

```sh
uv run per-capita --schemas schemas
```

### What happens in a tick

1. Everyone ages. Whoever reaches the end of their lifetime dies.
2. Individuals have ideas, by a chance that grows with creativity, and try to turn each into a venture.
3. Some individuals change jobs.
4. Everyone spends the living cost, or all they have if that is less. Whoever cannot pay in full loses some lifetime.
5. That spending is the ventures' revenue. Each venture pays wages to its employees and the rest to its shareholders.
6. Everything is recorded.

A venture starts only if its whole cost is covered: by the founder's spare money, then the founder's own work in free time, then an investor, then printed money. The investor says yes by a chance shifted by the idea's promise and the founder's background. Printing has its own chance.

### Placeholders

The design leaves these open. The prototype needs an answer to run, so each has the simplest one that keeps the money accounting closed. None of them is a decision.

| Open question | Placeholder in the prototype |
|---|---|
| Children and inheritance | Each death is replaced by one child with the parent's background, money and shares. The population stays constant. |
| How several factors combine | Each impact multiplies the baseline. |
| How spending is split between ventures | In proportion to the number of employees. |
| Wage level | A venture pays a fixed part of its revenue as wages (`wage_share`), split between employees by skill times the hiring impact. |
| Hiring | Everyone is employed. Individuals join a venture at random and change at random. The hiring impact only shifts the wage. |
| Jobs per venture | No limit. |
| Venture life | Ventures never close. |
| Payout | Everything left after wages goes to the shareholders in every tick. |
| What a venture does with its funding | It pays it out as wages over time (`capital_spend`). This is how printed money reaches individuals. |
| How much a founder puts in | All money above a reserve of one year of living cost (`reserve_years`). |
| Investors | One investor per venture, drawn by how much spare money they have. |
| Starting state | Equal starting money, shifted by background. Ages spread evenly. Starting ventures each owned by one random individual. |
| Skill and creativity over a lifetime | Fixed at spawn. |
| Inflation, products, the state, education | Not in the prototype. |

## Constraint: must also run in the browser

The simulation code is meant to run unchanged in a browser under [Pyodide](https://pyodide.org/) later. Code inside `src/per_capita/`, apart from `cli.py`, therefore must not:

- use `threading`, `multiprocessing` or `subprocess`,
- open network connections,
- read or write files.

Reading configuration and writing output belong in `cli.py`.
