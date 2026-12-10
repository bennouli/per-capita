import pytest

from per_capita.config import Config, Inhibitor, parse_config


def test_empty_input_gives_the_defaults():
    assert parse_config({}) == Config()


def test_given_values_replace_defaults():
    config = parse_config({"population": 7, "tick_length": "year"})
    assert config.population == 7
    assert config.tick_length == "year"


def test_inhibitors_are_read_from_plain_data():
    config = parse_config(
        {"inhibitors": [{"name": "poor", "share": 0.4, "impacts": {"skill": 0.5}}]}
    )
    assert config.inhibitors == (Inhibitor("poor", 0.4, {"skill": 0.5}),)


@pytest.mark.parametrize(
    "data, message",
    [
        ({"populaton": 5}, "populaton"),
        ({"population": 0}, "population"),
        ({"years": 0}, "years"),
        ({"starting_ventures": 0}, "starting_ventures"),
        ({"venture_cost": 0}, "venture_cost"),
        ({"living_cost": -1}, "living_cost"),
        ({"tick_length": "fortnight"}, "tick length"),
        ({"printing_chance": 1.5}, "printing_chance"),
        ({"wage_share": -0.1}, "wage_share"),
        ({"inhibitors": [{"name": "x", "share": 2, "impacts": {}}]}, "share"),
        ({"inhibitors": [{"name": "x", "share": 1, "impacts": {"luck": 1}}]}, "luck"),
        ({"inhibitors": [{"name": "x", "share": 1, "impacts": {"skill": -1}}]}, "skill"),
        ({"inhibitors": [{"name": "x", "share": 1}]}, "impacts"),
    ],
)
def test_invalid_input_is_rejected_with_the_offending_name(data, message):
    with pytest.raises(ValueError, match=message):
        parse_config(data)
