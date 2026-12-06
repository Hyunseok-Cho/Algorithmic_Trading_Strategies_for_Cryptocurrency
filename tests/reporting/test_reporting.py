"""Hand-calculated report contents, serialization, and export failure behavior."""

import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from data.validation import HOUR
from engine import run_backtest
from guardrails.enums import SignalAction as A
from guardrails.models import StrategyDiagnostics
from guardrails.reporting import ReportManifest, ReportResult, SourceConfig
from reporting import ReportService, build_report
from reporting.analytics import report_analytics
from reporting.exporters import csv_cell
from settings import effective_config, load_config
from strategies.base import OrderIntent
from tests.fixtures.engine import Scripted, candles, perpetual
from tests.fixtures.market_data import START

FILES = {
    "effective_config.yaml",
    "result.json",
    "summary.json",
    "trades.csv",
    "fills.csv",
    "equity_curve.csv",
    "daily_statistics.csv",
    "diagnostics.json",
    "report.xlsx",
    "manifest.json",
}


def example() -> ReportResult:
    request = perpetual(4, stop_loss_pct="4", take_profit_pct="4")
    bars = candles([100, 102, 104, 104], opens=[100, 100, 102, 104])
    result = run_backtest(request, bars, strategy=Scripted({0: A.TARGET_LONG}))
    return build_report(
        result,
        requested_config=request,
        source_config=SourceConfig(
            yaml_name="perpetual_long_short_2x_sl4_tp4.yaml", sha256="example"
        ),
        candles=bars,
    )


def test_hand_calculated_example() -> None:
    report = example()
    summary = report.summary
    assert summary.ending_equity == 1040  # Fixture defaults to 1x.
    assert summary.net_pnl == summary.realized_pnl == 40
    assert summary.total_return_pct == 4
    assert summary.trade_count == summary.winning_trades == summary.long_trades == 1
    assert (
        summary.total_profit
        == summary.best_profit
        == summary.average_profit
        == summary.expectancy
        == 40
    )
    assert summary.median_trade_pnl == 40 and summary.total_loss == 0
    assert summary.profit_factor is None and "profit_factor" in summary.na_reasons
    assert summary.calmar_ratio is None and summary.sortino_ratio is None
    assert summary.market_exposure_pct == 50 and summary.average_holding_seconds == 7200
    assert summary.buy_and_hold_ending_equity == 1040 and summary.excess_return_pct == 0
    assert [point.equity for point in report.equity_curve] == [1000, 1000, 1020, 1040, 1040]
    trade = report.trades[0]
    assert trade.initial_risk_amount == 40 and trade.r_multiple == 1
    assert trade.exit_reason == "take_profit"
    assert [(fill.fill_number, fill.trade_number) for fill in report.fills] == [(1, 1), (2, 1)]
    day = report.daily_statistics[0]
    assert (
        day.pnl == 40 and day.completed_trades == 1 and day.observed_hours == 4 and day.partial_day
    )
    assert ReportResult.model_validate_json(report.model_dump_json()) == report


def test_two_times_leverage_example() -> None:
    request = perpetual(4, leverage=2, stop_loss_pct="4", take_profit_pct="4")
    bars = candles([100, 102, 104, 104], opens=[100, 100, 102, 104])
    result = run_backtest(request, bars, strategy=Scripted({0: A.TARGET_LONG}))
    report = build_report(
        result,
        requested_config=request,
        source_config=SourceConfig(yaml_name="example.yaml", sha256="example"),
        candles=bars,
    )
    assert report.summary.ending_equity == 1080 and report.summary.total_return_pct == 8
    assert report.summary.buy_and_hold_return_pct == 4 and report.summary.excess_return_pct == 4
    assert report.trades[0].quantity == 20 and report.trades[0].initial_risk_equity_pct == 8


def test_bundle_files_manifest_and_roundtrip(tmp_path: Path) -> None:
    report = example()
    destination = ReportService(tmp_path).export(report)
    assert destination.parent.name == "perpetual_long_short_2x_sl4_tp4"
    assert destination.parent.parent.name == "v1"
    assert {path.name for path in destination.iterdir()} == FILES
    restored = ReportResult.model_validate_json((destination / "result.json").read_text())
    assert restored == report
    assert load_config(destination / "effective_config.yaml", defaults_path=None) == report.config
    manifest = ReportManifest.model_validate_json((destination / "manifest.json").read_text())
    assert manifest.run_id == report.run_id
    assert set(manifest.files) == FILES - {"manifest.json"}
    for name, metadata in manifest.files.items():
        payload = (destination / name).read_bytes()
        assert (
            len(payload) == metadata.bytes
            and hashlib.sha256(payload).hexdigest() == metadata.sha256
        )
    summary = json.loads((destination / "summary.json").read_text())
    assert summary["net_pnl"] == "40.000000000000"
    with (destination / "trades.csv").open(newline="") as stream:
        row = next(csv.DictReader(stream))
    assert Decimal(row["net_pnl"]) == report.trades[0].net_pnl
    assert Decimal(row["initial_risk_amount"]) == 40
    assert len(list(csv.DictReader((destination / "fills.csv").read_text().splitlines()))) == 2
    workbook = load_workbook(destination / "report.xlsx")
    assert set(workbook.sheetnames) == {
        "Summary",
        "RiskAnalysis",
        "Parameters",
        "Trades",
        "Fills",
        "EquityCurve",
        "DailyStatistics",
        "Diagnostics",
        "Assumptions",
    }
    summary_sheet = workbook["Summary"]
    assert isinstance(summary_sheet, Worksheet)
    values = {row[0].value: row[1].value for row in summary_sheet.iter_rows(min_row=2)}
    assert values["net_pnl"] == 40 and values["profit_factor"] == "N/A"
    with ZipFile(destination / "report.xlsx") as archive:
        assert (
            len(
                [
                    name
                    for name in archive.namelist()
                    if name.startswith("xl/charts/chart") and name.endswith(".xml")
                ]
            )
            == 2
        )
        assert b"$H$2" in archive.read("xl/charts/chart2.xml")
    workbook.close()


def test_rerender_does_not_overwrite_existing_run(tmp_path: Path) -> None:
    report = example()
    service = ReportService(tmp_path)
    first = service.export(report)
    content = (first / "result.json").read_bytes()
    second = service.export(report)
    assert first != second and first.exists() and second.exists()
    assert (first / "result.json").read_bytes() == content


def test_failed_export_leaves_no_partial_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        raise OSError("simulated full disk")

    monkeypatch.setattr("reporting.service.export_excel", fail)
    with pytest.raises(OSError, match="simulated"):
        ReportService(tmp_path).export(example())
    assert not list(tmp_path.rglob("result.json"))
    assert not list(tmp_path.rglob(".pending-*"))


def test_empty_trade_tables_keep_headers(tmp_path: Path) -> None:
    request = perpetual(3)
    bars = candles([100] * 3)
    result = run_backtest(request, bars, strategy=Scripted({}))
    report = build_report(
        result,
        requested_config=request,
        source_config=SourceConfig(yaml_name="empty.yaml", sha256="empty"),
        candles=bars,
    )
    folder = ReportService(tmp_path).export(report)
    for name in ("trades.csv", "fills.csv"):
        rows = (folder / name).read_text().splitlines()
        assert len(rows) == 1 and "price" in rows[0]
    assert report.summary.expectancy is None and report.summary.win_rate_pct is None
    assert report.summary.volatility_annual_pct == 0


def test_input_fingerprint_rejects_different_market_data() -> None:
    bars = candles([100, 100, 110])
    request = perpetual(3)
    result = run_backtest(request, bars, strategy=Scripted({}))
    with pytest.raises(ValueError, match="fingerprint"):
        build_report(
            result,
            requested_config=request,
            source_config=SourceConfig(yaml_name="wrong.yaml", sha256="wrong"),
            candles=candles([100, 100, 120]),
        )


def test_unrealized_position_partial_fills_and_fee_reconciliation() -> None:
    request = perpetual(
        4, close_open_position_at_end=False, fee_rate_open="0.001", fee_rate_close="0.001"
    )

    bars = candles([100, 100, 110, 110])
    result = run_backtest(
        request, bars, strategy=Scripted({0: A.OPEN_LONG, 1: OrderIntent(A.CLOSE, Decimal("0.5"))})
    )
    report = build_report(
        result,
        requested_config=request,
        source_config=SourceConfig(yaml_name="open.yaml", sha256="open"),
        candles=bars,
    )
    assert report.summary.trade_count == 0 and report.summary.open_positions == 1
    assert report.open_position is not None and report.open_position.trade_number == 1
    assert [fill.trade_number for fill in report.fills] == [1, 1]
    assert report.summary.unrealized_pnl > 0
    assert abs(
        report.summary.realized_pnl + report.summary.unrealized_pnl - report.summary.net_pnl
    ) < Decimal("1e-10")


def test_daily_midnight_and_partial_day_conventions() -> None:
    request = perpetual(30, start_time=START + 6 * HOUR, warmup_bars=6)
    bars = candles([100] * 30)
    result = run_backtest(request, bars, strategy=Scripted({22: A.OPEN_LONG, 23: A.CLOSE}))
    summary, _, daily = report_analytics(result, tuple(bars))
    assert [row.observed_hours for row in daily] == [18, 6]
    assert [row.completed_trades for row in daily] == [0, 1]
    assert all(row.partial_day for row in daily)
    assert summary.calendar_days == 2 and summary.average_trades_per_calendar_day == Decimal("0.5")


def test_one_year_calmar_sortino_and_drawdown() -> None:
    count = 8760
    prices = [100, 100] + [110] * 4000 + [105] * 4000 + [120] * (count - 8002)
    request = perpetual(count, leverage=2)
    bars = candles(prices)
    result = run_backtest(request, bars, strategy=Scripted({0: A.OPEN_LONG}))
    summary, _, _ = report_analytics(result, tuple(bars))
    assert (
        abs(summary.annualized_return_pct - Decimal(40)) < Decimal("1e-20")
        if summary.annualized_return_pct is not None
        else False
    )
    assert summary.calmar_ratio is not None and abs(
        summary.calmar_ratio - Decimal("4.8")
    ) < Decimal("1e-20")
    assert summary.sortino_ratio is not None
    assert summary.max_drawdown_start is not None and summary.max_drawdown_end is not None
    assert summary.longest_underwater_seconds > 0


def test_strategy_diagnostics_and_deferred_profitable_count() -> None:
    request = perpetual(3)
    bars = candles([100, 100, 110])
    result = run_backtest(request, bars, strategy=Scripted({0: A.OPEN_LONG}))
    result = result.model_copy(
        update={
            "strategy_diagnostics": StrategyDiagnostics(
                counters={"trades_with_deferred_exit": 1, "deferred_center_signals": 2},
                deferred_entry_times=(START + HOUR,),
            )
        }
    )
    summary, _, _ = report_analytics(result, tuple(bars))
    assert summary.strategy_counters["deferred_trades_closed_profitable"] == 1


@pytest.mark.parametrize("value", ["=SUM(1,2)", "+1", "-cmd", "@SUM(A1)", "  =1"])
def test_csv_text_formula_protection(value: str) -> None:
    assert csv_cell(value).startswith("'")
    assert csv_cell(Decimal("-1.234567890123456789")) == "-1.234567890123456789"


def test_excel_text_is_not_a_formula(tmp_path: Path) -> None:
    report = example().model_copy(
        update={"source_config": SourceConfig(yaml_name="=1+1.yaml", sha256="test")}
    )
    folder = ReportService(tmp_path).export(report)
    workbook = load_workbook(folder / "report.xlsx", data_only=False)
    sheet = workbook["Parameters"]
    assert isinstance(sheet, Worksheet)
    assert sheet["B2"].value == "=1+1.yaml" and sheet["B2"].data_type == "s"
    workbook.close()


def test_yaml_run_api_expands_defaults(tmp_path: Path) -> None:
    request = perpetual(
        6,
        strategy_id="rsi",
        strategy_parameters={"period": 2},
        start_time=START + 2 * HOUR,
        warmup_bars=2,
    )
    path = tmp_path / "rsi.yaml"
    path.write_text(effective_config(request))
    folder = ReportService(tmp_path / "outputs").run(
        path, candles([100, 90, 80, 90, 100, 110]), defaults_path=None
    )
    report = ReportResult.model_validate_json((folder / "result.json").read_text())
    assert report.config.strategy_parameters == {"period": 2, "lower": "38", "upper": "70"}
    assert report.requested_config.strategy_parameters == {"period": 2}
    assert report.source_config.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_legacy_trade_statistics_win_loss_and_breakeven() -> None:
    prices = [100, 100, 110, 110, 100, 100, 105, 105, 105, 105, 84]
    plan: dict[int, A | OrderIntent] = {
        index: A.OPEN_LONG if index % 2 == 0 else A.CLOSE for index in range(10)
    }
    request = perpetual(len(prices))
    bars = candles(prices)
    result = run_backtest(request, bars, strategy=Scripted(plan))
    summary, _, _ = report_analytics(result, tuple(bars))
    assert [trade.net_pnl for trade in result.trades] == [100, -100, 50, 0, -210]
    assert summary.winning_trades == summary.losing_trades == 2 and summary.breakeven_trades == 1
    assert summary.total_profit == 150 and summary.total_loss == -310
    assert summary.best_profit == 100 and summary.worst_loss == -210
    assert summary.average_profit == 75 and summary.average_loss == -155
    assert summary.median_trade_pnl == 0 and summary.expectancy == -32
    assert summary.longest_win_streak == summary.longest_loss_streak == 1


def test_data_hash_is_stable_and_covers_funding() -> None:
    from data.fingerprint import fingerprint
    from guardrails.models import FundingRate

    bars = candles([100] * 3)
    rate = FundingRate(
        time=START + HOUR, rate=Decimal("0.001"), mark_price=Decimal(100), source="test"
    )
    assert fingerprint(bars, ()) == fingerprint(tuple(bars), ())
    assert fingerprint(bars, ()) != fingerprint(bars, (rate,))


def test_bollinger_signal_middle_fields_are_persisted() -> None:
    from strategies.registry import create_strategy
    from tests.fixtures.strategies import strategy_config

    prices = [100, 100, 99, 100, 80, 85, 94, 95, 96]
    request = strategy_config(
        "bollinger_mr",
        "v1",
        len(prices),
        strategy_parameters={"period": 4, "deviations": "1", "exit_middle": "fixed"},
    )
    bars = candles(prices)
    strategy = create_strategy(request)
    result = run_backtest(request, bars, strategy=strategy)
    report = build_report(
        result,
        requested_config=request,
        source_config=SourceConfig(yaml_name="fixed.yaml", sha256="fixed"),
        candles=bars,
    )
    trade = report.trades[0]
    assert trade.entry_signal_middle == trade.target_middle == Decimal("94.75")
    assert trade.exit_signal_middle == Decimal("88.5")
    assert len(report.strategy_diagnostics.signal_bands) >= 2


def test_bollinger_stop_counters_survive_result_serialization() -> None:
    from tests.fixtures.strategies import strategy_config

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
    )
    bars = candles(prices)
    result = run_backtest(request, bars)
    report = build_report(
        result,
        requested_config=request,
        source_config=SourceConfig(yaml_name="stops.yaml", sha256="stops"),
        candles=bars,
    )
    counters = report.summary.strategy_counters
    assert counters["long_stop_events"] == 1 and counters["skipped_long_signals"] >= 1
    assert (
        ReportResult.model_validate_json(report.model_dump_json()).summary.strategy_counters
        == counters
    )


def test_benchmark_costs_use_effective_allocation() -> None:
    from engine.execution import execution_price

    request = perpetual(
        3, fee_rate_open="0.001", fee_rate_close="0.002", slippage_bps="5", allocation_pct="50"
    )
    bars = candles([100, 100, 110])
    result = run_backtest(request, bars, strategy=Scripted({}))
    summary, _, _ = report_analytics(result, tuple(bars))
    buy = execution_price(Decimal(100), buy=True, slippage_bps=Decimal(5))
    sell = execution_price(Decimal(110), buy=False, slippage_bps=Decimal(5))
    expected = Decimal(500) + Decimal(500) / (buy * Decimal("1.001")) * sell * Decimal("0.998")
    assert abs(summary.buy_and_hold_ending_equity - expected) < Decimal("1e-20")
