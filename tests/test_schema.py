import json
from dataclasses import asdict, fields
from pathlib import Path

import jsonschema
import pytest
from test_config import WRONGLY_TYPED

from per_capita.config import IMPACTED, Config, config_schema, parse_config
from per_capita.simulation import run
from per_capita.tables import SCHEMA_VERSION, TABLES, Column, Table, tables_schema

SCHEMAS = Path(__file__).parent.parent / "schemas"
OUT_OF_RANGE = [
    {"populaton": 5},
    {"population": 0},
    {"venture_cost": 0},
    {"living_cost": -1},
    {"tick_length": "fortnight"},
    {"printing_chance": 1.5},
    {"inhibitors": [{"name": "x", "share": 2, "impacts": {}}]},
    {"inhibitors": [{"name": "x", "share": 1, "impacts": {"luck": 1}}]},
    {"inhibitors": [{"name": "x", "share": 1, "impacts": {"skill": -1}}]},
    {"inhibitors": [{"name": "x", "share": 1}]},
]


def test_the_config_schema_is_a_valid_json_schema():
    jsonschema.Draft202012Validator.check_schema(config_schema())


def test_the_config_schema_describes_every_setting_with_its_default():
    properties = config_schema()["properties"]
    assert list(properties) == [field.name for field in fields(Config)]
    defaults = asdict(Config()) | {"inhibitors": []}
    for name, described in properties.items():
        assert described["description"]
        assert described["default"] == defaults[name]


def test_the_config_schema_carries_the_limits():
    properties = config_schema()["properties"]
    assert properties["population"] == properties["population"] | {"type": "integer", "minimum": 1}
    assert properties["printing_chance"]["minimum"] == 0
    assert properties["printing_chance"]["maximum"] == 1
    assert properties["venture_cost"]["exclusiveMinimum"] == 0
    assert properties["tick_length"]["enum"] == ["day", "week", "month", "year"]
    impacts = properties["inhibitors"]["items"]["properties"]["impacts"]
    assert list(impacts["properties"]) == list(IMPACTED)


def test_the_schema_accepts_what_the_parser_accepts():
    example = {
        "years": 5,
        "living_cost": 9000,
        "inhibitors": [{"name": "x", "share": 0.5, "impacts": {"skill": 0.5, "hiring": 0}}],
    }
    parse_config(example)
    jsonschema.validate(example, config_schema())
    jsonschema.validate({}, config_schema())
    parse_config({"years": 2.0})
    jsonschema.validate({"years": 2.0}, config_schema())


@pytest.mark.parametrize("data", OUT_OF_RANGE + [data for data, _ in WRONGLY_TYPED])
def test_the_schema_rejects_what_the_parser_rejects(data):
    with pytest.raises(ValueError):
        parse_config(data)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(data, config_schema())


PYTHON_TYPE = {"integer": int, "number": (int, float), "boolean": bool, "string": str}


def test_every_recorded_value_is_of_the_kind_its_column_states():
    config = Config(population=30, years=12, lifetime=10, idea_chance=1.0, printing_chance=0.5)
    tables = run(config)
    assert list(tables) == list(TABLES)
    empty_seen = set()
    for name, table in tables.items():
        assert table.rows
        for row in table.rows:
            for column, value in zip(table.schema, row, strict=True):
                if value is None:
                    assert column.nullable, f"{name}.{column.name} is empty"
                    empty_seen.add(f"{name}.{column.name}")
                else:
                    assert isinstance(value, PYTHON_TYPE[column.type]), f"{name}.{column.name}"
                    assert isinstance(value, bool) == (column.type == "boolean")
    nullable = {f"{n}.{c.name}" for n, t in tables.items() for c in t.schema if c.nullable}
    assert empty_seen == nullable


def test_a_row_must_fill_exactly_the_columns_of_its_table():
    table = Table((Column("a", "integer", "first"), Column("b", "integer", "second")))
    table.add(b=2, a=1)
    assert table.rows == [(1, 2)]
    assert table.columns == ("a", "b")
    with pytest.raises(ValueError, match="b"):
        table.add(a=1)
    with pytest.raises(ValueError, match="c"):
        table.add(a=1, b=2, c=3)
    assert table.rows == [(1, 2)]


def test_the_tables_schema_describes_every_column():
    schema = tables_schema()
    assert schema["version"] == SCHEMA_VERSION
    assert list(schema["tables"]) == ["world", "individuals", "ventures", "shares", "attempts"]
    for table in schema["tables"].values():
        assert table["description"]
        for column in table["columns"]:
            assert set(column) == {"name", "type", "unit", "nullable", "description"}
            assert column["type"] in PYTHON_TYPE
            assert column["description"]
    money = next(c for c in schema["tables"]["individuals"]["columns"] if c["name"] == "money")
    assert money == money | {"type": "number", "unit": "money", "nullable": False}


@pytest.mark.parametrize(
    "file, current", [("config.schema.json", config_schema), ("tables.json", tables_schema)]
)
def test_the_schema_files_in_the_repository_are_up_to_date(file, current):
    assert json.loads((SCHEMAS / file).read_text()) == current(), (
        "run: uv run per-capita --schemas schemas"
    )
