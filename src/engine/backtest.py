"""Offline completed-bar decisions with next-open execution and auditable account results."""

from collections.abc import Sequence
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal, localcontext

from data.fingerprint import fingerprint
from data.validation import HOUR, validate_candles, validate_funding
from engine.accounting import money
from engine.execution import execution_price
from engine.metrics import calculate_metrics
from engine.portfolio import Portfolio, Position
from engine.risk import RiskExit, risk_exit
from guardrails.enums import DirectionMode, FundingMode, MarketType, PositionSide, SignalAction
from guardrails.errors import DataValidationError
from guardrails.models import (
    BacktestConfig,
    BacktestResult,
    Candle,
    EquityPoint,
    FundingRate,
    PositionSnapshot,
    StrategyDiagnostics,
)
from strategies.base import (
    ConfigTransformer,
    DiagnosticsProvider,
    History,
    OrderIntent,
    ParameterizedStrategy,
    PositionView,
    ProtectionProvider,
    RiskExitListener,
    Strategy,
    StrategyContext,
)
from strategies.registry import create_strategy

ASSUMPTIONS = (
    "Completed candles generate signals; orders execute at the next candle open, never the signal close.",
    "One position, no pyramiding. TARGET reverses opposite positions; OPEN while holding is ignored.",
    "Reversals close then reopen at the same next open; both fills pay fees and adverse slippage.",
    "Known opening risk gaps precede queued signals. Ambiguous intrabar priority is liquidation > SL > TP.",
    "SL/TP use actual entry fill prices and percentages of price, not leveraged margin returns.",
    "Common or strategy-provided directional SL/TP are fixed at entry; trade risk metrics use that actual initial stop.",
    "Bollinger estimated-net exits use signal-close prices and costs; next-open gaps can still produce a realized loss.",
    "Risk exits are market-trigger approximations; gaps fill at open, intrabar exits are timestamped at candle end.",
    "Funding at a candle open applies to carried positions before pending orders; intrabar funding precedes OHLC risk.",
    "Liquidation uses trade OHLC and flat maintenance/liquidation rates, not historical exchange mark-price tiers.",
    "Isolated exit losses are capped at remaining collateral; raw price PnL and loss-cap adjustment are reported.",
    "Account settlement uses 12 decimal places; working precision is 50 digits with half-even rounding.",
    "Fractional quantity is permitted; exchange tick, lot-size and minimum-order rules are not modeled.",
    "Drawdown is measured at stored candle-close equity points, not intrabar equity extremes.",
    "Volatility and Sharpe use hourly simple account returns, sample standard deviation (ddof=1), and 8760 periods/year; square-root annualization assumes uncorrelated returns.",
    "The effective annual risk-free benchmark defaults to zero and is converted geometrically to an hourly rate; it does not accrue interest to cash.",
    "Market exposure measures modeled time with any position, including partial positions; intrabar exit times use the engine candle-end approximation.",
    "Trade R equals net PnL divided by original-quantity price loss to the initial SL, excluding costs from the risk denominator; absent SL produces null R.",
)


def _execute(portfolio: Portfolio, intent: OrderIntent, bar: Candle, strategy: Strategy) -> None:
    config = portfolio.request
    if intent.action is SignalAction.CLOSE:
        position = portfolio.position
        if position is not None:
            price = execution_price(
                bar.open, buy=position.side is PositionSide.SHORT, slippage_bps=config.slippage_bps
            )
            portfolio.close(price, bar.time, fraction=intent.fraction)
        return
    side = (
        PositionSide.LONG
        if intent.action in (SignalAction.OPEN_LONG, SignalAction.TARGET_LONG)
        else PositionSide.SHORT
    )
    if (side is PositionSide.SHORT and config.direction_mode is DirectionMode.LONG_ONLY) or (
        side is PositionSide.LONG and config.direction_mode is DirectionMode.SHORT_ONLY
    ):
        raise ValueError("Strategy intent violates direction_mode")
    position = portfolio.position
    if (
        intent.action in (SignalAction.TARGET_LONG, SignalAction.TARGET_SHORT)
        and position is not None
        and position.side is not side
    ):
        price = execution_price(
            bar.open, buy=position.side is PositionSide.SHORT, slippage_bps=config.slippage_bps
        )
        portfolio.close(price, bar.time, reason="reversal")
    price = execution_price(
        bar.open, buy=side is PositionSide.LONG, slippage_bps=config.slippage_bps
    )
    protection = (
        strategy.protection_for(side, config) if isinstance(strategy, ProtectionProvider) else None
    )
    portfolio.open(side, price, bar.time, protection=protection)


def run_backtest(
    config: BacktestConfig,
    candles: Sequence[Candle],
    *,
    strategy: Strategy | None = None,
    funding: Sequence[FundingRate] = (),
) -> BacktestResult:
    # Revalidate to prevent unchecked model_copy updates from bypassing the input contract.
    config = BacktestConfig.model_validate(config.model_dump())
    chosen = create_strategy(config) if strategy is None else strategy
    if isinstance(chosen, ConfigTransformer):
        effective = BacktestConfig.model_validate(chosen.effective_config(config).model_dump())
        if effective.model_dump(exclude={"allocation_pct"}) != config.model_dump(
            exclude={"allocation_pct"}
        ):
            raise ValueError("Strategy configuration transformation may only change allocation_pct")
        config = effective
    bars = tuple(Candle.model_validate(bar.model_dump()) for bar in candles)
    rates = tuple(FundingRate.model_validate(event.model_dump()) for event in funding)
    first = config.start_time - config.warmup_bars * HOUR
    validate_candles(bars, first, config.end_time)
    validate_funding(rates, config.start_time, config.end_time)
    if config.market_type is MarketType.SPOT and rates:
        raise DataValidationError("Spot backtests cannot receive funding")
    if config.market_type is MarketType.PERPETUAL and config.funding_mode is FundingMode.STRICT:
        if config.expected_funding_times is None or config.funding_schedule_source is None:
            raise DataValidationError("Strict funding requires an explicit schedule and provenance")
        validate_funding(
            rates, config.start_time, config.end_time, expected_times=config.expected_funding_times
        )
        if any(event.mark_price is None for event in rates):
            raise DataValidationError("Strict funding requires historical mark prices")
    chosen.validate_config(config)
    if config.warmup_bars < chosen.required_warmup_bars:
        raise ValueError("Configured warmup is shorter than the strategy requires")
    with localcontext() as context:
        context.prec = 50
        context.rounding = ROUND_HALF_EVEN
        return _run(config, bars, rates, chosen)


def _run(
    config: BacktestConfig,
    bars: tuple[Candle, ...],
    rates: tuple[FundingRate, ...],
    strategy: Strategy,
) -> BacktestResult:
    if money(config.initial_capital) <= 0:
        raise ValueError("Initial capital is below settlement precision")
    portfolio = Portfolio(config)
    curve = [
        EquityPoint(
            time=config.start_time,
            equity=portfolio.cash,
            cash=portfolio.cash,
            margin=Decimal(0),
            unrealized_pnl=Decimal(0),
        )
    ]
    pending: OrderIntent | None = None
    funding_index = 0
    warnings: list[str] = []
    if (
        config.market_type is MarketType.PERPETUAL
        and config.funding_mode is FundingMode.ASSUME_ZERO
    ):
        warnings.append(
            "assume_zero: funding completeness is not verified; missing marks use the last completed close or first open."
        )

    def apply_funding(event: FundingRate, fallback: Decimal) -> None:
        if portfolio.position is not None:
            portfolio.fund(
                event.rate, event.mark_price if event.mark_price is not None else fallback
            )

    def apply_risk(risk: RiskExit | None, timestamp: datetime) -> None:
        if risk is None or portfolio.position is None:
            return
        side = portfolio.position.side
        fill = execution_price(
            risk.price,
            buy=portfolio.position.side is PositionSide.SHORT,
            slippage_bps=config.slippage_bps,
        )
        portfolio.close(fill, timestamp, reason=risk.reason, liquidated=risk.liquidated)
        if isinstance(strategy, RiskExitListener):
            strategy.on_risk_exit(side, risk.reason)

    position: Position | None = None
    for index, bar in enumerate(bars):
        trading = bar.time >= config.start_time
        if trading:
            fallback = bars[index - 1].close if index else bar.open
            while funding_index < len(rates) and rates[funding_index].time <= bar.time:
                apply_funding(rates[funding_index], fallback)
                funding_index += 1
            apply_risk(risk_exit(portfolio, bar, opening_only=True), bar.time)
            if pending is not None:
                _execute(portfolio, pending, bar, strategy)
                pending = None
            apply_risk(risk_exit(portfolio, bar, opening_only=True), bar.time)
            while funding_index < len(rates) and rates[funding_index].time < bar.time + HOUR:
                apply_funding(rates[funding_index], fallback)
                funding_index += 1
            apply_risk(risk_exit(portfolio, bar), bar.time + HOUR)
            if (
                index == len(bars) - 1
                and config.close_open_position_at_end
                and portfolio.position is not None
            ):
                position = portfolio.position
                fill = execution_price(
                    bar.close,
                    buy=position.side is PositionSide.SHORT,
                    slippage_bps=config.slippage_bps,
                )
                portfolio.close(fill, config.end_time, reason="end_of_test")
            position = portfolio.position
            curve.append(
                EquityPoint(
                    time=bar.time + HOUR,
                    equity=portfolio.equity(bar.close),
                    cash=portfolio.cash,
                    margin=position.margin if position else Decimal(0),
                    unrealized_pnl=portfolio.unrealized(bar.close),
                )
            )
        position = portfolio.position
        view = (
            None
            if position is None
            else PositionView(
                position.side,
                position.quantity,
                position.entry_price,
                position.entry_time,
                position.fees,
                position.funding,
            )
        )
        intent = strategy.on_bar(
            StrategyContext(
                time=bar.time + HOUR,
                history=History(bars, index + 1),
                equity=portfolio.equity(bar.close),
                cash=portfolio.cash,
                position=view,
                trading_enabled=trading,
                direction_mode=config.direction_mode,
            )
        )
        if intent is not None and not isinstance(intent, OrderIntent):
            raise TypeError("Strategy must return OrderIntent or None")
        if trading and index < len(bars) - 1:
            pending = intent
        elif trading and intent is not None:
            warnings.append(
                "Final-bar intent was not executed: there is no next open in the range."
            )
    if portfolio.total_adjustment:
        warnings.append("Isolated loss cap applied; inspect trade limited_loss_adjustment.")
    position = portfolio.position
    snapshot = (
        None
        if position is None
        else PositionSnapshot(
            trade_number=len(portfolio.trades) + 1,
            side=position.side,
            entry_time=position.entry_time,
            entry_price=position.entry_price,
            quantity=position.quantity,
            margin=position.margin,
        )
    )
    points = tuple(curve)
    if any(point.equity <= 0 for point in points[:-1]):
        warnings.append(
            "Volatility and Sharpe are undefined because an hourly return starts from zero equity."
        )
    return BacktestResult(
        data_sha256=fingerprint(bars, rates),
        strategy_implementation=f"{type(strategy).__module__}.{type(strategy).__qualname__}",
        config=config,
        summary=calculate_metrics(portfolio, points),
        trades=tuple(portfolio.trades),
        fills=tuple(portfolio.fills),
        equity_curve=points,
        open_position=snapshot,
        assumptions=ASSUMPTIONS,
        warnings=tuple(warnings),
        strategy_effective_parameters=strategy.parameters.model_dump(mode="json")
        if isinstance(strategy, ParameterizedStrategy)
        else {},
        strategy_diagnostics=strategy.diagnostics()
        if isinstance(strategy, DiagnosticsProvider)
        else StrategyDiagnostics(),
    )
