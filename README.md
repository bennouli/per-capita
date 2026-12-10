# per capita

A data-only simulator of how wealth distribution develops in a population.

This repository is the Python runner. It holds no simulation code yet, only the project environment.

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
| Run the command-line entry point | `uv run per-capita` |
| Run the tests | `uv run pytest` |
| Check the code | `uv run ruff check` |
| Format the code | `uv run ruff format` |

## Layout

| Path | Purpose |
|---|---|
| `src/per_capita/` | The package. Simulation code goes here. |
| `src/per_capita/cli.py` | Command-line entry point, for local runs only. |
| `tests/` | Tests. |
| `out/` | Simulation output. Not tracked by git. |

## Constraint: must also run in the browser

The simulation code is meant to run unchanged in a browser under [Pyodide](https://pyodide.org/) later. Code inside `src/per_capita/`, apart from `cli.py`, therefore must not:

- use `threading`, `multiprocessing` or `subprocess`,
- open network connections,
- read or write files.

Reading configuration and writing output belong in `cli.py`.
