"""Long SL reentry skips and fee-adjusted sizing validation."""

from decimal import Decimal

import pytest

from backend_dev.run_backtest import DEV_DIR
from backend_dev.strategies.bollinger_mr.v6 import UserStrategy
from backend_dev.strategies.rsi_macd.v6 import matched_allocation_pct
from backend_dev.tests.test_macd_dev import context
from trading_lab.domain.enums import SignalAction
from trading_lab.interfaces.cli import load_request


def test_long_stop_skips_two_fresh_long_signals():
    strategy = UserStrategy(period=4, deviations="1")
    ctx = context([100, 100, 100, 80, 88])
    strategy.on_risk_exit("short", "stop_loss")
    assert strategy.on_bar(ctx).action is SignalAction.TARGET_LONG
    strategy.on_risk_exit("long", "stop_loss")
    assert strategy.on_bar(ctx) is None
    assert strategy.on_bar(ctx) is None
    assert strategy.on_bar(ctx).action is SignalAction.TARGET_LONG
    assert strategy.skipped_long_signals == 2
    strategy.on_risk_exit("long", "stop_loss")
    assert strategy.remaining_long_skips == 2


def test_v6_configs_and_allocation_validation():
    paths = list((DEV_DIR / "config/bollinger_mr/v6").glob("*.yaml"))
    assert len(paths) == 5
    for path in paths:
        req = load_request(path)
        strategy = UserStrategy(**req.strategy_parameters)
        effective = strategy.effective_request(req)
        strategy.validate_request(effective)
        assert effective.allocation_pct == matched_allocation_pct(req)
        assert strategy.long_stop_loss_pct == Decimal(8)
        assert strategy.long_skip_signals == 2
        if req.leverage > 1:
            with pytest.raises(ValueError, match="fee-adjusted"):
                strategy.validate_request(req)
