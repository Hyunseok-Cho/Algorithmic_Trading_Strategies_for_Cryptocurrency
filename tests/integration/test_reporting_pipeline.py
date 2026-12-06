"""Full stored-data -> YAML -> report-bundle coverage for all strategy versions."""

from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook

from data import load_backtest_data
from data.validation import HOUR
from guardrails.enums import Symbol
from guardrails.models import Candle
from guardrails.reporting import ReportResult
from reporting import ReportService
from settings import effective_config
from tests.fixtures.market_data import MemoryRepository
from tests.fixtures.strategies import VERSIONS, month_config

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("family,version", VERSIONS)
def test_one_month_yaml_report_bundle(family: str, version: str, tmp_path: Path) -> None:
    path = next(
        path
        for path in (ROOT / "backtest_configs" / family / version).glob("*.yaml")
        if not path.name.startswith("migrated_")
    )
    defaults = ROOT / "config/defaults.yaml"
    config = month_config(path)
    path = tmp_path / "smoke.yaml"
    path.write_text(effective_config(config), encoding="utf-8")
    first = config.start_time - config.warmup_bars * HOUR
    count = (config.end_time - first) // HOUR
    bars = []
    for index in range(count):
        phase = index % 80
        price = Decimal(100 + (phase if phase < 40 else 80 - phase))
        bars.append(
            Candle(
                time=first + index * HOUR,
                open=price,
                high=price,
                low=price,
                close=price,
                volume=Decimal(1),
            )
        )
    repo = MemoryRepository()
    repo.store_candles(Symbol(config.symbol), bars)
    loaded, funding = load_backtest_data(repo, config)
    destination = ReportService(tmp_path).run(path, loaded, funding=funding, defaults_path=defaults)
    report = ReportResult.model_validate_json((destination / "result.json").read_text())
    assert len(report.equity_curve) == 745 and len(report.daily_statistics) == 31
    assert all(not day.partial_day and day.observed_hours == 24 for day in report.daily_statistics)
    assert sum((day.pnl for day in report.daily_statistics), Decimal(0)) == report.summary.net_pnl
    assert (
        sum(day.completed_trades for day in report.daily_statistics) == report.summary.trade_count
    )
    assert report.config.strategy_parameters == report.strategy_effective_parameters
    assert report.data_quality.evaluation_candle_count == 744
    assert report.data_quality.warmup_candle_count == 100
    workbook = load_workbook(destination / "report.xlsx", read_only=True)
    assert workbook["EquityCurve"].max_row == 746
    assert workbook["Trades"].max_row == report.summary.trade_count + 1
    workbook.close()
