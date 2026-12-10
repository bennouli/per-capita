import pytest

from per_capita.measure import top_share


def test_equal_money_gives_the_top_tenth_a_tenth():
    assert top_share([5.0] * 20, 0.1) == pytest.approx(0.1)


def test_one_holder_of_everything_gives_the_top_everything():
    assert top_share([0.0] * 9 + [100.0], 0.1) == 1.0


def test_the_top_is_at_least_one_individual():
    assert top_share([1.0, 3.0], 0.0) == pytest.approx(0.75)


def test_no_money_at_all_gives_no_share():
    assert top_share([0.0, 0.0], 0.1) == 0.0
