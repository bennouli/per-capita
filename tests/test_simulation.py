from collections import defaultdict
from dataclasses import replace

import pytest

from per_capita.config import Config, Inhibitor
from per_capita.simulation import run

SMALL = Config(population=30, years=5, starting_ventures=3)


def rows(tables, name):
    table = tables[name]
    return [dict(zip(table.columns, row, strict=True)) for row in table.rows]


def by_tick(records):
    grouped = defaultdict(list)
    for record in records:
        grouped[record["tick"]].append(record)
    return grouped


def test_the_same_config_gives_the_same_data():
    assert run(SMALL) == run(SMALL)


def test_another_seed_gives_other_data():
    assert run(SMALL) != run(replace(SMALL, seed=2))


def test_every_individual_is_recorded_at_the_start_and_after_every_tick():
    individuals = by_tick(rows(run(SMALL), "individuals"))
    assert sorted(individuals) == list(range(5 * 12 + 1))
    assert all(len(group) == 30 for group in individuals.values())


def test_tick_length_sets_the_number_of_ticks():
    world = rows(run(replace(SMALL, tick_length="year")), "world")
    assert [row["tick"] for row in world] == [0, 1, 2, 3, 4, 5]
    assert world[-1]["year"] == 5


@pytest.mark.parametrize("tick_length", ["year", "month", "week"])
def test_a_year_of_living_cost_is_the_same_at_any_tick_length(tick_length):
    config = replace(SMALL, tick_length=tick_length, starting_money=1e9, years=2)
    spent = sum(row["spent"] for row in rows(run(config), "individuals"))
    assert spent == pytest.approx(30 * config.living_cost * 2)


def test_money_only_changes_by_what_is_printed():
    config = replace(SMALL, idea_chance=1.0, printing_chance=0.5, lifetime=20)
    world = rows(run(config), "world")
    printed = 0.0
    for row in world:
        printed += row["printed"]
        assert row["money_total"] == pytest.approx(world[0]["money_total"] + printed)
    assert printed > 0


def test_without_printing_the_money_total_stays():
    world = rows(run(replace(SMALL, idea_chance=1.0, printing_chance=0.0)), "world")
    assert all(row["printed"] == 0 for row in world)
    assert world[-1]["money_total"] == pytest.approx(world[0]["money_total"])


def test_the_recorded_money_total_is_what_individuals_and_ventures_hold():
    tables = run(replace(SMALL, starting_venture_capital=5_000.0))
    individuals = by_tick(rows(tables, "individuals"))
    ventures = by_tick(rows(tables, "ventures"))
    for row in rows(tables, "world"):
        held = sum(p["money"] for p in individuals[row["tick"]])
        held += sum(v["capital"] for v in ventures[row["tick"]])
        assert row["money_total"] == pytest.approx(held)


def test_the_shares_of_every_venture_add_up_to_the_whole():
    tables = run(replace(SMALL, idea_chance=1.0, investor_chance=1.0, lifetime=20))
    totals = defaultdict(float)
    for row in rows(tables, "shares"):
        totals[row["tick"], row["venture"]] += row["share"]
    assert len(totals) == len(rows(tables, "ventures"))
    assert all(total == pytest.approx(1.0) for total in totals.values())


def test_without_ideas_no_venture_is_added():
    world = rows(run(replace(SMALL, idea_chance=0.0)), "world")
    assert {row["ventures"] for row in world} == {3}


def test_ideas_become_ventures_when_money_is_printed_for_every_one():
    tables = run(replace(SMALL, idea_chance=1.0, investor_chance=0.0, printing_chance=1.0))
    attempts = rows(tables, "attempts")
    assert attempts and all(attempt["started"] for attempt in attempts)
    assert rows(tables, "world")[-1]["ventures"] == 3 + len(attempts)


def test_an_idea_without_funding_starts_nothing():
    config = replace(
        SMALL, idea_chance=1.0, investor_chance=0.0, printing_chance=0.0, starting_money=0.0
    )
    tables = run(config)
    attempts = rows(tables, "attempts")
    assert attempts and not any(attempt["started"] for attempt in attempts)
    assert rows(tables, "world")[-1]["ventures"] == 3


def test_a_founder_who_can_pay_for_everything_needs_no_one_else():
    config = replace(SMALL, idea_chance=1.0, starting_money=1e9, printing_chance=1.0)
    attempts = rows(run(config), "attempts")
    assert attempts
    for attempt in attempts:
        assert attempt["started"]
        assert attempt["own_money"] == config.venture_cost
        assert attempt["invested"] == attempt["printed"] == attempt["own_work"] == 0
        assert attempt["investor"] is None


def test_investors_pay_before_money_is_printed_and_get_shares_for_it():
    config = replace(
        SMALL,
        idea_chance=1.0,
        investor_chance=1.0,
        printing_chance=1.0,
        inhibitors=(Inhibitor("poor", 0.5, {"starting_money": 0.0}),),
        starting_money=1e7,
        years=1,
    )
    tables = run(config)
    funded = [a for a in rows(tables, "attempts") if a["invested"] > 0]
    assert funded
    for attempt in funded:
        assert attempt["printed"] == 0
        assert attempt["investor"] != attempt["founder"]
    first = funded[0]
    shares = {
        row["holder"]: row["share"]
        for row in rows(tables, "shares")
        if row["venture"] == first["venture"] and row["tick"] == first["tick"]
    }
    assert shares[first["investor"]] == pytest.approx(first["invested"] / config.venture_cost)


def test_an_inhibitor_reduces_what_becomes_of_potential():
    config = replace(SMALL, inhibitors=(Inhibitor("held back", 1.0, {"skill": 0.5}),))
    for person in rows(run(config), "individuals"):
        assert person["background"] == "held back"
        assert person["skill"] == pytest.approx(person["skill_potential"] * 0.5)
        assert person["creativity"] == person["creativity_potential"]


def test_an_inhibitor_applies_to_its_share_of_the_starting_population():
    config = replace(SMALL, population=400, inhibitors=(Inhibitor("a", 0.25, {}),), years=1)
    start = by_tick(rows(run(config), "individuals"))[0]
    assert 60 < sum(person["background"] == "a" for person in start) < 140


def test_starting_money_follows_the_background():
    config = replace(SMALL, inhibitors=(Inhibitor("poor", 0.5, {"starting_money": 0.1}),))
    for person in by_tick(rows(run(config), "individuals"))[0]:
        expected = 1_200.0 if person["background"] == "poor" else 12_000.0
        assert person["money"] == pytest.approx(expected)


def test_a_hiring_impact_lowers_the_wage():
    config = replace(SMALL, population=200, inhibitors=(Inhibitor("x", 0.5, {"hiring": 0.2}),))
    wages = defaultdict(list)
    for person in rows(run(config), "individuals"):
        wages[person["background"]].append(person["wage"])
    mean = {background: sum(values) / len(values) for background, values in wages.items()}
    assert mean["x"] < 0.5 * mean[None]


def test_below_living_cost_shortens_the_lifetime():
    config = replace(SMALL, starting_money=0.0, wage_share=0.0, capital_spend=0.0, years=1)
    after_first_tick = by_tick(rows(run(config), "individuals"))[1]
    for person in after_first_tick:
        assert person["below_living_cost"]
        assert person["lifetime"] == pytest.approx(100 - 0.5 / 12)


def test_paying_the_living_cost_keeps_the_full_lifetime():
    config = replace(SMALL, starting_money=1e9, years=1)
    for person in rows(run(config), "individuals"):
        assert not person["below_living_cost"]
        assert person["lifetime"] == 100


def test_the_dead_are_replaced_by_a_child_with_their_background_and_money():
    config = replace(
        SMALL,
        lifetime=10,
        years=20,
        idea_chance=0.0,
        inhibitors=(Inhibitor("a", 0.5, {}), Inhibitor("b", 0.5, {})),
    )
    tables = run(config)
    people = rows(tables, "individuals")
    last = {person["id"]: person for person in people}
    children = [person for person in last.values() if person["parent"] is not None]
    assert children
    for child in children:
        assert child["background"] == last[child["parent"]]["background"]
    assert sum(row["deaths"] for row in rows(tables, "world")) == len(children)


def test_a_child_takes_over_the_shares():
    config = replace(SMALL, lifetime=10, years=20, idea_chance=0.0)
    tables = run(config)
    alive = {p["id"] for p in by_tick(rows(tables, "individuals"))[20 * 12]}
    holders = {s["holder"] for s in rows(tables, "shares") if s["tick"] == 20 * 12}
    assert holders <= alive


def test_every_individual_works_for_an_existing_venture():
    tables = run(replace(SMALL, idea_chance=1.0, printing_chance=1.0))
    ventures = by_tick(rows(tables, "ventures"))
    for tick, people in by_tick(rows(tables, "individuals")).items():
        ids = {venture["id"] for venture in ventures[tick]}
        assert all(person["employer"] in ids for person in people)
        assert sum(venture["employees"] for venture in ventures[tick]) == len(people)


def test_revenue_is_what_individuals_spent_and_is_paid_out_in_full():
    tables = run(replace(SMALL, capital_spend=0.0, starting_ventures=40))
    individuals = by_tick(rows(tables, "individuals"))
    for tick, ventures in by_tick(rows(tables, "ventures")).items():
        revenue = sum(venture["revenue"] for venture in ventures)
        assert revenue == pytest.approx(sum(p["spent"] for p in individuals[tick]))
        assert sum(p["wage"] for p in individuals[tick]) == pytest.approx(0.8 * revenue)
        assert sum(p["dividend"] for p in individuals[tick]) == pytest.approx(0.2 * revenue)


def test_without_any_skill_the_wages_are_shared_equally():
    config = replace(SMALL, inhibitors=(Inhibitor("x", 1.0, {"skill": 0.0}),), starting_ventures=1)
    people = by_tick(rows(run(config), "individuals"))[1]
    assert people[0]["wage"] > 0
    assert all(person["wage"] == pytest.approx(people[0]["wage"]) for person in people)


def test_willing_investors_without_spare_money_fund_nothing():
    config = replace(
        SMALL, idea_chance=1.0, investor_chance=1.0, printing_chance=0.0, starting_money=0.0
    )
    attempts = rows(run(config), "attempts")
    assert attempts and all(attempt["invested"] == 0 for attempt in attempts)
    assert not any(attempt["started"] for attempt in attempts)


WELL_PAID = replace(
    SMALL,
    starting_money=0.0,
    starting_venture_capital=1e8,
    capital_spend=0.5,
    idea_chance=1.0,
    investor_chance=0.0,
    printing_chance=0.0,
    venture_cost=1e6,
    years=1,
)


@pytest.mark.parametrize("years_of_work", [1.0, 2.0])
def test_free_time_stands_in_for_missing_money(years_of_work):
    tables = run(replace(WELL_PAID, own_work_years=years_of_work))
    by_work = [a for a in rows(tables, "attempts") if a["own_work"] > 0]
    assert by_work
    wage = {(p["tick"], p["id"]): p["wage"] for p in rows(tables, "individuals")}
    for attempt in by_work:
        beyond_living_cost = wage[attempt["tick"] - 1, attempt["founder"]] * 12 - 12_000.0
        missing = 1e6 - attempt["own_money"]
        expected = min(missing, beyond_living_cost * years_of_work)
        assert attempt["own_work"] == pytest.approx(expected)
        assert attempt["started"] == (attempt["own_work"] == pytest.approx(missing))


def test_without_years_of_own_work_free_time_adds_nothing():
    attempts = rows(run(replace(WELL_PAID, own_work_years=0.0)), "attempts")
    assert attempts and all(attempt["own_work"] == 0 for attempt in attempts)


def test_below_living_cost_there_is_no_free_time():
    config = replace(SMALL, starting_money=0.0, idea_chance=1.0, years=2)
    tables = run(config)
    below = {(p["tick"], p["id"]) for p in rows(tables, "individuals") if p["below_living_cost"]}
    attempts = [a for a in rows(tables, "attempts") if (a["tick"] - 1, a["founder"]) in below]
    assert attempts and all(attempt["own_work"] == 0 for attempt in attempts)


def test_the_reserve_is_kept_back_from_a_venture():
    config = replace(SMALL, idea_chance=1.0, starting_money=30_000.0, years=1, printing_chance=1.0)
    first = rows(run(config), "attempts")[0]
    assert 0 < first["own_money"] <= 30_000.0 - 12_000.0 + 12_000.0 / 12 * first["tick"]


NEEDS_INVESTORS = replace(SMALL, idea_chance=1.0, investor_chance=1.0, printing_chance=0.0, years=1)


def test_a_background_can_shut_out_investors():
    shut_out = Inhibitor("x", 1.0, {"investor_funding": 0.0})
    assert any(a["invested"] > 0 for a in rows(run(NEEDS_INVESTORS), "attempts"))
    attempts = rows(run(replace(NEEDS_INVESTORS, inhibitors=(shut_out,))), "attempts")
    assert attempts and all(attempt["invested"] == 0 for attempt in attempts)


def test_investors_are_drawn_by_how_much_spare_money_they_have():
    modest = Inhibitor("modest", 0.5, {"starting_money": 0.002})
    config = replace(NEEDS_INVESTORS, population=100, starting_money=1e7, inhibitors=(modest,))
    tables = run(config)
    background = {p["id"]: p["background"] for p in rows(tables, "individuals")}
    investors = [a["investor"] for a in rows(tables, "attempts") if a["invested"] > 0]
    assert len(investors) > 20
    assert sum(background[investor] is None for investor in investors) > 0.9 * len(investors)


def test_everyone_ages_by_one_tick_per_tick():
    people = by_tick(rows(run(replace(SMALL, starting_money=1e9, years=1)), "individuals"))
    before = {person["id"]: person["age"] for person in people[0]}
    survivors = [person for person in people[1] if person["id"] in before]
    assert survivors
    for person in survivors:
        assert person["age"] == pytest.approx(before[person["id"]] + 1 / 12)


def test_nobody_is_recorded_past_the_end_of_a_full_lifetime():
    people = rows(run(replace(SMALL, starting_money=1e9, lifetime=10, years=20)), "individuals")
    assert all(person["age"] < 10 for person in people)


def test_a_started_venture_records_its_founder_and_promise():
    tables = run(replace(SMALL, idea_chance=1.0, printing_chance=1.0, years=1))
    ventures = {v["id"]: v for v in rows(tables, "ventures")}
    started = [a for a in rows(tables, "attempts") if a["started"]]
    assert started
    for attempt in started:
        assert ventures[attempt["venture"]]["founder"] == attempt["founder"]
        assert ventures[attempt["venture"]]["promise"] == attempt["promise"]


def test_a_venture_without_employees_takes_and_pays_nothing():
    config = replace(SMALL, population=5, starting_ventures=40, job_change_chance=1.0, years=1)
    idle = [v for v in rows(run(config), "ventures") if v["employees"] == 0 and v["tick"] > 0]
    assert idle
    assert all(v["revenue"] == v["wages_paid"] == v["dividends_paid"] == 0 for v in idle)


def test_an_inhibitor_reduces_what_becomes_of_creative_potential():
    config = replace(SMALL, years=1, inhibitors=(Inhibitor("x", 1.0, {"creativity": 0.5}),))
    for person in rows(run(config), "individuals"):
        assert person["creativity"] == pytest.approx(person["creativity_potential"] * 0.5)
        assert person["skill"] == person["skill_potential"]


def test_reaching_the_lifetime_exactly_is_the_end():
    config = replace(SMALL, tick_length="year", lifetime=10, years=30, starting_money=1e9)
    people = rows(run(config), "individuals")
    assert max(person["age"] for person in people) == pytest.approx(9.0, abs=1.0)
    assert all(person["age"] < 10 for person in people)


SMALL_CHANGE = replace(
    SMALL,
    living_cost=0.0,
    starting_money=0.0,
    venture_cost=0.5,
    idea_chance=1.0,
    investor_chance=0.0,
    printing_chance=0.0,
    years=1,
)


def test_a_venture_missing_less_than_one_unit_of_money_does_not_start():
    attempts = rows(run(SMALL_CHANGE), "attempts")
    assert attempts and not any(attempt["started"] for attempt in attempts)


def test_money_is_printed_for_less_than_one_unit_too():
    attempts = rows(run(replace(SMALL_CHANGE, printing_chance=1.0)), "attempts")
    assert attempts[0]["printed"] == 0.5
    for attempt in attempts:
        assert attempt["started"]
        assert attempt["own_money"] + attempt["own_work"] + attempt["printed"] == pytest.approx(0.5)


def test_investors_cover_less_than_one_unit_from_less_than_one_unit_of_spare_money():
    config = replace(
        SMALL_CHANGE, starting_money=0.6, reserve_years=0.0, venture_cost=1.0, investor_chance=1.0
    )
    first = rows(run(config), "attempts")[0]
    assert first["own_money"] == pytest.approx(0.6)
    assert first["invested"] in (0.0, pytest.approx(0.4))
    assert any(a["invested"] == pytest.approx(0.4) for a in rows(run(config), "attempts"))


def test_an_inhibitor_that_applies_to_nobody_changes_nothing():
    assert run(replace(SMALL, inhibitors=(Inhibitor("x", 0.0, {"skill": 0.0}),))) == run(SMALL)


def test_adding_an_inhibitor_keeps_the_same_starting_population():
    def start(config):
        return by_tick(rows(run(config), "individuals"))[0]

    held_back = replace(SMALL, inhibitors=(Inhibitor("x", 0.5, {"skill": 0.5}),))
    both = replace(held_back, inhibitors=(Inhibitor("y", 0.5, {}), *held_back.inhibitors))
    same = ("id", "age", "skill_potential", "creativity_potential")
    for plain, with_one, with_two in zip(start(SMALL), start(held_back), start(both), strict=True):
        assert [plain[k] for k in same] == [with_one[k] for k in same]
        assert ("x" in (with_one["background"] or "")) == ("x" in (with_two["background"] or ""))
    assert {p["background"] for p in start(held_back)} == {None, "x"}


def test_nobody_is_listed_as_holding_nothing_of_a_venture():
    config = replace(
        NEEDS_INVESTORS,
        printing_chance=1.0,
        starting_money=1e7,
        inhibitors=(Inhibitor("poor", 0.5, {"starting_money": 0.0}),),
    )
    tables = run(config)
    paid_in_full = [a for a in rows(tables, "attempts") if a["invested"] == config.venture_cost]
    assert paid_in_full
    shares = rows(tables, "shares")
    assert all(share["share"] > 0 for share in shares)
    first = paid_in_full[0]
    holders = {s["holder"] for s in shares if s["venture"] == first["venture"]}
    assert first["founder"] not in holders


def test_a_lifetime_never_falls_below_the_age_reached():
    config = replace(SMALL, starting_money=0.0, lifetime_loss_below_living_cost=1000.0, years=2)
    people = rows(run(config), "individuals")
    assert all(person["lifetime"] >= person["age"] >= 0 for person in people)
    assert any(person["lifetime"] == person["age"] for person in people)


def test_changing_jobs_means_another_employer():
    config = replace(SMALL, job_change_chance=1.0, idea_chance=0.0, starting_money=1e9, years=1)
    people = by_tick(rows(run(config), "individuals"))
    before = {person["id"]: person["employer"] for person in people[1]}
    stayed = [p for p in people[2] if before.get(p["id"]) == p["employer"]]
    assert not stayed


def test_with_one_venture_there_is_nowhere_else_to_go():
    config = replace(SMALL, job_change_chance=1.0, idea_chance=0.0, starting_ventures=1, years=1)
    assert len({person["employer"] for person in rows(run(config), "individuals")}) == 1


def test_part_owners_receive_their_part_of_the_dividends():
    config = replace(NEEDS_INVESTORS, starting_money=40_000.0, years=5)
    tables = run(config)
    assert any(0 < share["share"] < 1 for share in rows(tables, "shares"))
    people = by_tick(rows(tables, "individuals"))
    for tick, ventures in by_tick(rows(tables, "ventures")).items():
        paid = sum(venture["dividends_paid"] for venture in ventures)
        assert sum(person["dividend"] for person in people[tick]) == pytest.approx(paid)
