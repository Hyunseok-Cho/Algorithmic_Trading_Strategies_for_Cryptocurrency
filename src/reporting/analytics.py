"""Pure report analytics derived from exact engine results and validated input bars."""

from collections import Counter
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from itertools import pairwise
from statistics import median

from data.validation import HOUR
from engine.execution import execution_price
from engine.metrics import PERIODS_PER_YEAR
from guardrails.models import BacktestResult, Candle
from guardrails.reporting import DailyStatistics, ReportEquityPoint, ReportSummary, ReportTrade

METRIC_POLICY = {
    "returns": "Hourly simple account returns, including flat-position periods; UTC candle-close equity.",
    "annualization": "8760 hours/year, sample volatility ddof=1; square-root scaling assumes uncorrelated returns.",
    "risk_free": "Effective annual config rate converted geometrically to hourly; benchmark only, no cash interest.",
    "sortino": "Mean hourly excess return / RMS of min(hourly excess return, 0), using all hours; annualized by sqrt(8760).",
    "calmar": "Compound annual account return / maximum drawdown; requires >=365 days, positive ending equity and nonzero drawdown.",
    "daily": "UTC calendar days; midnight equity closes the preceding day. Midnight trade exits belong to that date, except evaluation-end exits are clipped to the preceding instant (legacy convention). Partial days are flagged.",
    "trade_statistics": "Completed round trips only; wins/losses and expectancy use net PnL. total_loss is signed negative. Breakeven breaks both streaks.",
    "realized_pnl": "Realized gross minus all booked fees plus all booked funding; includes costs/funding of any still-open position, following the legacy account reconciliation convention.",
    "drawdown": "Stored hourly equity, not intrabar extremes; drawdown start/end identify the peak and trough of maximum percentage drawdown. Underwater time includes unrecovered final drawdowns.",
    "risk": "Initial quantity times entry-to-SL price loss, excluding fees/funding in the denominator; R uses net PnL. No SL gives null risk and R.",
    "exposure": "Modeled time with any remaining position / evaluation duration; no leverage or quantity weighting.",
}


def _average(values: list[Decimal]) -> Decimal | None:
    return sum(values, Decimal(0)) / len(values) if values else None


def equity_rows(result: BacktestResult) -> tuple[ReportEquityPoint, ...]:
    peak = result.equity_curve[0].equity
    rows = []
    for point in result.equity_curve:
        peak = max(peak, point.equity)
        decline = peak - point.equity
        rows.append(
            ReportEquityPoint(
                **point.model_dump(),
                peak_equity=peak,
                drawdown=decline,
                drawdown_pct=decline / peak * 100 if peak else Decimal(0),
            )
        )
    return tuple(rows)


def daily_rows(result: BacktestResult) -> tuple[DailyStatistics, ...]:
    endings: dict[date, Decimal] = {}
    hours: Counter[date] = Counter()
    epsilon = timedelta(microseconds=1)
    for point in result.equity_curve[1:]:
        day = (point.time - epsilon).date()
        endings[day] = point.equity
        hours[day] += 1
    completed = Counter(
        min(trade.exit_time, result.config.end_time - epsilon).date() for trade in result.trades
    )
    previous = result.summary.initial_equity
    rows = []
    for day, ending in endings.items():
        rows.append(
            DailyStatistics(
                date=day,
                opening_equity=previous,
                ending_equity=ending,
                pnl=ending - previous,
                return_pct=(ending / previous - 1) * 100 if previous else None,
                completed_trades=completed[day],
                observed_hours=hours[day],
                partial_day=hours[day] != 24,
            )
        )
        previous = ending
    return tuple(rows)


def trade_rows(result: BacktestResult) -> tuple[ReportTrade, ...]:
    bands = {item.time: item.middle for item in result.strategy_diagnostics.signal_bands}
    fixed = result.strategy_effective_parameters.get("exit_middle") == "fixed"
    rows = []
    for trade in result.trades:
        entry = bands.get(trade.entry_time)
        exit_middle = bands.get(trade.exit_time) if trade.exit_reason == "signal" else None
        rows.append(
            ReportTrade(
                **trade.model_dump(),
                entry_signal_middle=entry,
                exit_signal_middle=exit_middle,
                target_middle=entry if fixed else exit_middle,
            )
        )
    return tuple(rows)


def report_analytics(
    result: BacktestResult, bars: tuple[Candle, ...]
) -> tuple[ReportSummary, tuple[ReportEquityPoint, ...], tuple[DailyStatistics, ...]]:
    with localcontext() as context:
        context.prec, context.rounding = 50, ROUND_HALF_EVEN
        return _analytics(result, bars)


def _analytics(
    result: BacktestResult, bars: tuple[Candle, ...]
) -> tuple[ReportSummary, tuple[ReportEquityPoint, ...], tuple[DailyStatistics, ...]]:
    config, base, trades = result.config, result.summary, result.trades
    curve, daily = equity_rows(result), daily_rows(result)
    wins = [trade for trade in trades if trade.net_pnl > 0]
    losses = [trade for trade in trades if trade.net_pnl < 0]
    count = len(trades)
    longest_win = longest_loss = win_streak = loss_streak = 0
    for trade in trades:
        win_streak = win_streak + 1 if trade.net_pnl > 0 else 0
        loss_streak = loss_streak + 1 if trade.net_pnl < 0 else 0
        longest_win, longest_loss = max(longest_win, win_streak), max(longest_loss, loss_streak)
    peak_time = curve[0].time
    largest = Decimal(0)
    start: datetime | None = None
    end: datetime | None = None
    underwater = Decimal(0)
    for point in curve:
        if point.drawdown == 0:
            peak_time = point.time
        else:
            underwater = max(
                underwater,
                Decimal((point.time - peak_time) // timedelta(microseconds=1)) / 1_000_000,
            )
        if point.drawdown_pct > largest:
            largest, start, end = point.drawdown_pct, peak_time, point.time
    reasons: dict[str, str] = {}
    sortino: Decimal | None = None
    if len(curve) >= 3 and all(point.equity > 0 for point in curve[:-1]):
        hourly_rf = (1 + config.risk_free_rate_annual) ** (Decimal(1) / PERIODS_PER_YEAR) - 1
        excess = [right.equity / left.equity - 1 - hourly_rf for left, right in pairwise(curve)]
        downside = (
            sum((min(value, Decimal(0)) ** 2 for value in excess), Decimal(0)) / len(excess)
        ).sqrt()
        if downside:
            sortino = (
                (sum(excess, Decimal(0)) / len(excess))
                / downside
                * Decimal(PERIODS_PER_YEAR).sqrt()
            )
    years = Decimal((config.end_time - config.start_time) // HOUR) / PERIODS_PER_YEAR
    annual_return = (
        ((base.ending_equity / base.initial_equity) ** (1 / years) - 1) * 100
        if years >= 1 and base.ending_equity > 0
        else None
    )
    calmar = (
        annual_return / base.max_drawdown_pct
        if annual_return is not None and base.max_drawdown_pct
        else None
    )
    first, last = bars[config.warmup_bars], bars[-1]
    entry_price = execution_price(first.open, buy=True, slippage_bps=config.slippage_bps)
    exit_price = execution_price(last.close, buy=False, slippage_bps=config.slippage_bps)
    budget = base.initial_equity * config.allocation_pct / 100
    quantity = budget / (entry_price * (1 + config.fee_rate_open))
    hold = base.initial_equity - budget + quantity * exit_price * (1 - config.fee_rate_close)
    hold_return = (hold / base.initial_equity - 1) * 100
    pnl = [trade.net_pnl for trade in trades]
    days = len(daily)
    active = len(
        {
            min(trade.exit_time, config.end_time - timedelta(microseconds=1)).date()
            for trade in trades
        }
    )
    counters = dict(result.strategy_diagnostics.counters)
    if "trades_with_deferred_exit" in counters:
        deferred = set(result.strategy_diagnostics.deferred_entry_times)
        counters["deferred_trades_closed_profitable"] = sum(
            trade.entry_time in deferred and trade.net_pnl > 0 for trade in trades
        )
    values = dict(
        realized_pnl=base.realized_gross_pnl - base.total_fees + base.total_funding,
        gross_pnl=base.realized_gross_pnl + base.unrealized_pnl,
        uncapped_price_pnl=base.realized_gross_pnl
        + base.unrealized_pnl
        - base.limited_loss_adjustment,
        open_positions=int(result.open_position is not None),
        long_trades=sum(trade.position_side == "long" for trade in trades),
        short_trades=sum(trade.position_side == "short" for trade in trades),
        winning_trades=len(wins),
        losing_trades=len(losses),
        breakeven_trades=count - len(wins) - len(losses),
        total_profit=sum((trade.net_pnl for trade in wins), Decimal(0)),
        total_loss=sum((trade.net_pnl for trade in losses), Decimal(0)),
        best_profit=max((trade.net_pnl for trade in wins), default=None),
        worst_loss=min((trade.net_pnl for trade in losses), default=None),
        average_profit=_average([trade.net_pnl for trade in wins]),
        average_loss=_average([trade.net_pnl for trade in losses]),
        median_trade_pnl=median(pnl) if pnl else None,
        average_trade_return_pct=_average([trade.net_return_pct for trade in trades]),
        average_winning_return_pct=_average([trade.net_return_pct for trade in wins]),
        average_losing_return_pct=_average([trade.net_return_pct for trade in losses]),
        expectancy=_average(pnl),
        average_holding_seconds=_average(
            [Decimal(str(trade.duration_seconds)) for trade in trades]
        ),
        calendar_days=days,
        average_trades_per_calendar_day=Decimal(count) / days,
        average_trades_per_active_day=Decimal(count) / active if active else None,
        longest_win_streak=longest_win,
        longest_loss_streak=longest_loss,
        max_drawdown_start=start,
        max_drawdown_end=end,
        longest_underwater_seconds=underwater,
        sortino_ratio=sortino,
        calmar_ratio=calmar,
        annualized_return_pct=annual_return,
        buy_and_hold_ending_equity=hold,
        buy_and_hold_return_pct=hold_return,
        excess_return_pct=base.total_return_pct - hold_return,
        buy_and_hold_definition="Unlevered long hold on the same trade-price dataset, using effective allocation and entry/exit fees/slippage; excludes funding and liquidation.",
        strategy_counters=counters,
    )
    for key, value in base.model_dump().items():
        if value is None:
            reasons[key] = "No valid denominator or insufficient observations; see metric_policy."
    for key, value in values.items():
        if value is None:
            reasons[key] = "No applicable completed trades or zero denominator."
    if not losses:
        reasons["profit_factor"] = "No losing completed trades (zero denominator)."
        for key in ("worst_loss", "average_loss", "average_losing_return_pct"):
            reasons[key] = "No losing completed trades."
    if not wins:
        for key in ("best_profit", "average_profit", "average_winning_return_pct"):
            reasons[key] = "No winning completed trades."
    if start is None:
        reasons["max_drawdown_start"] = reasons["max_drawdown_end"] = "No recorded equity drawdown."
    if sortino is None:
        reasons["sortino_ratio"] = (
            "Need >=2 valid hourly returns and nonzero downside deviation relative to the hourly risk-free rate."
        )
    if calmar is None:
        reasons["calmar_ratio"] = (
            "Need >=365 days, positive ending equity and nonzero maximum drawdown."
        )
    if annual_return is None:
        reasons["annualized_return_pct"] = "Need >=365 days and positive ending equity."
    return ReportSummary(**base.model_dump(), **values, na_reasons=reasons), curve, daily
