"""Population variance references and causal rolling windows."""

from dataclasses import FrozenInstanceError
from decimal import Decimal
from typing import Any

import pytest

from indicators import Bands, BollingerBands, bollinger_bands


@pytest.mark.parametrize("period", [True, "20", 20.0, 0, 1, -1, 10001])
def test_invalid_period(period: Any) -> None:
    with pytest.raises(ValueError):
        BollingerBands(period)


@pytest.mark.parametrize(
    "deviations", [0, 2.0, "2", True, Decimal(0), Decimal(-1), Decimal("NaN"), Decimal("Infinity")]
)
def test_invalid_deviations(deviations: Any) -> None:
    with pytest.raises(ValueError):
        BollingerBands(deviations=deviations)
    with pytest.raises(ValueError):
        bollinger_bands([Decimal(90), Decimal(110)], deviations)


@pytest.mark.parametrize(
    "prices,expected",
    [
        ([90, 110], Bands(Decimal(100), Decimal(80), Decimal(120))),
        ([2, 4, 4, 4, 5, 5, 7, 9], Bands(Decimal(5), Decimal(1), Decimal(9))),
        ([100, 100, 100], Bands(Decimal(100), Decimal(100), Decimal(100))),
    ],
)
def test_population_standard_deviation_reference(prices: list[int], expected: Bands) -> None:
    assert bollinger_bands([Decimal(value) for value in prices], Decimal(2)) == expected


def test_rolls_out_old_prices_and_includes_current_close() -> None:
    indicator = BollingerBands(3)
    values = [indicator.update(Decimal(value)) for value in [10, 10, 10, 20, 20, 20]]
    assert values[:2] == [None, None]
    assert values[2] == Bands(Decimal(10), Decimal(10), Decimal(10))
    assert values[3] is not None and values[3].middle > Decimal(10)
    assert values[-1] == Bands(Decimal(20), Decimal(20), Decimal(20))


@pytest.mark.parametrize(
    "prices",
    [[], [Decimal(1)], [Decimal(1), Decimal(0)], [Decimal(1), Decimal("NaN")], [Decimal(1), 2.0]],
)
def test_invalid_batch_windows(prices: Any) -> None:
    with pytest.raises(ValueError):
        bollinger_bands(prices)


def test_rolling_and_explicit_windows_agree_without_mutating_input() -> None:
    prices = [Decimal(value) for value in [100, 105, 103, 98, 102, 110]]
    original = prices.copy()
    indicator = BollingerBands(3, Decimal("1.5"))
    for index, price in enumerate(prices):
        result = indicator.update(price)
        if index >= 2:
            assert result == bollinger_bands(prices[index - 2 : index + 1], Decimal("1.5"))
    assert prices == original


def test_output_is_immutable() -> None:
    value = Bands(Decimal(100), Decimal(90), Decimal(110))
    with pytest.raises(FrozenInstanceError):
        value.__setattr__("middle", Decimal(0))
