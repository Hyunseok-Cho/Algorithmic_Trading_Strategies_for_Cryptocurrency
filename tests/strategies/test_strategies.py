"""Production registry and original RSI threshold behavior."""

from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from data.validation import HOUR
from engine import run_backtest
from guardrails.enums import DirectionMode
from guardrails.enums import SignalAction as A
from strategies.base import History, StrategyContext
from strategies.registry import create_strategy
from strategies.rsi.v1 import RSIParameters, RSIv1
from tests.fixtures.engine import candles, config
from tests.fixtures.market_data import START


def context(
    prices: list[int], mode: DirectionMode = DirectionMode.LONG_ONLY, trading: bool = True
) -> StrategyContext:
    bars = tuple(candles(prices))
    return StrategyContext(
        time=START + len(bars) * HOUR,
        history=History(bars, len(bars)),
        equity=Decimal(1000),
        cash=Decimal(1000),
        position=None,
        trading_enabled=trading,
        direction_mode=mode,
    )


@pytest.mark.parametrize(
    "mode,bull,bear",
    [
        (DirectionMode.LONG_ONLY, A.TARGET_LONG, A.CLOSE),
        (DirectionMode.SHORT_ONLY, A.CLOSE, A.TARGET_SHORT),
        (DirectionMode.LONG_SHORT, A.TARGET_LONG, A.TARGET_SHORT),
    ],
)
def test_original_direction_policy(mode: DirectionMode, bull: A, bear: A) -> None:
    params = RSIParameters(period=2)
    low = RSIv1(params).on_bar(context([100, 90, 80], mode))
    high = RSIv1(params).on_bar(context([100, 110, 120], mode))
    assert low is not None and low.action is bull
    assert high is not None and high.action is bear


def test_exact_threshold_is_not_a_signal_and_uses_original_defaults() -> None:
    assert RSIParameters().lower == 38 and RSIParameters().upper == 70
    # Equal gains/losses -> RSI 50; strict comparisons do not enter at equality.
    assert (
        RSIv1(RSIParameters(period=2, lower=Decimal(50))).on_bar(context([100, 110, 100])) is None
    )
    assert (
        RSIv1(RSIParameters(period=2, upper=Decimal(50))).on_bar(context([100, 110, 100])) is None
    )


def test_warmup_updates_without_trading_and_callbacks_are_not_repeated() -> None:
    strategy = RSIv1(RSIParameters(period=2))
    assert strategy.on_bar(context([100, 90], trading=False)) is None
    current = context([100, 90, 80])
    assert strategy.on_bar(current) is not None
    assert strategy.on_bar(current) is None
    with pytest.raises(ValueError, match="earlier"):
        strategy.on_bar(context([100]))


@pytest.mark.parametrize(
    "changes",
    [
        {"period": True},
        {"period": 1},
        {"period": "14"},
        {"lower": 0},
        {"upper": 100},
        {"lower": 80, "upper": 70},
        {"unknown": 1},
        {"lower": "NaN"},
    ],
)
def test_invalid_rsi_parameters(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        RSIParameters.model_validate(changes)


def test_registry_exposes_only_migrated_strategy() -> None:
    assert isinstance(create_strategy(config(4, strategy_id="rsi")), RSIv1)
    with pytest.raises(ValueError, match="not migrated"):
        create_strategy(config(4))


@pytest.mark.parametrize("changes", [{"stop_loss_pct": 2}, {"take_profit_pct": 4}])
def test_rsi_v1_does_not_silently_enable_protective_rules(changes: dict[str, Any]) -> None:
    request = config(
        4,
        strategy_id="rsi",
        strategy_parameters={"period": 2},
        warmup_bars=2,
        start_time=START + 2 * HOUR,
        **changes,
    )
    with pytest.raises(ValueError, match="does not enable SL/TP"):
        run_backtest(request, candles([100, 90, 80, 100]))


def test_insufficient_warmup_and_reused_strategy_are_rejected() -> None:
    request = config(4, strategy_id="rsi", strategy_parameters={"period": 2})
    with pytest.raises(ValueError, match="warmup"):
        run_backtest(request, candles([100, 90, 80, 100]))
    strategy = RSIv1(RSIParameters(period=2))
    strategy.on_bar(context([100]))
    with pytest.raises(ValueError, match="fresh"):
        strategy.validate_config(request)


def test_real_rsi_v1_entry_and_exit_with_hand_calculated_profit() -> None:
    request = config(
        6,
        strategy_id="rsi",
        strategy_parameters={"period": 2},
        warmup_bars=2,
        start_time=START + 2 * HOUR,
    )
    result = run_backtest(request, candles([100, 90, 80, 90, 100, 110]))
    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade.entry_time == START + 3 * HOUR and trade.entry_price == 90
    assert trade.exit_time == START + 5 * HOUR and trade.exit_price == 110
    assert abs(trade.net_pnl - Decimal("222.222222222222")) < Decimal("1e-10")
    assert trade.exit_reason == "signal" and result.summary.settlement_residual == 0
    assert result.open_position is None


def test_real_rsi_v1_with_perpetual_funding_fees_and_slippage() -> None:
    from guardrails.models import FundingRate

    event = FundingRate(
        time=START + 4 * HOUR, rate=Decimal("0.001"), mark_price=Decimal(100), source="test"
    )
    request = config(
        6,
        strategy_id="rsi",
        strategy_parameters={"period": 2},
        warmup_bars=2,
        start_time=START + 2 * HOUR,
        market_type="perpetual",
        symbol="BTC/USDT:USDT",
        leverage=2,
        fee_rate_open="0.001",
        fee_rate_close="0.001",
        slippage_bps="5",
        funding_mode="strict",
        expected_funding_times=[event.time],
        funding_schedule_source="test",
    )
    result = run_backtest(request, candles([100, 90, 80, 90, 100, 110]), funding=[event])
    assert result.summary.trade_count == 1 and result.summary.total_fees > 0
    assert result.summary.total_funding < 0 and result.trades[0].entry_price > 90
    assert result.trades[0].exit_price < 110
    assert result.trades[0].net_pnl == result.summary.net_pnl
    assert result.summary.settlement_residual == 0


@pytest.mark.parametrize(
    "mode,expected", [("long_short", ["long", "short"]), ("short_only", ["short"])]
)
def test_real_rsi_v1_perpetual_directions_and_reversal(mode: str, expected: list[str]) -> None:
    request = config(
        6,
        strategy_id="rsi",
        strategy_parameters={"period": 2},
        warmup_bars=2,
        start_time=START + 2 * HOUR,
        market_type="perpetual",
        symbol="BTC/USDT:USDT",
        direction_mode=mode,
    )
    result = run_backtest(request, candles([100, 90, 80, 90, 100, 110]))
    assert [t.position_side.value for t in result.trades] == expected
    if mode == "long_short":
        assert result.trades[0].exit_reason == "reversal"
        assert result.trades[0].exit_time == result.trades[1].entry_time
