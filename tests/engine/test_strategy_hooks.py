"""Engine integration of directional protection, callbacks and matched sizing."""

from decimal import Decimal

import pytest

from data.validation import HOUR
from engine import run_backtest
from guardrails.enums import PositionSide
from guardrails.enums import SignalAction as A
from guardrails.models import BacktestConfig
from strategies.base import Protection
from strategies.bollinger_mr.v6 import BollingerV6
from strategies.common import matched_allocation_pct, matched_config
from strategies.registry import create_strategy
from strategies.rsi_macd.v5 import CombinedV5Parameters, RSIMACDv5
from tests.fixtures.engine import Scripted, candles, perpetual
from tests.fixtures.market_data import START
from tests.fixtures.strategies import strategy_config


class ProtectedScript(Scripted):
    def __init__(self, side: PositionSide, protection: Protection) -> None:
        super().__init__({0: A.TARGET_LONG if side is PositionSide.LONG else A.TARGET_SHORT})
        self.protection = protection
        self.events: list[tuple[PositionSide, str]] = []

    def protection_for(self, side: PositionSide, config: BacktestConfig) -> Protection:
        return self.protection

    def on_risk_exit(self, side: PositionSide, reason: str) -> None:
        self.events.append((side, reason))


@pytest.mark.parametrize("side", list(PositionSide))
@pytest.mark.parametrize("reason", ["stop_loss", "take_profit", "liquidation"])
def test_protection_levels_and_risk_callback(side: PositionSide, reason: str) -> None:
    request = perpetual(3, leverage=2)
    strategy = ProtectedScript(side, Protection(Decimal(4), Decimal(8)))
    sign = 1 if side is PositionSide.LONG else -1
    exit_price = 100 + sign * (
        -4 if reason == "stop_loss" else 8 if reason == "take_profit" else -80
    )
    bars = candles([100, 100, exit_price])
    result = run_backtest(request, bars, strategy=strategy)
    assert strategy.events == [(side, reason)]
    trade = result.trades[0]
    assert trade.exit_reason == reason
    assert trade.initial_stop_price == 100 - sign * 4
    assert trade.initial_risk_amount == 80  # 1000 equity * 2x * 4%.
    assert trade.r_multiple == trade.net_pnl / trade.initial_risk_amount


def test_signal_exit_does_not_notify_risk_listener() -> None:
    strategy = ProtectedScript(PositionSide.LONG, Protection())
    strategy.plan[1] = A.CLOSE
    result = run_backtest(perpetual(3), candles([100] * 3), strategy=strategy)
    assert result.trades[0].exit_reason == "signal" and not strategy.events


@pytest.mark.parametrize(
    "side,stop,target", [(PositionSide.LONG, 4, 12), (PositionSide.SHORT, 2, 4)]
)
def test_combined_directional_sl_tp_are_used_by_engine(
    side: PositionSide, stop: int, target: int
) -> None:
    params = CombinedV5Parameters.model_validate(
        {
            "directional_protection": {
                "long": {"stop_loss_pct": "4", "take_profit_pct": "12"},
                "short": {"stop_loss_pct": "2", "take_profit_pct": "4"},
            }
        }
    )
    production = RSIMACDv5(params)
    request = perpetual(
        3,
        strategy_id="rsi_macd",
        strategy_version="v5",
        strategy_parameters=params.model_dump(mode="json"),
    )
    production.validate_config(request)
    protection = production.protection_for(side, request)
    assert protection == Protection(Decimal(stop), Decimal(target))
    strategy = ProtectedScript(side, protection)
    sign = 1 if side is PositionSide.LONG else -1
    result = run_backtest(request, candles([100, 100, 100 + sign * target]), strategy=strategy)
    assert result.trades[0].exit_reason == "take_profit"
    assert result.trades[0].initial_stop_price == 100 - sign * stop
    with pytest.raises(ValueError, match="does not enable"):
        production.validate_config(request.model_copy(update={"stop_loss_pct": Decimal(4)}))


@pytest.mark.parametrize("leverage", range(1, 6))
def test_matched_sizing_keeps_actual_entry_notional_at_1x(leverage: int) -> None:
    request = perpetual(3, leverage=leverage, fee_rate_open="0.001")
    effective = matched_config(request)
    strategy = Scripted({0: A.OPEN_LONG})
    result = run_backtest(effective, candles([100] * 3), strategy=strategy)
    expected = Decimal(1000) / Decimal("1.001")
    assert abs(result.fills[0].quantity * result.fills[0].price - expected) < Decimal("1e-10")
    assert effective.allocation_pct == matched_allocation_pct(request)
    assert result.summary.settlement_residual == 0


def test_real_bollinger_v6_stop_notifies_and_blocks_next_fresh_long_signal() -> None:
    prices = [100, 100, 100, 80, 88, 88, 70, 70, 100, 100, 100, 80, 88, 88]
    request = strategy_config(
        "bollinger_mr",
        "v6",
        len(prices),
        strategy_parameters={
            "period": 4,
            "deviations": "1",
            "long_stop_loss_pct": "8",
            "long_skip_signals": 2,
        },
        leverage=2,
    )
    chosen = create_strategy(request)
    assert isinstance(chosen, BollingerV6)
    strategy = chosen
    result = run_backtest(request, candles(prices), strategy=strategy)
    assert result.trades[0].entry_time == START + 5 * HOUR
    assert result.trades[0].exit_reason == "stop_loss"
    assert result.trades[0].initial_stop_price == Decimal("80.96")
    assert strategy.long_stop_events == 1 and strategy.skipped_long_signals >= 1
    assert len(result.trades) == 1
