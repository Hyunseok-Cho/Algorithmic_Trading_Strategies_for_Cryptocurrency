"""MACD warmup, independent hand-calculated references, and immutable outputs."""

from dataclasses import FrozenInstanceError
from decimal import Decimal
from typing import Any

import pytest

from indicators import MACD, MACDValue


@pytest.mark.parametrize(
    "params",
    [
        {"fast": True},
        {"fast": "12"},
        {"slow": 0},
        {"signal": 10001},
        {"signal": 9.0},
        {"fast": 26, "slow": 26},
        {"fast": 30, "slow": 26},
    ],
)
def test_invalid_periods(params: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        MACD(**params)


def test_hand_calculated_seed_and_next_values() -> None:
    indicator = MACD(2, 3, 2)
    values = [indicator.update(Decimal(value)) for value in [1, 2, 3, 4, 3]]
    assert values[:3] == [None] * 3
    assert values[3] == MACDValue(Decimal("0.5"), Decimal("0.5"), Decimal(0))
    value = values[4]
    assert value is not None
    assert abs(value.macd - Decimal(1) / 6) < Decimal("1e-25")
    assert abs(value.signal - Decimal(5) / 18) < Decimal("1e-25")
    assert abs(value.histogram + Decimal(1) / 9) < Decimal("1e-25")


def test_default_parameters_need_34_closes() -> None:
    indicator = MACD()
    assert indicator.required_samples == 34
    assert [indicator.update(Decimal(100)) for _ in range(33)] == [None] * 33
    assert indicator.update(Decimal(100)) == MACDValue(Decimal(0), Decimal(0), Decimal(0))


@pytest.mark.parametrize("close", [Decimal(0), Decimal(-1)])
def test_close_must_be_positive(close: Decimal) -> None:
    with pytest.raises(ValueError):
        MACD().update(close)


def test_signal_period_one_produces_zero_histogram() -> None:
    indicator = MACD(1, 2, 1)
    for value in [100, 101, 99, 105]:
        result = indicator.update(Decimal(value))
        if result is not None:
            assert result.macd == result.signal and result.histogram == 0


def test_output_is_immutable() -> None:
    value = MACDValue(Decimal(1), Decimal(2), Decimal(-1))
    with pytest.raises(FrozenInstanceError):
        value.__setattr__("histogram", Decimal(0))
