"""Independent risk-statistic references and definitions of time exposure and initial risk."""

from decimal import ROUND_DOWN, Decimal, localcontext

import pytest
from pydantic import ValidationError

from data.validation import HOUR
from engine import run_backtest
from engine.metrics import return_risk_metrics
from guardrails.enums import SignalAction as A
from guardrails.models import EquityPoint
from strategies.base import OrderIntent
from tests.fixtures.engine import Scripted, candles, config, perpetual
from tests.fixtures.market_data import START


def curve(values: list[int]) -> tuple[EquityPoint, ...]:
    return tuple(
        EquityPoint(
            time=START + i * HOUR,
            equity=Decimal(value),
            cash=Decimal(value),
            margin=Decimal(0),
            unrealized_pnl=Decimal(0),
        )
        for i, value in enumerate(values)
    )


def test_annualized_sample_volatility_and_sharpe_reference() -> None:
    # Simple hourly returns are +10%, 0%. Mean=.05, sample variance=.005.
    volatility, sharpe = return_risk_metrics(curve([100, 110, 110]))
    assert volatility is not None and sharpe is not None
    with localcontext() as context:
        context.prec = 50
        assert abs(volatility - Decimal("43.8").sqrt() * 100) < Decimal("1e-40")
        assert abs(sharpe - Decimal(4380).sqrt()) < Decimal("1e-40")


def test_balanced_hourly_returns_have_zero_sharpe() -> None:
    volatility, sharpe = return_risk_metrics(curve([100, 110, 99]))
    assert volatility is not None and volatility > 0
    assert sharpe == 0


def test_nonzero_annual_benchmark_is_converted_geometrically() -> None:
    with localcontext() as context:
        context.prec = 50
        # A constructed benchmark with exactly 1% hourly return checks the conversion.
        annual = Decimal("1.01") ** 8760 - 1
        volatility, sharpe = return_risk_metrics(curve([100, 110, 110]), annual)
        assert volatility is not None and sharpe is not None
        assert abs(sharpe - Decimal("0.8") * Decimal(4380).sqrt()) < Decimal("1e-40")


@pytest.mark.parametrize("values", [[], [100], [100, 110], [100, 0, 0], [100, 110, 0, 0]])
def test_undefined_return_samples_are_null(values: list[int]) -> None:
    assert return_risk_metrics(curve(values)) == (None, None)


def test_terminal_zero_is_valid_but_zero_denominator_is_not() -> None:
    volatility, sharpe = return_risk_metrics(curve([100, 100, 0]))
    assert volatility is not None and sharpe is not None and sharpe < 0
    assert return_risk_metrics(curve([100, 100, 0, 0])) == (None, None)


def test_constant_returns_have_zero_volatility_and_undefined_sharpe() -> None:
    assert return_risk_metrics(curve([100, 100, 100])) == (Decimal(0), None)
    assert return_risk_metrics(curve([100, 110, 121])) == (Decimal(0), None)


def test_irregular_equity_intervals_are_rejected() -> None:
    points = curve([100, 110, 100])
    with pytest.raises(ValueError, match="equally spaced"):
        return_risk_metrics((points[0], points[2]))


@pytest.mark.parametrize(
    "value", [Decimal(-1), Decimal("-1.1"), Decimal("NaN"), Decimal("Infinity")]
)
def test_invalid_risk_free_rate(value: Decimal) -> None:
    with pytest.raises(ValueError):
        return_risk_metrics(curve([100, 110, 100]), value)
    with pytest.raises(ValidationError):
        config(3, risk_free_rate_annual=value)


def test_no_trades_and_flat_account_are_distinct_from_no_observations() -> None:
    result = run_backtest(config(3), candles([100] * 3), strategy=Scripted({}))
    assert result.summary.market_exposure_pct == 0
    assert result.summary.liquidation_count == 0 and result.summary.liquidation_rate_pct is None
    assert result.summary.volatility_annual_pct == 0 and result.summary.sharpe_ratio is None
    assert result.summary.periods_per_year == 8760


def test_closed_open_partial_and_reversal_exposure_use_holding_time() -> None:
    result = run_backtest(
        config(4), candles([100] * 4), strategy=Scripted({0: A.TARGET_LONG, 1: A.CLOSE})
    )
    assert result.summary.market_exposure_pct == 25
    opened = run_backtest(
        config(4, close_open_position_at_end=False),
        candles([100] * 4),
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    assert opened.summary.market_exposure_pct == 75
    partial = run_backtest(
        config(4),
        candles([100] * 4),
        strategy=Scripted({0: A.TARGET_LONG, 1: OrderIntent(A.CLOSE, Decimal("0.5"))}),
    )
    assert partial.summary.market_exposure_pct == 75
    reversed_result = run_backtest(
        perpetual(4), candles([100] * 4), strategy=Scripted({0: A.TARGET_LONG, 1: A.TARGET_SHORT})
    )
    assert reversed_result.summary.market_exposure_pct == 75


def test_opening_gap_and_intrabar_exits_follow_modeled_exposure_timestamps() -> None:
    gap = run_backtest(
        config(3, stop_loss_pct="10"),
        candles([100, 100, 80]),
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    assert abs(gap.summary.market_exposure_pct - Decimal(100) / 3) < Decimal("1e-25")
    bars = candles([100] * 3)
    bars[2] = bars[2].model_copy(update={"low": Decimal(80)})
    intrabar = run_backtest(
        config(3, stop_loss_pct="10"), bars, strategy=Scripted({0: A.TARGET_LONG})
    )
    assert abs(intrabar.summary.market_exposure_pct - Decimal(200) / 3) < Decimal("1e-25")


def test_liquidation_rate_counts_completed_trades() -> None:
    result = run_backtest(
        perpetual(5, leverage=5),
        candles([100, 100, 100, 100, 50]),
        strategy=Scripted({0: A.TARGET_LONG, 1: A.CLOSE, 2: A.TARGET_LONG}),
    )
    assert result.summary.trade_count == 2 and result.summary.liquidation_count == 1
    assert result.summary.liquidation_rate_pct == 50


@pytest.mark.parametrize("short", [False, True])
def test_trade_initial_risk_and_realized_r_multiple(short: bool) -> None:
    request = (
        perpetual(3, leverage=2, allocation_pct="50", stop_loss_pct="10")
        if short
        else config(3, stop_loss_pct="10")
    )
    result = run_backtest(
        request,
        candles([100, 100, 95 if short else 105]),
        strategy=Scripted({0: A.TARGET_SHORT if short else A.TARGET_LONG}),
    )
    trade = result.trades[0]
    assert trade.initial_risk_amount == 100 and trade.initial_risk_equity_pct == 10
    assert trade.initial_stop_price == (110 if short else 90)
    assert trade.net_pnl == 50 and trade.r_multiple == Decimal("0.5")


def test_r_multiple_includes_costs_in_reward_but_not_initial_price_risk() -> None:
    result = run_backtest(
        config(
            3, stop_loss_pct="10", fee_rate_open="0.01", fee_rate_close="0.01", slippage_bps="5"
        ),
        candles([100, 100, 105]),
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    trade = result.trades[0]
    assert trade.initial_risk_amount is not None and trade.r_multiple is not None
    assert abs(trade.r_multiple - trade.net_pnl / trade.initial_risk_amount) < Decimal("1e-25")
    assert trade.r_multiple < Decimal("0.5")


def test_partial_close_retains_original_trade_risk_denominator() -> None:
    result = run_backtest(
        config(4, stop_loss_pct="10"),
        candles([100, 100, 110, 120]),
        strategy=Scripted({0: A.TARGET_LONG, 1: OrderIntent(A.CLOSE, Decimal("0.5")), 2: A.CLOSE}),
    )
    assert result.trades[0].initial_risk_amount == 100
    assert result.trades[0].r_multiple == Decimal("1.5")


def test_trade_without_stop_has_no_invented_risk_estimate() -> None:
    result = run_backtest(
        config(3, take_profit_pct="10"),
        candles([100, 100, 105]),
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    trade = result.trades[0]
    assert trade.initial_stop_price is None and trade.initial_risk_amount is None
    assert trade.initial_risk_equity_pct is None and trade.r_multiple is None


def test_zero_equity_invalidates_subsequent_returns_and_adds_warning() -> None:
    result = run_backtest(
        perpetual(4, leverage=5), candles([100, 100, 50, 50]), strategy=Scripted({0: A.TARGET_LONG})
    )
    assert result.summary.volatility_annual_pct is None and result.summary.sharpe_ratio is None
    assert any("zero equity" in warning for warning in result.warnings)


def test_risk_metrics_preserve_global_decimal_context() -> None:
    expected = return_risk_metrics(curve([100, 110, 105, 120]))
    with localcontext() as context:
        context.prec = 6
        context.rounding = ROUND_DOWN
        assert return_risk_metrics(curve([100, 110, 105, 120])) == expected
