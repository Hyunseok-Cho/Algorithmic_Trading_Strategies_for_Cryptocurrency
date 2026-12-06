"""Bollinger crossing, exit estimation, and fresh-signal skip regressions."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from data.validation import HOUR
from engine import run_backtest
from guardrails.enums import DirectionMode, PositionSide
from guardrails.enums import SignalAction as A
from strategies.base import PositionView
from strategies.bollinger_mr.v1 import BollingerParameters, BollingerV1
from strategies.bollinger_mr.v2 import BollingerV2, BollingerV2Parameters
from strategies.bollinger_mr.v3 import BollingerV3, BollingerV3Parameters
from strategies.bollinger_mr.v4 import BollingerV4, BollingerV4Parameters
from strategies.bollinger_mr.v6 import BollingerV6, BollingerV6Parameters
from tests.fixtures.engine import candles
from tests.fixtures.market_data import START
from tests.fixtures.strategies import strategy_config
from tests.strategies.test_strategies import context


@pytest.mark.parametrize(
    "side,sign,mode",
    [
        (PositionSide.LONG, 1, DirectionMode.LONG_ONLY),
        (PositionSide.SHORT, -1, DirectionMode.SHORT_ONLY),
    ],
)
@pytest.mark.parametrize("middle,exit_bar", [("dynamic", 7), ("fixed", 8)])
def test_original_middle_exit_times(
    side: PositionSide, sign: int, mode: DirectionMode, middle: str, exit_bar: int
) -> None:
    prices = [100 + sign * delta for delta in (0, 0, -1, 0, -20, -15, -6, -5, -4)]
    request = strategy_config(
        "bollinger_mr",
        "v1",
        len(prices),
        direction_mode=mode,
        strategy_parameters={"period": 4, "deviations": "1", "exit_middle": middle},
    )
    result = run_backtest(request, candles(prices))
    (trade,) = result.trades
    assert trade.position_side is side
    assert trade.entry_time == START + 5 * HOUR
    assert trade.exit_time == START + exit_bar * HOUR
    assert trade.entry_price == prices[5]
    assert abs(trade.exit_price - prices[exit_bar]) < Decimal("1e-40")
    assert trade.exit_reason == "signal"


def test_v1_requires_fresh_cross_and_v3_requires_return_inside() -> None:
    outside = [100, 100, 99, 100, 80]
    v1 = BollingerV1(BollingerParameters(period=4, deviations=Decimal(1)))
    intent = v1.on_bar(context(outside))
    assert intent is not None and intent.action is A.TARGET_LONG
    assert v1.on_bar(context(outside)) is None
    assert (
        BollingerV1(BollingerParameters(period=4, deviations=Decimal(1))).on_bar(
            context([100, 100, 100, 80, 78])
        )
        is None
    )
    params = BollingerV3Parameters(period=4, deviations=Decimal(1))
    assert BollingerV3(params).on_bar(context(outside)) is None
    inside = [100, 100, 100, 80, 88]
    signal = BollingerV3(params).on_bar(context(inside))
    assert signal is not None and signal.action is A.TARGET_LONG
    assert BollingerV3(params).on_bar(context(inside, DirectionMode.SHORT_ONLY)) is None
    assert BollingerV3(params).on_bar(context([100] * 5)) is None


@pytest.mark.parametrize(
    "side,price,allowed",
    [
        (PositionSide.LONG, 100, False),
        (PositionSide.LONG, 102, True),
        (PositionSide.SHORT, 100, False),
        (PositionSide.SHORT, 98, True),
    ],
)
def test_v2_exit_estimate_includes_entry_fee_exit_fee_slippage_and_funding(
    side: PositionSide, price: int, allowed: bool
) -> None:
    strategy = BollingerV2(BollingerV2Parameters(period=4, deviations=Decimal(1)))
    request = strategy_config("bollinger_mr", "v2", fee_rate_close="0.001", slippage_bps="5")
    strategy.validate_config(request)
    position = PositionView(
        side, Decimal(1), Decimal(100), START, fees=Decimal("0.1"), funding=Decimal("-0.1")
    )
    ctx = replace(context([100] * 5), position=position)
    assert strategy._allow_center_exit(ctx, Decimal(price)) is allowed
    assert strategy.deferred_signals == (0 if allowed else 1)
    # Funding credits can make an otherwise losing estimated exit acceptable.
    credited = replace(ctx, position=replace(position, funding=Decimal(10)))
    assert strategy._allow_center_exit(credited, Decimal(100))


def test_v3_short_middle_exit_override() -> None:
    strategy = BollingerV3(
        BollingerV3Parameters(period=4, deviations=Decimal(1), short_exit_at_middle=True)
    )
    strategy.validate_config(
        strategy_config(
            "bollinger_mr",
            "v3",
            strategy_parameters={"period": 4, "deviations": "1", "short_exit_at_middle": True},
        )
    )
    ctx = replace(
        context([100] * 5),
        position=PositionView(PositionSide.SHORT, Decimal(1), Decimal(90), START),
    )
    assert strategy._allow_center_exit(ctx, Decimal(100))


@pytest.mark.parametrize(
    "family,side,prices",
    [
        ("v4", PositionSide.SHORT, [100, 100, 100, 120, 112]),
        ("v6", PositionSide.LONG, [100, 100, 100, 80, 88]),
    ],
)
def test_skips_count_only_fresh_qualifying_signals(
    family: str, side: PositionSide, prices: list[int]
) -> None:
    strategy: BollingerV4 | BollingerV6
    if family == "v4":
        strategy = BollingerV4(
            BollingerV4Parameters(
                period=4,
                deviations=Decimal(1),
                short_stop_loss_pct=Decimal(4),
                short_skip_signals=2,
            )
        )
    else:
        strategy = BollingerV6(BollingerV6Parameters(period=4, deviations=Decimal(1)))
    strategy.on_risk_exit(side, "take_profit")
    assert strategy.on_bar(context(prices, DirectionMode.LONG_SHORT)) is not None
    strategy.on_risk_exit(side, "stop_loss")
    # A duplicate callback must not consume one of the fresh-signal skips.
    assert strategy.on_bar(context(prices, DirectionMode.LONG_SHORT)) is None
    expected = A.TARGET_LONG if side is PositionSide.LONG else A.TARGET_SHORT
    for number in range(1, 4):
        intent = strategy.on_bar(context(prices * (number + 1), DirectionMode.LONG_SHORT))
        if number <= 2:
            assert intent is None
        else:
            assert intent is not None and intent.action is expected
    if isinstance(strategy, BollingerV4):
        assert strategy.skipped_short_signals == 2 and strategy.short_stop_events == 1
    else:
        assert strategy.skipped_long_signals == 2 and strategy.long_stop_events == 1


@pytest.mark.parametrize(
    "parameters",
    [
        {"period": True},
        {"period": 1},
        {"deviations": "NaN"},
        {"deviations": 0},
        {"short_skip_signals": True},
        {"short_stop_loss_pct": 100},
    ],
)
def test_bollinger_guardrails(parameters: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        BollingerV4Parameters.model_validate({"short_stop_loss_pct": "4"} | parameters)
