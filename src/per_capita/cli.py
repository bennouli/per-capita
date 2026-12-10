"""Command-line entry point. Local only; the browser will call the package directly."""

from per_capita import __version__


def main() -> None:
    print(f"per-capita {__version__}: environment ready, no simulation yet.")
