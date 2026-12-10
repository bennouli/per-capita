import pytest

from per_capita.chance import per_tick, shifted, ticks_per_year


def test_twelve_monthly_chances_add_up_to_the_yearly_chance():
    monthly = per_tick(0.5, ticks_per_year("month"))
    assert 1 - (1 - monthly) ** 12 == pytest.approx(0.5)


def test_a_yearly_tick_keeps_the_yearly_chance():
    assert per_tick(0.3, ticks_per_year("year")) == pytest.approx(0.3)


def test_certain_and_impossible_stay_so_at_any_tick_length():
    assert per_tick(1.0, 365) == 1.0
    assert per_tick(0.0, 365) == 0.0


def test_impacts_scale_the_baseline():
    assert shifted(0.2, [0.5, 3.0]) == pytest.approx(0.3)


def test_no_impacts_leave_the_baseline():
    assert shifted(0.2, []) == 0.2


def test_a_shifted_chance_never_exceeds_certainty():
    assert shifted(0.8, [5.0]) == 1.0


def test_unknown_tick_length_is_rejected():
    with pytest.raises(ValueError, match="tick length"):
        ticks_per_year("fortnight")
