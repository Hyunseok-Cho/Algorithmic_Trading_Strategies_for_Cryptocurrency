"""Validated input contracts for configuration and market records."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StrictBool,
    field_validator,
    model_validator,
)

from guardrails.enums import (
    DirectionMode,
    FundingMode,
    MarketType,
    PositionSide,
    StrategyId,
    Symbol,
)
from guardrails.types import (
    AllocationPercent,
    FeeRate,
    FiniteDecimal,
    Leverage,
    NonNegativeAmount,
    NonNegativeInt,
    PositiveAmount,
    RiskPercent,
    SlippageBps,
)

SUPPORTED_VERSIONS: dict[StrategyId, tuple[str, ...]] = {
    StrategyId.RSI: ("v1", "v2", "v3"),
    StrategyId.MACD: ("v1", "v2", "v3"),
    StrategyId.RSI_MACD: ("v1", "v2", "v3", "v4", "v5", "v6"),
    StrategyId.BOLLINGER_MR: ("v1", "v2", "v3", "v4", "v5", "v6"),
}


class Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, validate_default=True
    )


class BacktestConfig(Record):
    exchange: Literal["binance"] = "binance"
    market_type: MarketType
    symbol: Symbol
    timeframe: Literal["1h"] = "1h"
    start_time: AwareDatetime
    end_time: AwareDatetime
    strategy_id: StrategyId
    strategy_version: Literal["v1", "v2", "v3", "v4", "v5", "v6"] = "v1"
    # The strategy registry validates this payload with its version-specific schema.
    strategy_parameters: dict[str, JsonValue] = Field(default_factory=dict)
    initial_capital: PositiveAmount
    base_currency: Literal["USDT"] = "USDT"
    position_sizing: Literal["equity_percent"] = "equity_percent"
    allocation_pct: AllocationPercent = Decimal("100")
    direction_mode: DirectionMode = DirectionMode.LONG_ONLY
    leverage: Leverage = 1
    fee_rate_open: FeeRate
    fee_rate_close: FeeRate
    slippage_bps: SlippageBps
    warmup_bars: NonNegativeInt = 0
    execution_rule: Literal["next_bar_open"] = "next_bar_open"
    position_mode: Literal["one_way"] = "one_way"
    margin_mode: Literal["isolated"] = "isolated"
    funding_mode: FundingMode = FundingMode.STRICT
    expected_funding_times: tuple[AwareDatetime, ...] | None = None
    funding_schedule_source: str | None = None
    maintenance_margin_rate: FeeRate = Decimal("0.005")
    liquidation_fee_rate: FeeRate = Decimal("0.005")
    # Effective annual fraction, e.g. "0.03" for 3%; reporting benchmark only.
    risk_free_rate_annual: Annotated[Decimal, Field(gt=-1, allow_inf_nan=False)] = Decimal(0)
    close_open_position_at_end: StrictBool = True
    stop_loss_pct: RiskPercent | None = None
    take_profit_pct: RiskPercent | None = None

    @field_validator("strategy_parameters")
    @classmethod
    def finite_parameters(cls, value: dict[str, JsonValue]) -> dict[str, JsonValue]:
        json.dumps(value, allow_nan=False)
        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def utc_hour_boundary(cls, value: datetime) -> datetime:
        value = value.astimezone(UTC)
        if value.minute or value.second or value.microsecond:
            raise ValueError("Evaluation boundaries must align to UTC hourly candles")
        return value

    @field_validator("expected_funding_times")
    @classmethod
    def utc_funding(cls, value: tuple[datetime, ...] | None) -> tuple[datetime, ...] | None:
        return None if value is None else tuple(item.astimezone(UTC) for item in value)

    @field_validator("funding_schedule_source")
    @classmethod
    def nonblank_source(cls, value: str | None) -> str | None:
        if value is not None and (not value.strip() or value != value.strip()):
            raise ValueError("Funding schedule source must be nonblank without outer whitespace")
        return value

    @model_validator(mode="after")
    def validate_combination(self) -> Self:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time; end is exclusive")
        if self.strategy_version not in SUPPORTED_VERSIONS[self.strategy_id]:
            raise ValueError(f"Unsupported version {self.strategy_id}/{self.strategy_version}")
        if self.symbol.market_type is not self.market_type:
            raise ValueError("Symbol must match the selected market type")
        if self.market_type is MarketType.SPOT and (
            self.leverage != 1 or self.direction_mode is not DirectionMode.LONG_ONLY
        ):
            raise ValueError("Spot requires long_only and leverage=1")
        reserve = self.maintenance_margin_rate + self.liquidation_fee_rate
        if reserve >= 1 or (
            self.market_type is MarketType.PERPETUAL and self.leverage * reserve >= 1
        ):
            raise ValueError("Maintenance and liquidation rates leave no margin safety buffer")
        times = self.expected_funding_times
        if times is not None:
            if times != tuple(sorted(set(times))):
                raise ValueError("Funding timestamps must be unique and ascending")
            if any(not self.start_time <= value < self.end_time for value in times):
                raise ValueError("Funding timestamps must be inside [start_time, end_time)")
        if self.strategy_id is StrategyId.RSI and self.strategy_version == "v2":
            if self.stop_loss_pct is None or self.take_profit_pct is not None:
                raise ValueError("RSI v2 requires SL and forbids TP")
        if self.strategy_id is StrategyId.RSI and self.strategy_version == "v3":
            if self.stop_loss_pct is None or self.take_profit_pct is None:
                raise ValueError("RSI v3 requires SL and TP")
        return self


class Candle(Record):
    time: AwareDatetime
    open: PositiveAmount
    high: PositiveAmount
    low: PositiveAmount
    close: PositiveAmount
    volume: NonNegativeAmount

    @field_validator("time")
    @classmethod
    def utc_time(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def validate_prices(self) -> Self:
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("OHLC prices must lie within low and high")
        return self


class FundingRate(Record):
    time: AwareDatetime
    rate: FiniteDecimal
    mark_price: PositiveAmount | None = None
    source: str = Field(min_length=1, max_length=256)

    @field_validator("time")
    @classmethod
    def utc_time(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    @field_validator("source")
    @classmethod
    def nonblank_source(cls, value: str) -> str:
        if not value.strip() or value != value.strip():
            raise ValueError("Funding source must be nonblank without surrounding whitespace")
        return value


class Trade(Record):
    trade_number: int
    position_side: PositionSide
    entry_time: AwareDatetime
    exit_time: AwareDatetime
    entry_price: PositiveAmount
    exit_price: PositiveAmount
    quantity: PositiveAmount
    capital_committed: PositiveAmount
    price_pnl: FiniteDecimal
    limited_loss_adjustment: NonNegativeAmount
    gross_pnl: FiniteDecimal
    fees: NonNegativeAmount
    funding: FiniteDecimal
    net_pnl: FiniteDecimal
    net_return_pct: FiniteDecimal
    duration_seconds: float
    exit_reason: str
    liquidated: bool
    initial_stop_price: PositiveAmount | None
    initial_risk_amount: PositiveAmount | None
    initial_risk_equity_pct: NonNegativeAmount | None
    r_multiple: FiniteDecimal | None


class Fill(Record):
    fill_number: Annotated[int, Field(gt=0)]
    trade_number: Annotated[int, Field(gt=0)]
    time: AwareDatetime
    side: Literal["buy", "sell"]
    price: PositiveAmount
    quantity: PositiveAmount
    fee: NonNegativeAmount
    reason: str


class EquityPoint(Record):
    time: AwareDatetime
    equity: NonNegativeAmount
    cash: NonNegativeAmount
    margin: FiniteDecimal
    unrealized_pnl: FiniteDecimal


class PositionSnapshot(Record):
    trade_number: Annotated[int, Field(gt=0)]
    side: PositionSide
    entry_time: AwareDatetime
    entry_price: PositiveAmount
    quantity: PositiveAmount
    margin: FiniteDecimal


class Performance(Record):
    initial_equity: PositiveAmount
    ending_equity: NonNegativeAmount
    net_pnl: FiniteDecimal
    total_return_pct: FiniteDecimal
    realized_gross_pnl: FiniteDecimal
    total_fees: NonNegativeAmount
    total_funding: FiniteDecimal
    unrealized_pnl: FiniteDecimal
    limited_loss_adjustment: NonNegativeAmount
    settlement_residual: FiniteDecimal
    max_drawdown: NonNegativeAmount
    max_drawdown_pct: NonNegativeAmount
    trade_count: NonNegativeInt
    order_count: NonNegativeInt
    win_rate_pct: FiniteDecimal | None
    profit_factor: NonNegativeAmount | None
    volatility_annual_pct: NonNegativeAmount | None
    sharpe_ratio: FiniteDecimal | None
    market_exposure_pct: Annotated[Decimal, Field(ge=0, le=100, allow_inf_nan=False)]
    liquidation_count: NonNegativeInt
    liquidation_rate_pct: Annotated[Decimal, Field(ge=0, le=100, allow_inf_nan=False)] | None
    periods_per_year: NonNegativeInt


class BandSnapshot(Record):
    time: AwareDatetime
    middle: FiniteDecimal
    lower: FiniteDecimal
    upper: FiniteDecimal


class StrategyDiagnostics(Record):
    counters: dict[str, NonNegativeInt] = Field(default_factory=dict)
    signal_bands: tuple[BandSnapshot, ...] = ()
    deferred_entry_times: tuple[AwareDatetime, ...] = ()


class BacktestResult(Record):
    data_sha256: str
    strategy_implementation: str
    config: BacktestConfig
    summary: Performance
    trades: tuple[Trade, ...]
    fills: tuple[Fill, ...]
    equity_curve: tuple[EquityPoint, ...]
    open_position: PositionSnapshot | None
    assumptions: tuple[str, ...]
    warnings: tuple[str, ...]
    strategy_effective_parameters: dict[str, JsonValue] = Field(default_factory=dict)
    strategy_diagnostics: StrategyDiagnostics = Field(default_factory=StrategyDiagnostics)
