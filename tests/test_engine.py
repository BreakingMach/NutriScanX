import pytest
from pydantic import ValidationError

from backend.engine import Item, example, summary


def test_totals_preserve_unknown_and_zero():
    first, second = example()[:2]
    first.reference = {"calories": 200, "fibre": 0, "sugar": None}
    second.reference = {"calories": 100, "fibre": 0, "sugar": 1, "iron": 1}
    meal = summary([first, second])
    assert meal["values"]["calories"] == 420
    assert meal["low"]["calories"] == 336
    assert meal["high"]["calories"] == 504
    assert meal["items"][1]["values"]["iron"] == 1.7
    for key in ("low", "values", "high"):
        assert meal[key]["fibre"] == 0
        assert meal[key]["sugar"] is None
        assert meal[key]["iron"] is None


def test_round_once_after_aggregation():
    item = example()[0]
    item.reference = {"iron": 0.001}
    assert summary([item] * 4)["values"]["iron"] == 0.005


@pytest.mark.parametrize("invalid", [
    {"low": 0}, {"high": 1}, {"grams": float("nan")},
    {"reference": {"calories": -1}}, {"reference": {"fat": 101}},
    {"reference": {"protein": None}}, {"reference": {"invented": 200}},
])
def test_inconsistent_estimates(invalid):
    with pytest.raises(ValidationError):
        Item.model_validate({**example()[0].model_dump(), **invalid})
