"""Common execution/accounting tests with hand-calculated expectations."""

from decimal import ROUND_DOWN, Decimal, localcontext

import pytest
from pydantic import ValidationError

from data.validation import HOUR
from engine import run_backtest
from guardrails.enums import SignalAction as A
from guardrails.errors import DataValidationError
from guardrails.models import FundingRate
from strategies.base import History, OrderIntent
from tests.fixtures.engine import Scripted, candles, config, perpetual
from tests.fixtures.market_data import START


def test_signal_uses_next_open_never_its_own_close() -> None:
    bars = candles([100, 115, 120], opens=[100, 110, 120])
    strategy = Scripted({0: A.TARGET_LONG, 1: A.CLOSE})
    result = run_backtest(config(3), bars, strategy=strategy)
    trade = result.trades[0]
    assert trade.entry_time == START + HOUR and trade.entry_price == 110
    assert trade.exit_time == START + 2 * HOUR and trade.exit_price == 120
    assert abs(trade.net_pnl - Decimal("90.909090909091")) < Decimal("1e-10")
    assert result.summary.settlement_residual == 0
    assert [len(c.history) for c in strategy.contexts] == [1, 2, 3]


def test_fees_are_budgeted_at_entry_and_charged_on_both_fills() -> None:
    result = run_backtest(
        config(3, fee_rate_open="0.01", fee_rate_close="0.01"),
        candles([100] * 3),
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    assert result.summary.order_count == 2
    assert result.summary.total_fees == Decimal("19.801980198020")
    assert result.summary.ending_equity == Decimal("980.198019801980")
    assert result.trades[0].net_pnl == -result.summary.total_fees
    assert result.equity_curve[2].cash >= 0


@pytest.mark.parametrize("short", [False, True])
def test_slippage_is_adverse_on_entry_and_exit(short: bool) -> None:
    request = perpetual(3, slippage_bps="100") if short else config(3, slippage_bps="100")
    result = run_backtest(
        request,
        candles([100] * 3),
        strategy=Scripted({0: A.TARGET_SHORT if short else A.TARGET_LONG}),
    )
    assert result.trades[0].entry_price == (99 if short else 101)
    assert result.trades[0].exit_price == (101 if short else 99)
    assert result.summary.net_pnl < 0 and result.summary.settlement_residual == 0


@pytest.mark.parametrize("leverage", [1, 2, 3, 4, 5])
def test_integer_leverage_sizing(leverage: int) -> None:
    result = run_backtest(
        perpetual(3, leverage=leverage),
        candles([100, 100, 110]),
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    assert result.trades[0].quantity == leverage * 10
    assert result.summary.net_pnl == leverage * 100


def test_target_reversal_closes_then_opens_and_charges_both_legs() -> None:
    result = run_backtest(
        perpetual(4, fee_rate_open="0.001", fee_rate_close="0.001"),
        candles([100, 100, 110, 100]),
        strategy=Scripted({0: A.TARGET_LONG, 1: A.TARGET_SHORT}),
    )
    assert len(result.trades) == 2 and result.summary.order_count == 4
    assert result.trades[0].exit_reason == "reversal"
    assert result.trades[0].exit_time == result.trades[1].entry_time
    assert [f.side for f in result.fills] == ["buy", "sell", "sell", "buy"]
    assert sum((f.fee for f in result.fills), Decimal(0)) == result.summary.total_fees
    assert sum((t.net_pnl for t in result.trades), Decimal(0)) == result.summary.net_pnl


@pytest.mark.parametrize("second", [A.TARGET_LONG, A.OPEN_LONG, A.OPEN_SHORT])
def test_no_pyramiding_or_implicit_open_reversal(second: A) -> None:
    result = run_backtest(
        perpetual(4), candles([100] * 4), strategy=Scripted({0: A.OPEN_LONG, 1: second})
    )
    assert result.summary.order_count == 2 and len(result.trades) == 1
    assert result.trades[0].position_side == "long"


@pytest.mark.parametrize(
    "side,rate,expected",
    [
        (A.TARGET_LONG, "0.001", -1),
        (A.TARGET_SHORT, "0.001", 1),
        (A.TARGET_LONG, "-0.001", 1),
        (A.TARGET_SHORT, "-0.001", -1),
    ],
)
def test_funding_direction_and_boundary_order(side: A, rate: str, expected: int) -> None:
    # At t=1 the account is flat before entry; t=2 charges the carried position before its close.
    events = [
        FundingRate(
            time=START + i * HOUR, rate=Decimal(rate), mark_price=Decimal(100), source="test"
        )
        for i in [1, 2]
    ]
    request = perpetual(
        3,
        funding_mode="strict",
        expected_funding_times=[e.time for e in events],
        funding_schedule_source="test",
    )
    result = run_backtest(
        request, candles([100] * 3), funding=events, strategy=Scripted({0: side, 1: A.CLOSE})
    )
    assert result.summary.total_funding == expected
    assert result.summary.net_pnl == expected
    assert result.summary.settlement_residual == 0


def test_intrabar_funding_uses_historical_mark_price() -> None:
    event = FundingRate(
        time=START + HOUR + HOUR / 2, rate=Decimal("0.001"), mark_price=Decimal(120), source="test"
    )
    request = perpetual(
        3,
        funding_mode="strict",
        expected_funding_times=[event.time],
        funding_schedule_source="test",
    )
    result = run_backtest(
        request, candles([100] * 3), funding=[event], strategy=Scripted({0: A.TARGET_LONG})
    )
    assert result.summary.total_funding == Decimal("-1.2")


@pytest.mark.parametrize(
    "kind", ["missing_schedule", "missing_event", "missing_mark", "spot_event"]
)
def test_invalid_funding_inputs(kind: str) -> None:
    event = FundingRate(time=START + HOUR, rate=Decimal("0.001"), source="test")
    request = perpetual(3, funding_mode="strict")
    rates = [event]
    if kind == "spot_event":
        request = config(3)
    elif kind != "missing_schedule":
        request = perpetual(
            3,
            funding_mode="strict",
            expected_funding_times=[event.time],
            funding_schedule_source="test",
        )
        if kind == "missing_event":
            rates = []
    with pytest.raises(DataValidationError):
        run_backtest(
            request, candles([100] * 3), funding=rates, strategy=Scripted({0: A.TARGET_LONG})
        )


@pytest.mark.parametrize(
    "short,reason,price",
    [
        (False, "stop_loss", 85),
        (False, "take_profit", 115),
        (True, "stop_loss", 115),
        (True, "take_profit", 85),
    ],
)
def test_opening_gaps_fill_at_open_before_queued_orders(
    short: bool, reason: str, price: int
) -> None:
    request = (
        perpetual(3, stop_loss_pct="10", take_profit_pct="10")
        if short
        else config(3, stop_loss_pct="10", take_profit_pct="10")
    )
    result = run_backtest(
        request,
        candles([100, 100, price]),
        strategy=Scripted({0: A.TARGET_SHORT if short else A.TARGET_LONG, 1: A.CLOSE}),
    )
    assert result.trades[0].exit_reason == reason
    assert result.trades[0].exit_price == price
    assert result.trades[0].exit_time == START + 2 * HOUR
    assert result.summary.order_count == 2


@pytest.mark.parametrize("short", [False, True])
def test_ambiguous_sl_and_tp_choose_stop(short: bool) -> None:
    bars = candles([100] * 3)
    bars[2] = bars[2].model_copy(update={"low": Decimal(85), "high": Decimal(115)})
    request = (
        perpetual(3, stop_loss_pct="10", take_profit_pct="10")
        if short
        else config(3, stop_loss_pct="10", take_profit_pct="10")
    )
    result = run_backtest(
        request, bars, strategy=Scripted({0: A.TARGET_SHORT if short else A.TARGET_LONG})
    )
    assert result.trades[0].exit_reason == "stop_loss"
    assert result.trades[0].exit_price == (110 if short else 90)
    assert result.trades[0].exit_time == START + 3 * HOUR


@pytest.mark.parametrize("short", [False, True])
def test_liquidation_gap_caps_loss_at_collateral(short: bool) -> None:
    price = 200 if short else 50
    result = run_backtest(
        perpetual(3, leverage=5),
        candles([100, 100, price]),
        strategy=Scripted({0: A.TARGET_SHORT if short else A.TARGET_LONG}),
    )
    trade = result.trades[0]
    assert trade.liquidated and trade.exit_reason == "liquidation"
    assert result.summary.ending_equity == 0
    assert trade.limited_loss_adjustment > 0 and trade.price_pnl < -1000
    assert trade.net_pnl == -1000 and result.summary.settlement_residual == 0


def test_ambiguous_liquidation_takes_priority_over_stop_and_target() -> None:
    bars = candles([100] * 3)
    bars[2] = bars[2].model_copy(update={"low": Decimal(70), "high": Decimal(120)})
    result = run_backtest(
        perpetual(3, leverage=5, stop_loss_pct="10", take_profit_pct="10"),
        bars,
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    assert result.trades[0].exit_reason == "liquidation"


def test_partial_close_retains_position_and_aggregates_trade() -> None:
    result = run_backtest(
        config(4),
        candles([100, 100, 110, 120]),
        strategy=Scripted({0: A.TARGET_LONG, 1: OrderIntent(A.CLOSE, Decimal("0.5")), 2: A.CLOSE}),
    )
    assert result.summary.order_count == 3 and result.summary.trade_count == 1
    assert result.trades[0].exit_price == 115
    assert result.summary.net_pnl == 150 and result.summary.settlement_residual == 0


def test_unclosed_position_is_marked_to_market() -> None:
    result = run_backtest(
        config(3, close_open_position_at_end=False),
        candles([100, 100, 110]),
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    assert result.open_position is not None and not result.trades
    assert result.summary.ending_equity == 1100 and result.summary.unrealized_pnl == 100
    assert result.summary.win_rate_pct is None and result.summary.profit_factor is None


def test_last_bar_signals_never_fill() -> None:
    result = run_backtest(config(2), candles([100, 100]), strategy=Scripted({1: A.TARGET_LONG}))
    assert not result.fills and result.summary.ending_equity == 1000
    assert any("Final-bar" in warning for warning in result.warnings)


def test_direction_violations_fail() -> None:
    with pytest.raises(ValueError, match="direction_mode"):
        run_backtest(config(2), candles([100, 100]), strategy=Scripted({0: A.TARGET_SHORT}))


@pytest.mark.parametrize("indices", [[0, 2], [0, 0, 1], [1, 0, 2]])
def test_input_gaps_duplicates_and_order_fail(indices: list[int]) -> None:
    bars = candles([100] * 3)
    with pytest.raises(DataValidationError):
        run_backtest(config(3), [bars[i] for i in indices], strategy=Scripted({}))


def test_history_cannot_expose_future_candles() -> None:
    bars = tuple(candles([100, 101, 102]))
    history = History(bars, 1)
    assert len(history) == 1 and history[-1] is bars[0]
    assert history[:] == (bars[0],) and history[:100] == (bars[0],)
    with pytest.raises(IndexError):
        _ = history[1]


@pytest.mark.parametrize("fraction", [Decimal(0), Decimal(-1), Decimal(2), Decimal("NaN")])
def test_invalid_intents(fraction: Decimal) -> None:
    with pytest.raises(ValueError):
        OrderIntent(A.CLOSE, fraction)
    with pytest.raises(ValueError):
        OrderIntent(A.TARGET_LONG, Decimal("0.5"))


def test_engine_is_independent_of_global_precision_and_results_round_trip() -> None:
    request = config(3, fee_rate_open="0.001", fee_rate_close="0.001", slippage_bps="5")
    reference = run_backtest(
        request, candles([100, 100, 110]), strategy=Scripted({0: A.TARGET_LONG})
    )
    with localcontext() as context:
        context.prec = 6
        context.rounding = ROUND_DOWN
        result = run_backtest(
            request, candles([100, 100, 110]), strategy=Scripted({0: A.TARGET_LONG})
        )
    assert result == reference
    assert type(result).model_validate_json(result.model_dump_json()) == result


def test_known_opening_tp_gap_precedes_later_intrabar_sl_touch() -> None:
    bars = candles([100, 100, 100], opens=[100, 100, 115])
    bars[2] = bars[2].model_copy(update={"low": Decimal(80), "high": Decimal(116)})
    result = run_backtest(
        config(3, stop_loss_pct="10", take_profit_pct="10"),
        bars,
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    assert result.trades[0].exit_reason == "take_profit"
    assert result.trades[0].exit_price == 115
    assert result.trades[0].exit_time == START + 2 * HOUR


def test_stop_trigger_uses_actual_entry_fill_and_exit_pays_slippage_and_fee() -> None:
    bars = candles([100] * 3)
    bars[2] = bars[2].model_copy(update={"low": Decimal(80)})
    result = run_backtest(
        config(
            3, stop_loss_pct="10", slippage_bps="100", fee_rate_open="0.01", fee_rate_close="0.01"
        ),
        bars,
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    trade = result.trades[0]
    assert trade.entry_price == 101
    assert trade.exit_price == Decimal("89.991")  # 101 * 0.9 * 0.99
    assert trade.fees > 0 and result.summary.settlement_residual == 0


def test_funding_without_mark_uses_past_close_not_current_close() -> None:
    event = FundingRate(time=START + HOUR + HOUR / 2, rate=Decimal("0.001"), source="fixture")
    result = run_backtest(
        perpetual(3),
        candles([100, 200, 200], opens=[100, 100, 200]),
        funding=[event],
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    assert result.summary.total_funding == -1


def test_funding_can_trigger_liquidation_without_negative_free_cash() -> None:
    event = FundingRate(
        time=START + 2 * HOUR, rate=Decimal(1), mark_price=Decimal(100), source="fixture"
    )
    result = run_backtest(
        perpetual(
            3,
            funding_mode="strict",
            expected_funding_times=[event.time],
            funding_schedule_source="fixture",
        ),
        candles([100] * 3),
        funding=[event],
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    assert result.trades[0].liquidated and result.summary.ending_equity == 0
    assert result.summary.total_funding == -1000
    assert result.summary.settlement_residual == 0


def test_cash_left_outside_isolated_position_is_not_lost_in_gap() -> None:
    result = run_backtest(
        perpetual(3, leverage=5, allocation_pct="50"),
        candles([100, 100, 50]),
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    assert result.summary.ending_equity == 500
    assert result.trades[0].net_pnl == -500


def test_partial_close_costs_and_funding_reconcile_with_equity() -> None:
    events = [
        FundingRate(
            time=START + 2 * HOUR, rate=Decimal("0.001"), mark_price=Decimal(100), source="test"
        ),
        FundingRate(
            time=START + 3 * HOUR, rate=Decimal("0.001"), mark_price=Decimal(110), source="test"
        ),
    ]
    result = run_backtest(
        perpetual(4, fee_rate_open="0.001", fee_rate_close="0.001"),
        candles([100, 100, 110, 120]),
        funding=events,
        strategy=Scripted({0: A.TARGET_LONG, 1: OrderIntent(A.CLOSE, Decimal("0.5")), 2: A.CLOSE}),
    )
    trade = result.trades[0]
    assert trade.net_pnl == trade.gross_pnl - trade.fees + trade.funding
    assert abs(result.summary.net_pnl - trade.net_pnl) <= Decimal("1e-10")
    assert abs(result.summary.settlement_residual) <= Decimal("1e-10")


def test_drawdown_is_calculated_from_account_equity_points() -> None:
    result = run_backtest(
        config(4), candles([100, 100, 90, 120]), strategy=Scripted({0: A.TARGET_LONG})
    )
    assert result.summary.max_drawdown == 100
    assert result.summary.max_drawdown_pct == 10
    assert result.summary.ending_equity == 1200


def test_invalid_candle_model_copy_does_not_bypass_validation() -> None:
    bars = candles([100] * 3)
    bars[1] = bars[1].model_copy(update={"low": Decimal(105)})
    with pytest.raises(ValidationError):
        run_backtest(config(3), bars, strategy=Scripted({0: A.TARGET_LONG}))


def test_profit_factor_and_win_rate_from_closed_trade_net_results() -> None:
    result = run_backtest(
        config(5),
        candles([100, 100, 110, 110, 100]),
        strategy=Scripted({0: A.TARGET_LONG, 1: A.CLOSE, 2: A.TARGET_LONG, 3: A.CLOSE}),
    )
    assert [t.net_pnl for t in result.trades] == [100, -100]
    assert result.summary.net_pnl == 0
    assert result.summary.win_rate_pct == 50 and result.summary.profit_factor == 1


def test_liquidation_fee_is_charged_at_the_liquidation_fill() -> None:
    from engine.accounting import money

    bars = candles([100] * 3)
    bars[2] = bars[2].model_copy(update={"low": Decimal(80)})
    result = run_backtest(
        perpetual(3, leverage=5, maintenance_margin_rate="0", liquidation_fee_rate="0.01"),
        bars,
        strategy=Scripted({0: A.TARGET_LONG}),
    )
    trade = result.trades[0]
    assert trade.liquidated
    assert trade.fees == money(trade.quantity * trade.exit_price * Decimal("0.01"))
    assert trade.fees > 0 and result.summary.ending_equity == 0
