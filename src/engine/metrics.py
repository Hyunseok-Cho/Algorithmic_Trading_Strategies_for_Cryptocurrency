"""Core account/trade summaries; undefined ratios are None rather than infinity."""

from datetime import timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from itertools import pairwise

from data.validation import HOUR
from engine.accounting import money
from engine.portfolio import Portfolio
from guardrails.models import EquityPoint, Performance

PERIODS_PER_YEAR = 365 * 24


def return_risk_metrics(
    curve: tuple[EquityPoint, ...],
    risk_free_rate_annual: Decimal = Decimal(0),
) -> tuple[Decimal | None, Decimal | None]:
    """Annualized sample volatility (%) and Sharpe from equally spaced hourly account returns."""
    if not risk_free_rate_annual.is_finite() or risk_free_rate_annual <= -1:
        raise ValueError("Effective annual risk-free rate must be finite and greater than -1")
    if any(right.time - left.time != HOUR for left, right in pairwise(curve)):
        raise ValueError("Risk metrics require equally spaced hourly equity observations")
    # Do not silently drop undefined returns after an account reaches zero.
    if len(curve) < 3 or any(point.equity <= 0 for point in curve[:-1]):
        return None, None
    with localcontext() as context:
        context.prec = 50
        context.rounding = ROUND_HALF_EVEN
        returns = [right.equity / left.equity - 1 for left, right in pairwise(curve)]
        mean = sum(returns, Decimal(0)) / len(returns)
        variance = sum(((value - mean) ** 2 for value in returns), Decimal(0)) / (len(returns) - 1)
        standard_deviation = variance.sqrt()
        scale = Decimal(PERIODS_PER_YEAR).sqrt()
        volatility = standard_deviation * scale * 100
        if standard_deviation == 0:
            return volatility, None
        risk_free_hourly = (1 + risk_free_rate_annual) ** (Decimal(1) / PERIODS_PER_YEAR) - 1
        sharpe = (mean - risk_free_hourly) / standard_deviation * scale
        return volatility, sharpe


def _seconds(delta: timedelta) -> Decimal:
    return Decimal(delta // timedelta(microseconds=1)) / 1_000_000


def calculate_metrics(portfolio: Portfolio, curve: tuple[EquityPoint, ...]) -> Performance:
    initial, ending = curve[0].equity, curve[-1].equity
    peak = initial
    max_drawdown = Decimal(0)
    max_drawdown_pct = Decimal(0)
    for point in curve:
        peak = max(peak, point.equity)
        drawdown = peak - point.equity
        max_drawdown = max(max_drawdown, drawdown)
        if peak:
            max_drawdown_pct = max(max_drawdown_pct, drawdown / peak * 100)
    winners = [trade.net_pnl for trade in portfolio.trades if trade.net_pnl > 0]
    losses = [-trade.net_pnl for trade in portfolio.trades if trade.net_pnl < 0]
    profit, loss = sum(winners, Decimal(0)), sum(losses, Decimal(0))
    net = money(ending - initial)
    expected = (
        portfolio.total_gross
        - portfolio.total_fees
        + portfolio.total_funding
        + curve[-1].unrealized_pnl
    )
    volatility, sharpe = return_risk_metrics(curve, portfolio.request.risk_free_rate_annual)
    duration = _seconds(portfolio.request.end_time - portfolio.request.start_time)
    exposed = sum((_seconds(t.exit_time - t.entry_time) for t in portfolio.trades), Decimal(0))
    if portfolio.position is not None:
        exposed += _seconds(portfolio.request.end_time - portfolio.position.entry_time)
    liquidations = sum(trade.liquidated for trade in portfolio.trades)
    return Performance(
        initial_equity=initial,
        ending_equity=ending,
        net_pnl=net,
        total_return_pct=net / initial * 100,
        realized_gross_pnl=portfolio.total_gross,
        total_fees=portfolio.total_fees,
        total_funding=portfolio.total_funding,
        unrealized_pnl=curve[-1].unrealized_pnl,
        limited_loss_adjustment=portfolio.total_adjustment,
        settlement_residual=money(net - expected),
        max_drawdown=max_drawdown,
        max_drawdown_pct=max_drawdown_pct,
        trade_count=len(portfolio.trades),
        order_count=portfolio.order_count,
        win_rate_pct=Decimal(len(winners)) / len(portfolio.trades) * 100
        if portfolio.trades
        else None,
        profit_factor=profit / loss if loss else None,
        volatility_annual_pct=volatility,
        sharpe_ratio=sharpe,
        market_exposure_pct=exposed / duration * 100,
        liquidation_count=liquidations,
        liquidation_rate_pct=Decimal(liquidations) / len(portfolio.trades) * 100
        if portfolio.trades
        else None,
        periods_per_year=PERIODS_PER_YEAR,
    )
