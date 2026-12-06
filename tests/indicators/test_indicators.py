"""Cross-indicator contracts: warmup, causality, input validation, and numeric context."""

from collections.abc import Callable
from decimal import ROUND_DOWN, Decimal, getcontext, localcontext
from typing import Any, Protocol

import pytest

from indicators import EMA, MACD, BollingerBands, WilderRSI


class IncrementalIndicator(Protocol):
    @property
    def required_samples(self) -> int: ...
    def update(self, close: Decimal, /) -> object: ...


FACTORIES: list[Callable[[], IncrementalIndicator]] = [
    lambda: WilderRSI(3),
    lambda: EMA(3),
    lambda: MACD(2, 4, 3),
    lambda: BollingerBands(3),
]


@pytest.mark.parametrize("factory", FACTORIES, ids=["rsi", "ema", "macd", "bollinger"])
def test_first_value_matches_declared_warmup(factory: Callable[[], IncrementalIndicator]) -> None:
    indicator = factory()
    for _ in range(indicator.required_samples - 1):
        assert indicator.update(Decimal("100")) is None
    assert indicator.update(Decimal("100")) is not None


@pytest.mark.parametrize("factory", FACTORIES, ids=["rsi", "ema", "macd", "bollinger"])
def test_future_prices_cannot_change_past_outputs(
    factory: Callable[[], IncrementalIndicator],
) -> None:
    prefix = [Decimal(100 + (index * 7) % 13) for index in range(40)]
    first, second = factory(), factory()
    left = [first.update(value) for value in prefix + [Decimal("10000")]]
    right = [second.update(value) for value in prefix + [Decimal("1")]]
    assert left[:-1] == right[:-1]
    assert left[-1] != right[-1]


@pytest.mark.parametrize("factory", FACTORIES, ids=["rsi", "ema", "macd", "bollinger"])
@pytest.mark.parametrize("prefix_length", [0, 2, 40])
@pytest.mark.parametrize(
    "invalid",
    [
        None,
        True,
        100,
        100.0,
        "100",
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ],
)
def test_invalid_input_does_not_change_subsequent_results(
    factory: Callable[[], IncrementalIndicator],
    prefix_length: int,
    invalid: Any,
) -> None:
    first, second = factory(), factory()
    for index in range(prefix_length):
        first.update(Decimal(100 + index % 7))
        second.update(Decimal(100 + index % 7))
    with pytest.raises(ValueError):
        first.update(invalid)
    for index in range(15):
        value = Decimal(101 + index % 3)
        assert first.update(value) == second.update(value)


@pytest.mark.parametrize("factory", FACTORIES, ids=["rsi", "ema", "macd", "bollinger"])
def test_results_are_independent_of_global_precision_and_rounding(
    factory: Callable[[], IncrementalIndicator],
) -> None:
    prices = [Decimal("100.1234567890123456789") + Decimal(index % 7) for index in range(40)]
    reference = factory()
    expected = [reference.update(value) for value in prices]
    original_precision = getcontext().prec
    original_rounding = getcontext().rounding
    with localcontext() as context:
        context.prec = 6
        context.rounding = ROUND_DOWN
        indicator = factory()
        assert [indicator.update(value) for value in prices] == expected
        assert context.prec == 6 and context.rounding == ROUND_DOWN
    assert getcontext().prec == original_precision
    assert getcontext().rounding == original_rounding
