"""Explicit, offline-only bridge to untouched legacy source for migration parity checks."""

import gzip
import importlib
import json
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from guardrails.models import BacktestConfig, BacktestResult, Candle, FundingRate
from guardrails.reporting import ReportResult


def reference_run(
    root: Path, config: BacktestConfig, bars: tuple[Candle, ...], rates: tuple[FundingRate, ...]
) -> dict[str, Any]:
    legacy_source = str(root / "backend/src")
    if legacy_source not in sys.path:
        sys.path.insert(0, legacy_source)
    family, version = config.strategy_id.value, config.strategy_version
    if family == "rsi":
        module = (
            "trading_lab.strategies.RSI_MACD.RSI.strategy"
            if version == "v1"
            else f"trading_lab.strategies.RSI_MACD.RSI.versions.{version}.strategy"
        )
    else:
        module = f"backend_dev.strategies.{family}.{version}"
    parameters = dict(config.strategy_parameters)
    directional_v4 = (
        family == "rsi_macd"
        and version == "v4"
        and parameters.get("directional_protection") is not None
    )
    if directional_v4:
        # Legacy V4 lacks asymmetric protection. Use the explicitly equivalent
        # legacy V5 both-lock branch as a reference for this new V4 extension.
        module = "backend_dev.strategies.rsi_macd.v5"
        parameters["reentry_lock"] = "both"
    elif family == "rsi_macd" and version == "v4":
        parameters.pop("directional_protection", None)
    if family == "bollinger_mr" and version != "v1":
        if parameters.pop("exit_middle", "dynamic") != "dynamic":
            raise ValueError("Legacy version does not support fixed middle")
        if version in ("v4", "v5", "v6") and parameters.get("short_exit_at_middle") is False:
            parameters.pop("short_exit_at_middle")
    strategy = importlib.import_module(module).UserStrategy(**parameters)
    if directional_v4:
        strategy.strategy_version = "v4"
    dto = importlib.import_module("trading_lab.application.dto")
    values = config.model_dump(mode="json", exclude={"risk_free_rate_annual"})
    values["strategy_parameters"] = parameters
    request = dto.BacktestRequest.model_validate(values)
    if hasattr(strategy, "effective_request"):
        request = strategy.effective_request(request)
    domain = importlib.import_module("trading_lab.domain.models")
    old_bars = tuple(
        domain.Candle(bar.time, bar.open, bar.high, bar.low, bar.close, bar.volume) for bar in bars
    )
    old_rates = tuple(
        domain.FundingRate(rate.time, rate.rate, rate.source, rate.mark_price) for rate in rates
    )
    protective = (family in ("macd", "rsi_macd") and version != "v1") or (
        family == "bollinger_mr" and version in ("v4", "v5", "v6")
    )
    engine = importlib.import_module(
        "backend_dev.backtesting.engine" if protective else "trading_lab.backtesting.engine"
    )
    portfolio, curve, assumptions, warnings = engine.run_engine(
        request, old_bars, strategy, old_rates
    )
    metrics = importlib.import_module("trading_lab.backtesting.metrics")
    summary, daily = metrics.calculate_metrics(request, portfolio, curve, old_bars)
    counters: dict[str, int] = {}
    for exported, attribute in (
        ("deferred_center_signals", "deferred_signals"),
        ("skipped_short_signals", "skipped_short_signals"),
        ("short_stop_events", "short_stop_events"),
        ("remaining_short_skips", "remaining_short_skips"),
        ("skipped_long_signals", "skipped_long_signals"),
        ("long_stop_events", "long_stop_events"),
        ("remaining_long_skips", "remaining_long_skips"),
    ):
        if hasattr(strategy, attribute):
            counters[exported] = getattr(strategy, attribute)
    deferred = sorted(getattr(strategy, "deferred_entries", ()))
    if hasattr(strategy, "deferred_entries"):
        counters["trades_with_deferred_exit"] = len(deferred)
        counters["deferred_trades_closed_profitable"] = sum(
            trade.entry_time in strategy.deferred_entries and trade.net_pnl > 0
            for trade in portfolio.trades
        )
    band_snapshots = [
        dict(time=time, middle=bands.middle, lower=bands.lower, upper=bands.upper)
        for time, bands in sorted(getattr(strategy, "signal_bands", {}).items())
    ]
    position = portfolio.position
    return {
        "reference_adapter": "legacy_v5_both_locks_for_directional_v4" if directional_v4 else None,
        "strategy_diagnostics": {
            "counters": counters,
            "signal_bands": band_snapshots,
            "deferred_entry_times": deferred,
        },
        "request": request.model_dump(mode="json"),
        "summary": summary,
        "trades": [trade.model_dump() for trade in portfolio.trades],
        "equity_curve": [point.model_dump() for point in curve],
        "daily_statistics": daily,
        "order_count": portfolio.order_count,
        "open_position": None
        if position is None
        else {
            "side": position.side,
            "entry_time": position.entry_time,
            "entry_price": position.entry_price,
            "quantity": position.quantity,
            "margin": position.margin,
        },
        "assumptions": assumptions,
        "warnings": warnings,
    }


def _equal(first: object, second: object) -> bool:
    if first is None or second is None:
        return first is second
    if isinstance(first, datetime) and isinstance(second, str):
        return first == datetime.fromisoformat(second)
    if isinstance(first, date) and isinstance(second, str):
        return first.isoformat() == second
    if isinstance(first, (Decimal, int, float)) and not isinstance(first, bool):
        a, b = Decimal(str(first)), Decimal(str(second))
        return abs(a - b) <= max(Decimal("1e-8"), max(abs(a), abs(b)) * Decimal("1e-18"))
    return first == second


def compare(result: BacktestResult, old: dict[str, Any]) -> dict[str, Any]:
    differences: list[dict[str, Any]] = []
    counts: dict[str, int] = {}

    def difference(
        section: str, index: int | None, field: str, new: object, legacy: object
    ) -> None:
        counts[section] = counts.get(section, 0) + 1
        if len(differences) < 30:
            differences.append(
                dict(section=section, index=index, field=field, new=str(new), legacy=str(legacy))
            )

    sections: list[tuple[str, Any]] = [
        ("trades", result.trades),
        ("equity_curve", result.equity_curve),
    ]
    if isinstance(result, ReportResult):
        sections.append(("daily_statistics", result.daily_statistics))
    for section, current in sections:
        previous = old[section]
        if len(current) != len(previous):
            difference(section, None, "count", len(current), len(previous))
        for index, (new, legacy) in enumerate(zip(current, previous, strict=False)):
            data = new.model_dump()
            for field, value in legacy.items():
                if field in data and not _equal(data[field], value):
                    difference(section, index, field, data[field], value)
    if isinstance(result, ReportResult) and "strategy_diagnostics" in old:
        diagnostics = old["strategy_diagnostics"]
        for field, value in diagnostics["counters"].items():
            actual = result.summary.strategy_counters.get(field)
            if not _equal(actual, value):
                difference("strategy_counters", None, field, actual, value)
        new_bands = result.strategy_diagnostics.signal_bands
        old_bands = diagnostics["signal_bands"]
        if len(new_bands) != len(old_bands):
            difference("signal_bands", None, "count", len(new_bands), len(old_bands))
        for index, (new, legacy) in enumerate(zip(new_bands, old_bands, strict=False)):
            for field, value in legacy.items():
                if not _equal(new.model_dump()[field], value):
                    difference("signal_bands", index, field, new.model_dump()[field], value)
        new_times = result.strategy_diagnostics.deferred_entry_times
        old_times = diagnostics["deferred_entry_times"]
        if len(new_times) != len(old_times) or any(
            not _equal(new, legacy) for new, legacy in zip(new_times, old_times, strict=False)
        ):
            difference("deferred_entry_times", None, "timestamps", new_times, old_times)
    if result.summary.order_count != old["order_count"]:
        difference("orders", None, "count", result.summary.order_count, old["order_count"])
    aliases = {
        "initial_equity": "initial_equity",
        "ending_equity": "ending_equity",
        "net_pnl": "net_pnl",
        "total_return_pct": "total_return_pct",
        "total_fees": "total_fees",
        "total_funding": "total_funding",
        "unrealized_pnl": "unrealized_pnl",
        "limited_loss_adjustment": "limited_loss_adjustment",
        "max_drawdown": "max_drawdown",
        "max_drawdown_pct": "max_drawdown_pct",
        "trade_count": "completed_trades",
        "win_rate_pct": "win_rate_pct",
        "profit_factor": "profit_factor",
        "settlement_residual": "settlement_rounding_residual",
    }
    for key in result.summary.model_dump():
        if key in old["summary"] and key not in ("na_reasons", "buy_and_hold_definition"):
            aliases.setdefault(key, key)
    if isinstance(result, ReportResult):
        aliases["calmar_ratio"] = "calmar"
    previous_position = old.get("open_position")
    if (result.open_position is None) != (previous_position is None):
        difference(
            "open_position",
            None,
            "presence",
            result.open_position is not None,
            previous_position is not None,
        )
    elif result.open_position is not None and previous_position is not None:
        data = result.open_position.model_dump()
        for field, value in previous_position.items():
            if not _equal(data[field], value):
                difference("open_position", None, field, data[field], value)
    for new_key, old_key in aliases.items():
        new_value, old_value = result.summary.model_dump()[new_key], old["summary"][old_key]
        if not _equal(new_value, old_value):
            difference("summary", None, new_key, new_value, old_value)
    return {
        "status": "matched" if not counts else "different",
        "tolerance": "absolute 1e-8, relative 1e-18 for numeric fields; exact timestamps, sides and reasons",
        "difference_counts": counts,
        "first_differences": differences,
        "intentional_definition_changes": [
            "Sharpe/volatility/Sortino: legacy daily returns/365 versus new hourly returns/8760",
            "New exposure, liquidation-rate and initial-risk/R metrics have no legacy counterpart",
        ],
    }


def save_reference(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        json.dump(payload, stream, default=str, ensure_ascii=False, allow_nan=False)
