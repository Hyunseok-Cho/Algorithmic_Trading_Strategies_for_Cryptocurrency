"""Core account/trade summaries; undefined ratios are None rather than infinity."""

from decimal import Decimal

from engine.accounting import money
from engine.portfolio import Portfolio
from guardrails.models import EquityPoint, Performance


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
    )
