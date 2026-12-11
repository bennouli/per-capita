import csv
import json

import pytest

from per_capita.cli import main

TABLES = ["attempts", "individuals", "shares", "ventures", "world"]
BOM = "\ufeff"


def write_config(tmp_path, **settings):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"population": 20, "years": 2, **settings}))
    return path


def test_a_run_writes_one_file_per_table(tmp_path, capsys):
    out = tmp_path / "out"
    main(["--config", str(write_config(tmp_path)), "--out", str(out)])
    assert sorted(path.stem for path in out.glob("*.csv")) == TABLES
    with (out / "individuals.csv").open() as file:
        records = list(csv.DictReader(file))
    assert len(records) == 20 * (2 * 12 + 1)
    assert records[0]["tick"] == "0"
    assert float(records[0]["money"]) == 12_000.0


def test_a_run_reports_how_money_is_spread_at_the_start_and_the_end(tmp_path, capsys):
    main(["--config", str(write_config(tmp_path)), "--out", str(tmp_path / "out")])
    report = capsys.readouterr().out
    assert "2 years" in report
    assert "richest 10% of individuals hold 10.0% of individuals' money at the start" in report
    assert "at the end" in report


def test_without_a_config_file_the_defaults_run(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    main(["--years", "1"])
    assert (tmp_path / "out" / "world.csv").exists()
    assert "1 years" in capsys.readouterr().out


def test_an_invalid_config_ends_with_a_readable_message(tmp_path):
    with pytest.raises(SystemExit, match="population"):
        main(["--config", str(write_config(tmp_path, population=0))])


def test_running_again_into_the_same_nested_folder_gives_the_same_files(tmp_path, capsys):
    out = tmp_path / "runs" / "first"
    arguments = ["--config", str(write_config(tmp_path)), "--out", str(out), "--seed", "7"]
    main(arguments)
    first = {path.name: path.read_text() for path in out.iterdir()}
    main(arguments)
    assert {path.name: path.read_text() for path in out.iterdir()} == first


def test_help_says_what_the_command_is(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "Command-line entry point" in capsys.readouterr().out


def test_a_run_writes_the_description_of_its_tables_next_to_them(tmp_path, capsys):
    from per_capita.tables import tables_schema

    out = tmp_path / "out"
    main(["--config", str(write_config(tmp_path)), "--out", str(out)])
    assert json.loads((out / "tables.json").read_text()) == tables_schema()


def test_csv_writes_empty_and_true_false_as_the_description_says(tmp_path, capsys):
    out = tmp_path / "out"
    main(["--config", str(write_config(tmp_path, starting_money=0)), "--out", str(out)])
    with (out / "individuals.csv").open() as file:
        records = list(csv.DictReader(file))
    assert records[0]["parent"] == ""
    assert records[0]["below_living_cost"] == "false"
    assert records[-1]["below_living_cost"] == "true"
    csv_rules = json.loads((out / "tables.json").read_text())["csv"]
    assert csv_rules == {"empty": "", "true": "true", "false": "false"}


def test_the_schemas_can_be_written_without_running_anything(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    main(["--schemas", "schemas"])
    main(["--schemas", "deep/er/schemas"])
    assert (tmp_path / "deep" / "er" / "schemas" / "tables.json").exists()
    assert sorted(p.name for p in (tmp_path / "schemas").iterdir()) == [
        "config.schema.json",
        "tables.json",
    ]
    assert not (tmp_path / "out").exists()
    schema = json.loads((tmp_path / "schemas" / "config.schema.json").read_text())
    assert "population" in schema["properties"]


def test_a_zero_on_the_command_line_is_not_ignored(tmp_path):
    with pytest.raises(SystemExit, match="years must be at least 1"):
        main(["--years", "0", "--out", str(tmp_path / "out")])


@pytest.mark.parametrize("content", ["", "{", '{"years": 1,}', "[1]", "null", '"text"', "5"])
def test_a_config_file_that_is_not_a_json_object_ends_with_a_readable_message(tmp_path, content):
    path = tmp_path / "broken.json"
    path.write_text(content)
    with pytest.raises(SystemExit, match="broken.json"):
        main(["--config", str(path), "--out", str(tmp_path / "out")])


def test_a_config_file_that_cannot_be_read_ends_with_a_readable_message(tmp_path):
    for path in (tmp_path / "missing.json", tmp_path):
        with pytest.raises(SystemExit, match="cannot read config"):
            main(["--config", str(path), "--out", str(tmp_path / "out")])
    binary = tmp_path / "binary.json"
    binary.write_bytes(b"\xff\xfe\x00\x01")
    with pytest.raises(SystemExit, match="binary.json"):
        main(["--config", str(binary), "--out", str(tmp_path / "out")])


def test_a_config_file_with_a_byte_order_mark_works(tmp_path, capsys):
    path = tmp_path / "config.json"
    path.write_text(BOM + '{"population": 5, "years": 1}', encoding="utf-8")
    main(["--config", str(path), "--out", str(tmp_path / "out")])
    assert "5 individuals" in capsys.readouterr().out


def test_an_output_path_that_cannot_be_used_stops_before_anything_runs(tmp_path, monkeypatch):
    def must_not_run(config):
        raise AssertionError("the simulation ran")

    monkeypatch.setattr("per_capita.cli.run", must_not_run)
    taken = tmp_path / "taken"
    taken.write_text("a file, not a folder")
    with pytest.raises(SystemExit, match="cannot write to .*taken"):
        main(["--out", str(taken)])
    with pytest.raises(SystemExit, match="cannot write to"):
        main(["--out", str(taken / "below")])


def test_a_run_records_the_settings_that_produced_it(tmp_path, capsys):
    out = tmp_path / "out"
    inhibitors = [{"name": "x", "share": 0.5, "impacts": {"skill": 0.5}}]
    main(["--config", str(write_config(tmp_path, inhibitors=inhibitors)), "--out", str(out)])
    main(
        [
            "--config",
            str(write_config(tmp_path, inhibitors=inhibitors)),
            "--out",
            str(out),
            "--seed",
            "9",
        ]
    )
    record = json.loads((out / "run.json").read_text())
    assert record["config"]["seed"] == 9
    assert record["config"]["population"] == 20
    assert record["config"]["living_cost"] == 12_000.0
    assert record["config"]["inhibitors"] == inhibitors
    assert record["per_capita_version"] and record["tables_version"]
    again = tmp_path / "again.json"
    again.write_text(json.dumps(record["config"]))
    main(["--config", str(again), "--out", str(tmp_path / "out2")])
    assert (tmp_path / "out2" / "world.csv").read_text() == (out / "world.csv").read_text()
