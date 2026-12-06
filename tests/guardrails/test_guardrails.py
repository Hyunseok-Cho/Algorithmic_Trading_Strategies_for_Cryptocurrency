"""Boundary and cross-field validation tests for shared research inputs."""

from decimal import Decimal
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from guardrails.enums import MarketType
from guardrails.models import BacktestConfig, Candle
from guardrails.types import Leverage


def request(**changes: Any) -> dict[str, Any]:
    return {
        "market_type": "spot",
        "symbol": "BTC/USDT",
        "start_time": "2024-01-01T00:00:00Z",
        "end_time": "2024-02-01T00:00:00Z",
        "strategy_id": "rsi",
        "initial_capital": "1000",
        "fee_rate_open": "0.0005",
        "fee_rate_close": "0.0005",
        "slippage_bps": "5",
        **changes,
    }


@pytest.mark.parametrize("value", [1, 2, 5])
def test_leverage_accepts_integer_boundaries(value: int) -> None:
    assert TypeAdapter(Leverage).validate_python(value) == value


@pytest.mark.parametrize("value", [0, 6, -1, "2", 2.0, True, None])
def test_leverage_rejects_coercion_and_out_of_range(value: Any) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(Leverage).validate_python(value)


def test_exact_money_and_utc_normalization() -> None:
    config = BacktestConfig.model_validate(request(start_time="2024-01-01T01:00:00+01:00"))
    assert config.market_type is MarketType.SPOT
    assert config.initial_capital == Decimal("1000")
    assert config.start_time.isoformat() == "2024-01-01T00:00:00+00:00"
    with pytest.raises(ValidationError):
        config.__setattr__("leverage", 2)


@pytest.mark.parametrize(
    "changes",
    [
        {"leverage": 2},
        {"direction_mode": "short_only"},
        {"symbol": "BTC/USDT:USDT"},
        {"market_type": "future"},
        {"strategy_id": "donchian"},
        {"strategy_id": "rsi", "strategy_version": "v4"},
        {"start_time": "2024-01-01"},
        {"start_time": "2024-01-01T00:01:00Z"},
        {"end_time": "2024-01-01T00:00:00Z"},
        {"end_time": "2023-01-01T00:00:00Z"},
        {"timeframe": "5m"},
        {"initial_capital": 0},
        {"initial_capital": "NaN"},
        {"fee_rate_open": 1},
        {"fee_rate_close": -1},
        {"slippage_bps": 10000},
        {"allocation_pct": 101},
        {"warmup_bars": True},
        {"warmup_bars": -1},
        {"stop_loss_pct": 0},
        {"take_profit_pct": 100},
        {"position_mode": "hedge"},
        {"close_open_position_at_end": "yes"},
        {"unknown_field": 1},
        {"strategy_version": "v2"},
        {"strategy_version": "v2", "stop_loss_pct": 2, "take_profit_pct": 4},
        {"strategy_version": "v3", "stop_loss_pct": 2},
    ],
)
def test_invalid_requests_are_rejected(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        BacktestConfig.model_validate(request(**changes))


def test_perpetual_market_and_margin_rules() -> None:
    payload = request(
        market_type="perpetual", symbol="BTC/USDT:USDT", leverage=5, direction_mode="long_short"
    )
    assert BacktestConfig.model_validate(payload).leverage == 5
    payload["maintenance_margin_rate"] = "0.2"
    with pytest.raises(ValidationError, match="safety buffer"):
        BacktestConfig.model_validate(payload)


@pytest.mark.parametrize(
    "times",
    [
        ["2024-01-01T08:00:00Z", "2024-01-01T08:00:00Z"],
        ["2024-01-01T08:00:00Z", "2024-01-01T00:00:00Z"],
        ["2024-02-01T00:00:00Z"],
        ["2023-12-31T23:00:00Z"],
    ],
)
def test_funding_schedule_rejects_invalid_order_and_coverage(times: list[str]) -> None:
    with pytest.raises(ValidationError):
        BacktestConfig.model_validate(request(expected_funding_times=times))


def test_candle_price_invariants() -> None:
    payload = dict(
        time="2024-01-01T00:00:00Z", open="100", high="110", low="90", close="105", volume="0"
    )
    assert Candle.model_validate(payload).volume == 0
    for changes in ({"low": "106"}, {"high": "99"}, {"volume": "-1"}, {"open": "Infinity"}):
        with pytest.raises(ValidationError):
            Candle.model_validate(payload | changes)


@pytest.mark.parametrize(
    "strategy,count", [("rsi", 3), ("macd", 3), ("rsi_macd", 6), ("bollinger_mr", 6)]
)
def test_declared_strategy_versions(strategy: str, count: int) -> None:
    for number in range(1, count + 1):
        changes: dict[str, Any] = {"strategy_id": strategy, "strategy_version": f"v{number}"}
        if strategy == "rsi" and number >= 2:
            changes["stop_loss_pct"] = 2
        if strategy == "rsi" and number == 3:
            changes["take_profit_pct"] = 4
        assert BacktestConfig.model_validate(request(**changes)).strategy_version == f"v{number}"


def test_funding_schedule_normalizes_offsets_and_accepts_boundaries() -> None:
    config = BacktestConfig.model_validate(
        request(expected_funding_times=["2024-01-01T01:00:00+01:00", "2024-01-01T08:00:00Z"])
    )
    assert config.expected_funding_times is not None
    assert config.expected_funding_times[0] == config.start_time


def test_nested_nonfinite_strategy_parameters_are_rejected() -> None:
    with pytest.raises(ValidationError):
        BacktestConfig.model_validate(request(strategy_parameters={"nested": [float("nan")]}))


@pytest.mark.parametrize(
    "market,symbol",
    [
        ("spot", "ETH/USDT"),
        ("perpetual", "ETH/USDT:USDT"),
        ("spot", "BTC/USDT:USDT"),
        ("perpetual", "BTC/USDT"),
    ],
)
def test_symbols_are_btc_only_and_market_specific(market: str, symbol: str) -> None:
    with pytest.raises(ValidationError):
        BacktestConfig.model_validate(request(market_type=market, symbol=symbol))


def test_symbol_enum_serializes_to_existing_yaml_value() -> None:
    from guardrails.enums import Symbol

    config = BacktestConfig.model_validate(request())
    assert config.symbol is Symbol.BTC_SPOT
    assert config.model_dump(mode="json")["symbol"] == "BTC/USDT"
