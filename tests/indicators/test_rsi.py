"""Wilder RSI reference values and market-price edge cases."""

from decimal import Decimal
from typing import Any

import pytest

from indicators import WilderRSI


@pytest.mark.parametrize("period", [True, "14", 14.0, 0, 1, -1, 10001])
def test_invalid_period(period: Any) -> None:
    with pytest.raises(ValueError):
        WilderRSI(period)


def test_wilder_seed_and_next_value_match_reference() -> None:
    prices = [
        "44.34",
        "44.09",
        "44.15",
        "43.61",
        "44.33",
        "44.83",
        "45.10",
        "45.42",
        "45.84",
        "46.08",
        "45.89",
        "46.03",
        "45.61",
        "46.28",
        "46.28",
        "46.00",
    ]
    indicator = WilderRSI(14)
    values = [indicator.update(Decimal(value)) for value in prices]
    assert values[:14] == [None] * 14
    seed, next_value = values[14:]
    assert seed is not None and next_value is not None
    # First fourteen changes contain total gains 3.34 and total losses 1.40.
    assert abs(seed - Decimal("70.4641350210970464135021097")) < Decimal("1e-24")
    assert abs(next_value - Decimal("66.2496185535551")) < Decimal("1e-12")


@pytest.mark.parametrize(
    "prices,expected",
    [
        ([100, 101, 102], 100),
        ([100, 99, 98], 0),
        ([100, 100, 100], 50),
        ([100, 101, 100], 50),
    ],
)
def test_gains_losses_and_neutral_convention(prices: list[int], expected: int) -> None:
    indicator = WilderRSI(2)
    values = [indicator.update(Decimal(value)) for value in prices]
    assert values[-1] == Decimal(expected)


@pytest.mark.parametrize("close", [Decimal(0), Decimal(-1)])
def test_close_must_be_positive(close: Decimal) -> None:
    with pytest.raises(ValueError):
        WilderRSI().update(close)


def test_rsi_is_invariant_to_positive_price_scaling() -> None:
    first, second = WilderRSI(5), WilderRSI(5)
    for value in [100, 102, 99, 104, 100, 107, 101, 103, 105, 104]:
        actual = first.update(Decimal(value))
        scaled = second.update(Decimal(value * 10))
        if actual is not None:
            assert scaled is not None
            assert abs(actual - scaled) < Decimal("1e-45")
