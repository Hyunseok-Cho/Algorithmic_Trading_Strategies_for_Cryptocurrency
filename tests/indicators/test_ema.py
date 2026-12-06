"""EMA SMA seed, smoothing, signed input, and period-one behavior."""

from decimal import Decimal
from typing import Any

import pytest

from indicators import EMA


@pytest.mark.parametrize("period", [True, "3", 3.0, 0, -1, 10001])
def test_invalid_period(period: Any) -> None:
    with pytest.raises(ValueError):
        EMA(period)


@pytest.mark.parametrize(
    "prices,expected", [([1, 2, 3, 4], [None, None, 2, 3]), ([-3, -2, -1, 0], [None, None, -2, -1])]
)
def test_seed_and_recursive_smoothing(prices: list[int], expected: list[int | None]) -> None:
    indicator = EMA(3)
    assert [indicator.update(Decimal(value)) for value in prices] == [
        None if value is None else Decimal(value) for value in expected
    ]


def test_period_one_returns_each_value_including_zero_and_negative() -> None:
    indicator = EMA(1)
    prices = [Decimal(0), Decimal(-2), Decimal("3.1234567890123456789")]
    assert [indicator.update(value) for value in prices] == prices


def test_noninteger_smoothing_reference() -> None:
    indicator = EMA(2)
    assert indicator.update(Decimal(1)) is None
    assert indicator.update(Decimal(2)) == Decimal("1.5")
    result = indicator.update(Decimal(4))
    assert result is not None
    assert abs(result - Decimal("3.1666666666666666666666666666666666666666666666667")) < Decimal(
        "1e-45"
    )
