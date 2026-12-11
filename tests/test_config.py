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
        ({"tick_length": "fortnight"}, "tick_length"),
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


def test_the_edges_of_every_range_are_allowed():
    config = Config(
        years=1,
        population=1,
        starting_ventures=1,
        idea_chance=0.0,
        investor_chance=0.0,
        printing_chance=1.0,
        job_change_chance=1.0,
        wage_share=1.0,
        capital_spend=0.0,
        living_cost=0.0,
        starting_money=0.0,
        starting_venture_capital=0.0,
        lifetime_loss_below_living_cost=0.0,
        reserve_years=0.0,
        own_work_years=0.0,
        lifetime=0.5,
        venture_cost=0.5,
        inhibitors=(Inhibitor("x", 0.0, {"skill": 0.0}), Inhibitor("y", 1.0, {})),
    )
    assert config.population == 1


@pytest.mark.parametrize("name", ["lifetime", "venture_cost"])
def test_what_must_be_above_zero_rejects_zero(name):
    with pytest.raises(ValueError, match=f"{name} must be above 0"):
        Config(**{name: 0})


def inhibitor(**changes):
    return {"inhibitors": [{"name": "x", "share": 1, "impacts": {}} | changes]}


WRONGLY_TYPED = [
    ({"population": "5"}, "population"),
    ({"population": 5.5}, "population"),
    ({"population": True}, "population"),
    ({"years": 2.5}, "years"),
    ({"seed": "a"}, "seed"),
    ({"tick_length": 5}, "tick_length"),
    ({"living_cost": "x"}, "living_cost"),
    ({"living_cost": None}, "living_cost"),
    ({"wage_share": [0.5]}, "wage_share"),
    ({"inhibitors": {"a": 1}}, "inhibitors"),
    ({"inhibitors": ["x"]}, "inhibitors"),
    (inhibitor(share="a"), "share"),
    (inhibitor(impacts=[1]), "impacts"),
    (inhibitor(impacts={"skill": "x"}), "skill"),
    (inhibitor(name=5), "name"),
    (inhibitor(name=""), "name"),
    (inhibitor(colour="red"), "colour"),
    ({"seed": -1}, "seed"),
    ({"starting_money": 1e308}, "starting_money"),
    ({"starting_venture_capital": 1e308}, "starting_venture_capital"),
    ({"venture_cost": 1e308}, "venture_cost"),
    ({"lifetime_loss_below_living_cost": 1e308}, "lifetime_loss_below_living_cost"),
    (inhibitor(impacts={"starting_money": 1e308}), "starting_money"),
    (inhibitor(name="a+b"), "name"),
    (inhibitor(name=" a"), "name"),
    (inhibitor(name="a "), "name"),
    (inhibitor(name="   "), "name"),
    (inhibitor(name="a\nb"), "name"),
]


@pytest.mark.parametrize("data, message", WRONGLY_TYPED)
def test_a_value_of_the_wrong_kind_is_rejected_with_its_name(data, message):
    with pytest.raises(ValueError, match=message):
        parse_config(data)


def test_two_inhibitors_cannot_share_a_name():
    twice = [{"name": "x", "share": 1, "impacts": {}}] * 2
    with pytest.raises(ValueError, match="'x' more than once"):
        parse_config({"inhibitors": twice})


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_a_number_must_be_finite(value):
    with pytest.raises(ValueError, match="living_cost"):
        Config(living_cost=value)


def test_a_whole_number_is_fine_where_any_number_is_allowed():
    assert parse_config({"living_cost": 9000}).living_cost == 9000


def test_a_whole_number_written_with_a_decimal_point_is_a_whole_number():
    config = parse_config({"years": 2.0, "population": 200.0})
    assert (config.years, config.population) == (2, 200)
    assert type(config.years) is int


def test_a_range_error_shows_the_value_given():
    with pytest.raises(ValueError, match="population must be at least 1, not 0"):
        parse_config({"population": 0})


@pytest.mark.parametrize(
    "item, message",
    [
        ({"name": "x", "impacts": {}}, "inhibitor 'x': share is missing"),
        ({"share": 1}, "inhibitor '\\?': impacts, name is missing"),
        (
            {"name": "x", "share": 1, "impacts": {}, "colour": 1},
            "inhibitor 'x': unknown field colour",
        ),
    ],
)
def test_an_incomplete_inhibitor_is_named_in_plain_words(item, message):
    with pytest.raises(ValueError, match=message) as error:
        parse_config({"inhibitors": [item]})
    assert "__init__" not in str(error.value)


def test_a_name_may_contain_spaces_inside():
    assert parse_config(inhibitor(name="low family means")).inhibitors[0].name == "low family means"
