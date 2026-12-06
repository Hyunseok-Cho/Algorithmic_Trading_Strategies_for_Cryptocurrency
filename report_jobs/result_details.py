"""Streaming descriptive statistics over each exported trade/fill/equity/day table."""

import csv
import json
from collections import Counter
from decimal import Decimal, localcontext
from pathlib import Path
from statistics import median
from typing import Any


def details(directory: Path, summary: dict[str, Any]) -> dict[str, Any]:
    with localcontext() as context:
        context.prec = 50
        return _details(directory, summary)


def _details(directory: Path, summary: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    reasons: Counter[str] = Counter()
    r_values = []
    risks = []
    sides: Counter[str] = Counter()
    trade_count = 0
    trade_pnl = Decimal(0)
    with (directory / "trades.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            trade_count += 1
            reasons[row["exit_reason"]] += 1
            sides[row["position_side"]] += 1
            trade_pnl += Decimal(row["net_pnl"])
            if row["r_multiple"]:
                r_values.append(Decimal(row["r_multiple"]))
                risks.append(Decimal(row["initial_risk_equity_pct"]))
    result.update(
        trades=trade_count,
        exit_reasons=dict(reasons),
        sides=dict(sides),
        r_defined=len(r_values),
        r_undefined=trade_count - len(r_values),
        mean_r=sum(r_values, Decimal(0)) / len(r_values) if r_values else None,
        median_r=median(r_values) if r_values else None,
        min_r=min(r_values) if r_values else None,
        max_r=max(r_values) if r_values else None,
        max_initial_risk_equity_pct=max(risks) if risks else None,
    )
    fees = Decimal(0)
    fill_count = 0
    buy_sell: Counter[str] = Counter()
    invalid_links = 0
    with (directory / "fills.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            fill_count += 1
            fees += Decimal(row["fee"])
            buy_sell[row["side"]] += 1
            if int(row["fill_number"]) != fill_count or not 1 <= int(row["trade_number"]) <= int(
                summary["trade_count"]
            ) + int(summary["open_positions"]):
                invalid_links += 1
    result.update(
        fills=fill_count,
        fill_sides=dict(buy_sell),
        invalid_fill_links=invalid_links,
        fee_reconciliation=fees - Decimal(summary["total_fees"]),
    )
    curve_metrics: dict[str, Decimal] = {}
    curve_count = 0
    with (directory / "equity_curve.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            curve_count += 1
            for key in ("equity", "cash", "margin", "unrealized_pnl", "drawdown", "drawdown_pct"):
                value = Decimal(row[key])
                for prefix, function in (("min", min), ("max", max)):
                    name = f"{prefix}_{key}"
                    curve_metrics[name] = function(value, curve_metrics.get(name, value))
    result.update(curve_count=curve_count, **curve_metrics)
    days = 0
    positive = negative = flat = 0
    day_returns = []
    daily_pnl = Decimal(0)
    day_completed = 0
    with (directory / "daily_statistics.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            days += 1
            pnl = Decimal(row["pnl"])
            daily_pnl += pnl
            day_completed += int(row["completed_trades"])
            positive += int(pnl > 0)
            negative += int(pnl < 0)
            flat += int(pnl == 0)
            if row["return_pct"]:
                day_returns.append(Decimal(row["return_pct"]))
    result.update(
        days=days,
        positive_days=positive,
        negative_days=negative,
        flat_days=flat,
        positive_days_pct=Decimal(positive) / days * 100 if days else None,
        worst_day_return_pct=min(day_returns) if day_returns else None,
        best_day_return_pct=max(day_returns) if day_returns else None,
        daily_pnl_reconciliation=daily_pnl - Decimal(summary["net_pnl"]),
        daily_completed_reconciliation=day_completed - int(summary["trade_count"]),
        trade_pnl_reconciliation=trade_pnl - Decimal(summary["net_pnl"])
        if not int(summary["open_positions"])
        else None,
        cost_drag_pct=(Decimal(summary["total_fees"]) - Decimal(summary["total_funding"]))
        / Decimal(summary["initial_equity"])
        * 100,
    )
    diagnostic = json.loads((directory / "diagnostics.json").read_text(encoding="utf-8"))
    result["warnings"] = diagnostic["warnings"]
    return result
