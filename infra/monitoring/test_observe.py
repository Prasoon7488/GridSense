import pytest
from infra.monitoring.observe import psi, wape


def test_same_distribution():
    assert psi([1, 2], [2, 1], [1.5]) == 0


def test_shift_with_empty_bin():
    assert psi([1]*8, [2]*8, [1.5]) > 0.25


def test_delayed_and_zero_actuals():
    assert wape([{"prediction_kw": 12, "actual_kw": None}]) is None
    assert wape([{"prediction_kw": 12, "actual_kw": 0}]) is None
    assert wape([{"prediction_kw": 12, "actual_kw": 10}]) == pytest.approx(0.2)
