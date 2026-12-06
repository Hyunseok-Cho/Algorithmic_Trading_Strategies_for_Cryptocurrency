"""Serializable report contracts; exact decimal values are preserved in JSON."""

from datetime import date
from uuid import UUID

from pydantic import AwareDatetime, Field

from guardrails.models import (
    BacktestConfig,
    BacktestResult,
    EquityPoint,
    Performance,
    Record,
    Trade,
)
from guardrails.types import FiniteDecimal, NonNegativeAmount, NonNegativeInt


class ReportSummary(Performance):
    realized_pnl: FiniteDecimal
    gross_pnl: FiniteDecimal
    uncapped_price_pnl: FiniteDecimal
    open_positions: NonNegativeInt
    long_trades: NonNegativeInt
    short_trades: NonNegativeInt
    winning_trades: NonNegativeInt
    losing_trades: NonNegativeInt
    breakeven_trades: NonNegativeInt
    total_profit: NonNegativeAmount
    total_loss: FiniteDecimal
    best_profit: FiniteDecimal | None
    worst_loss: FiniteDecimal | None
    average_profit: FiniteDecimal | None
    average_loss: FiniteDecimal | None
    median_trade_pnl: FiniteDecimal | None
    average_trade_return_pct: FiniteDecimal | None
    average_winning_return_pct: FiniteDecimal | None
    average_losing_return_pct: FiniteDecimal | None
    expectancy: FiniteDecimal | None
    average_holding_seconds: FiniteDecimal | None
    calendar_days: NonNegativeInt
    average_trades_per_calendar_day: FiniteDecimal
    average_trades_per_active_day: FiniteDecimal | None
    longest_win_streak: NonNegativeInt
    longest_loss_streak: NonNegativeInt
    max_drawdown_start: AwareDatetime | None
    max_drawdown_end: AwareDatetime | None
    longest_underwater_seconds: NonNegativeAmount
    sortino_ratio: FiniteDecimal | None
    calmar_ratio: FiniteDecimal | None
    annualized_return_pct: FiniteDecimal | None
    buy_and_hold_ending_equity: NonNegativeAmount
    buy_and_hold_return_pct: FiniteDecimal
    excess_return_pct: FiniteDecimal
    buy_and_hold_definition: str
    na_reasons: dict[str, str]
    strategy_counters: dict[str, NonNegativeInt] = Field(default_factory=dict)


class ReportEquityPoint(EquityPoint):
    peak_equity: NonNegativeAmount
    drawdown: NonNegativeAmount
    drawdown_pct: NonNegativeAmount


class ReportTrade(Trade):
    entry_signal_middle: FiniteDecimal | None = None
    exit_signal_middle: FiniteDecimal | None = None
    target_middle: FiniteDecimal | None = None


class DailyStatistics(Record):
    date: date
    opening_equity: NonNegativeAmount
    ending_equity: NonNegativeAmount
    pnl: FiniteDecimal
    return_pct: FiniteDecimal | None
    completed_trades: NonNegativeInt
    observed_hours: NonNegativeInt
    partial_day: bool


class DataQuality(Record):
    candle_count: NonNegativeInt
    warmup_candle_count: NonNegativeInt
    evaluation_candle_count: NonNegativeInt
    funding_event_count: NonNegativeInt
    data_start: AwareDatetime
    data_end_exclusive: AwareDatetime
    candle_coverage_valid: bool
    funding_policy: str
    funding_completeness_verified: bool
    funding_schedule_source: str | None
    data_sha256: str


class SourceConfig(Record):
    yaml_name: str
    sha256: str


class ReportResult(BacktestResult):
    schema_version: str = "asfc-report-v1"
    model_version: str = "asfc-hourly-isolated-v1"
    run_id: UUID
    created_at: AwareDatetime
    package_version: str
    code_revision: str | None
    code_dirty: bool | None
    source_sha256: str
    source_config: SourceConfig
    requested_config: BacktestConfig
    summary: ReportSummary
    equity_curve: tuple[ReportEquityPoint, ...]
    trades: tuple[ReportTrade, ...]
    daily_statistics: tuple[DailyStatistics, ...]
    data_quality: DataQuality
    metric_policy: dict[str, str]


class FileRecord(Record):
    bytes: NonNegativeInt
    sha256: str


class ReportManifest(Record):
    schema_version: str
    model_version: str
    package_version: str
    run_id: UUID
    generated_at: AwareDatetime
    code_revision: str | None
    code_dirty: bool | None
    source_sha256: str
    data_sha256: str
    source_config: SourceConfig
    files: dict[str, FileRecord]
    excel_precision: str = (
        "Excel has about 15 significant numeric digits; JSON and CSV preserve Decimal strings."
    )
