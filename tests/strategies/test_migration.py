"""Behavioral migration checks for all strategy identities and guardrails."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from data.validation import HOUR
from engine import run_backtest
from guardrails.enums import DirectionMode, PositionSide, StrategyId
from guardrails.enums import SignalAction as A
from guardrails.models import SUPPORTED_VERSIONS
from indicators.macd import MACDValue
from settings import load_config
from strategies.base import ConfigTransformer, History, PositionView
from strategies.common import matched_allocation_pct
from strategies.macd.v1 import MACDParameters, MACDv1
from strategies.registry import FACTORIES, create_strategy
from strategies.rsi_macd.v1 import CombinedParameters, RSIMACDv1
from strategies.rsi_macd.v4 import RSIMACDv4
from strategies.rsi_macd.v5 import CombinedV5Parameters, RSIMACDv5
from tests.fixtures.engine import candles
from tests.fixtures.market_data import START
from tests.fixtures.strategies import VERSIONS, strategy_config
from tests.strategies.test_strategies import context

ROOT = Path(__file__).resolve().parents[2]


def test_registry_covers_exactly_all_supported_versions() -> None:
    assert set(FACTORIES) == {
        (family, version) for family, versions in SUPPORTED_VERSIONS.items() for version in versions
    }
    assert len(FACTORIES) == 18


@pytest.mark.parametrize("family,version", VERSIONS)
def test_all_versions_execute_and_reconcile(family: str, version: str) -> None:
    # Abrupt drops followed by rebounds exercise RSI filters and band reentries.
    pattern = [100, 100, 99, 100, 80, 88, 94, 100, 120, 112, 106, 100]
    prices = (pattern * 9)[:100]
    request = strategy_config(
        family, version, fee_rate_open="0.0005", fee_rate_close="0.0005", slippage_bps="5"
    )
    result = run_backtest(request, candles(prices))
    assert result.summary.trade_count > 0
    assert result.summary.total_fees > 0
    assert result.open_position is None
    assert abs(result.summary.settlement_residual) < Decimal("1e-9")
    assert abs(
        sum((trade.net_pnl for trade in result.trades), Decimal(0)) - result.summary.net_pnl
    ) < Decimal("1e-9")
    assert all(trade.entry_time >= request.start_time + HOUR for trade in result.trades)
    assert type(result).model_validate_json(result.model_dump_json()) == result
    if (family == "rsi_macd" and version == "v6") or (
        family == "bollinger_mr" and version in ("v5", "v6")
    ):
        assert result.config.allocation_pct == matched_allocation_pct(request)


@pytest.mark.parametrize("family,version", VERSIONS)
def test_unknown_parameters_are_rejected(family: str, version: str) -> None:
    request = strategy_config(family, version)
    request = request.model_copy(
        update={"strategy_parameters": request.strategy_parameters | {"typo": 1}}
    )
    with pytest.raises(ValidationError):
        create_strategy(request)


@pytest.mark.parametrize("family,version", VERSIONS)
def test_config_identity_reuse_and_warmup_guards(family: str, version: str) -> None:
    request = strategy_config(family, version)
    strategy = create_strategy(request)
    if isinstance(strategy, ConfigTransformer):
        request = strategy.effective_config(request)
    strategy.validate_config(request)
    with pytest.raises(ValueError, match="requires"):
        strategy.validate_config(
            request.model_copy(
                update={"strategy_id": StrategyId.MACD if family != "macd" else StrategyId.RSI}
            )
        )
    strategy.on_bar(context([100], trading=False))
    with pytest.raises(ValueError, match="fresh"):
        strategy.validate_config(request)
    with pytest.raises(ValueError, match="warmup"):
        run_backtest(
            strategy_config(family, version, 6, start_time=START, warmup_bars=0), candles([100] * 6)
        )


def test_committed_yaml_examples_cover_every_version_and_validate_strategy() -> None:
    found = set()
    for path in (ROOT / "backtest_configs").rglob("*.yaml"):
        request = load_config(path, defaults_path=ROOT / "config/defaults.yaml")
        strategy = create_strategy(request)
        if isinstance(strategy, ConfigTransformer):
            request = strategy.effective_config(request)
        strategy.validate_config(request)
        assert request.warmup_bars >= strategy.required_warmup_bars
        found.add((request.strategy_id, request.strategy_version))
    assert found == set(FACTORIES)


@pytest.mark.parametrize(
    "mode,bull,bear",
    [
        (DirectionMode.LONG_ONLY, A.TARGET_LONG, A.CLOSE),
        (DirectionMode.SHORT_ONLY, A.CLOSE, A.TARGET_SHORT),
        (DirectionMode.LONG_SHORT, A.TARGET_LONG, A.TARGET_SHORT),
    ],
)
def test_real_macd_crosses_and_equality_on_current_bar(
    mode: DirectionMode, bull: A, bear: A
) -> None:
    strategy = MACDv1(MACDParameters(fast=2, slow=3, signal=2))
    # Four constant closes seed histogram=0. A rise crosses up, a fall crosses down.
    assert strategy.on_bar(context([100] * 4, mode, trading=False)) is None
    signal = strategy.on_bar(context([100] * 4 + [110], mode))
    assert signal is not None and signal.action is bull
    assert strategy.on_bar(context([100] * 4 + [110], mode)) is None
    signal = strategy.on_bar(context([100] * 4 + [110, 90], mode))
    assert signal is not None and signal.action is bear
    flat = MACDv1(MACDParameters(fast=2, slow=3, signal=2))
    assert flat.on_bar(context([100] * 5, mode)) is None


def test_macd_catchup_does_not_emit_an_old_crossing() -> None:
    strategy = MACDv1(MACDParameters(fast=2, slow=3, signal=2))
    assert strategy.on_bar(context([100] * 4 + [110, 111])) is None
    with pytest.raises(ValueError, match="earlier"):
        strategy.on_bar(context([100]))
    bars = list(candles([100] * 4 + [110, 111, 112]))
    bars[5] = bars[5].model_copy(update={"time": START})
    with pytest.raises(ValueError, match="History changed"):
        strategy.on_bar(replace(context([100] * 7), history=History(tuple(bars), 7)))


@pytest.mark.parametrize(
    "rsi,macd,signal,side,expected",
    [
        (20, 1, 0, None, A.TARGET_LONG),
        (20, 0, 0, None, None),
        (80, -1, 0, None, A.TARGET_SHORT),
        (50, -1, 0, PositionSide.LONG, None),
        (80, 1, 0, PositionSide.LONG, A.CLOSE),
        (80, -1, 0, PositionSide.LONG, A.TARGET_SHORT),
        (20, -1, 0, PositionSide.SHORT, A.CLOSE),
        (20, 1, 0, PositionSide.SHORT, A.TARGET_LONG),
        (38, 1, 0, None, None),
        (70, -1, 0, None, None),
    ],
)
def test_combined_state_filter_and_independent_rsi_exit(
    rsi: int, macd: int, signal: int, side: PositionSide | None, expected: A | None
) -> None:
    strategy = RSIMACDv1()
    ctx = context([100], DirectionMode.LONG_SHORT)
    if side is not None:
        ctx = replace(ctx, position=PositionView(side, Decimal(1), Decimal(100), START))
    intent = strategy._decide(
        Decimal(rsi), MACDValue(Decimal(macd), Decimal(signal), Decimal(macd - signal)), ctx
    )
    assert (intent.action if intent else None) is expected


@pytest.mark.parametrize(
    "side,rsi,reset,macd", [(PositionSide.LONG, 20, 38, 1), (PositionSide.SHORT, 80, 70, -1)]
)
@pytest.mark.parametrize("reason", ["stop_loss", "take_profit"])
def test_combined_v4_lock_requires_rsi_reset(
    side: PositionSide, rsi: int, reset: int, macd: int, reason: str
) -> None:
    strategy = RSIMACDv4()
    value = MACDValue(Decimal(macd), Decimal(0), Decimal(macd))
    selected = 0 if side is PositionSide.LONG else 1
    assert strategy._entries(Decimal(rsi), value)[selected]
    strategy.on_risk_exit(side, reason)
    assert not strategy._entries(Decimal(rsi), value)[selected]
    strategy._entries(Decimal(reset), value)
    assert strategy._entries(Decimal(rsi), value)[selected]


@pytest.mark.parametrize(
    "lock,long_locked,short_locked",
    [
        ("none", False, False),
        ("long_only", True, False),
        ("short_only", False, True),
        ("both", True, True),
    ],
)
def test_combined_v5_lock_selection(lock: Any, long_locked: bool, short_locked: bool) -> None:
    strategy = RSIMACDv5(CombinedV5Parameters(reentry_lock=lock))
    for side in PositionSide:
        strategy.on_risk_exit(side, "liquidation")
    assert not strategy._locked_sides
    for side in PositionSide:
        strategy.on_risk_exit(side, "stop_loss")
    assert (PositionSide.LONG in strategy._locked_sides) is long_locked
    assert (PositionSide.SHORT in strategy._locked_sides) is short_locked


@pytest.mark.parametrize(
    "parameters",
    [
        {"fast": True},
        {"fast": 3, "slow": 3},
        {"signal": "2"},
        {"rsi_period": False},
        {"lower": "NaN"},
        {"lower": 80, "upper": 70},
    ],
)
def test_combined_parameter_guardrails(parameters: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        CombinedParameters.model_validate(parameters)


def test_directional_parameters_require_complete_valid_sides() -> None:
    invalid: tuple[dict[str, Any], ...] = (
        {"long": {"stop_loss_pct": 4, "take_profit_pct": 8}},
        {"long": {}, "short": {}},
        {
            "long": {"stop_loss_pct": 0, "take_profit_pct": 8},
            "short": {"stop_loss_pct": 2, "take_profit_pct": 4},
        },
    )
    for value in invalid:
        with pytest.raises(ValidationError):
            CombinedV5Parameters.model_validate({"directional_protection": value})


@pytest.mark.parametrize("family,version", VERSIONS)
def test_version_protection_contracts_reject_wrong_common_settings(
    family: str, version: str
) -> None:
    request = strategy_config(family, version)
    strategy = create_strategy(request)
    if family == "bollinger_mr" or version == "v1":
        request = request.model_copy(update={"stop_loss_pct": Decimal(2)})
    elif version == "v2":
        request = request.model_copy(update={"take_profit_pct": Decimal(4)})
    else:
        request = request.model_copy(update={"stop_loss_pct": None})
    if isinstance(strategy, ConfigTransformer):
        request = strategy.effective_config(request)
    with pytest.raises(ValueError):
        strategy.validate_config(request)


def test_later_combined_versions_require_perpetual_market() -> None:
    for version in ("v4", "v5", "v6"):
        request = strategy_config(
            "rsi_macd", version, market_type="spot", symbol="BTC/USDT", direction_mode="long_only"
        )
        strategy = create_strategy(request)
        if isinstance(strategy, ConfigTransformer):
            request = strategy.effective_config(request)
        with pytest.raises(ValueError, match="perpetual"):
            strategy.validate_config(request)


@pytest.mark.parametrize("version", ["v4", "v5", "v6"])
def test_selected_directional_protection_and_legacy_reference(version: str) -> None:
    from report_jobs.legacy_reference import compare, reference_run

    request = strategy_config("rsi_macd", version)
    parameters = request.strategy_parameters | {
        "directional_protection": {
            "long": {"stop_loss_pct": "4", "take_profit_pct": "12"},
            "short": {"stop_loss_pct": "2", "take_profit_pct": "4"},
        }
    }
    if version != "v4":
        parameters["reentry_lock"] = "short_only"
    request = type(request).model_validate(
        request.model_dump()
        | dict(strategy_parameters=parameters, stop_loss_pct=None, take_profit_pct=None)
    )
    strategy = create_strategy(request)
    assert isinstance(strategy, RSIMACDv4)
    long = strategy.protection_for(PositionSide.LONG, request)
    short = strategy.protection_for(PositionSide.SHORT, request)
    assert (long.stop_loss_pct, long.take_profit_pct) == (Decimal(4), Decimal(12))
    assert (short.stop_loss_pct, short.take_profit_pct) == (Decimal(2), Decimal(4))
    bars = tuple(candles(([100, 100, 99, 100, 80, 88, 94, 100, 120, 112, 106, 100] * 9)[:100]))
    current = run_backtest(request, bars)
    reference = reference_run(ROOT, request, bars, ())
    assert current.summary.trade_count > 0
    assert compare(current, reference)["status"] == "matched"
    if version == "v4":
        assert reference["reference_adapter"] == "legacy_v5_both_locks_for_directional_v4"


@pytest.mark.parametrize("version", ["v5", "v6"])
@pytest.mark.parametrize("reason", ["stop_loss", "take_profit"])
def test_selected_v5_v6_only_short_reentry_waits_for_rsi_reset(version: str, reason: str) -> None:
    request = load_config(
        ROOT / f"backtest_configs/rsi_macd/{version}/fut_ls_1x_lsl4_ltp12_ssl2_stp4.yaml",
        defaults_path=None,
    )
    strategy = create_strategy(request)
    assert isinstance(strategy, RSIMACDv5)
    long_macd = MACDValue(Decimal(1), Decimal(0), Decimal(1))
    short_macd = MACDValue(Decimal(-1), Decimal(0), Decimal(-1))
    assert strategy._entries(Decimal(20), long_macd)[0]
    strategy.on_risk_exit(PositionSide.LONG, reason)
    assert strategy._entries(Decimal(20), long_macd)[0]
    assert PositionSide.LONG not in strategy._locked_sides
    assert strategy._entries(Decimal(80), short_macd)[1]
    strategy.on_risk_exit(PositionSide.SHORT, reason)
    assert not strategy._entries(Decimal(80), short_macd)[1]
    assert PositionSide.SHORT in strategy._locked_sides
    strategy._entries(Decimal(70), short_macd)
    assert strategy._entries(Decimal(80), short_macd)[1]
