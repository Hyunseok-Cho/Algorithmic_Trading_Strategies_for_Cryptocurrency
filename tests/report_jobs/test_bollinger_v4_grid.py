"""The committed V4 grid must cover the complete approved research grid."""

from itertools import product
from pathlib import Path

from settings import load_config

ROOT = Path(__file__).resolve().parents[2]


def test_committed_v4_grid_has_every_combination_once() -> None:
    paths = list((ROOT / "backtest_configs/bollinger_mr/v4").glob("*.yaml"))
    actual = [
        (
            lambda c: (
                c.direction_mode.value,
                c.leverage,
                str(c.strategy_parameters["short_stop_loss_pct"]),
                c.strategy_parameters["short_skip_signals"],
            )
        )(load_config(path, defaults_path=None))
        for path in paths
    ]
    expected = set(
        product(("long_short", "short_only"), range(1, 6), map(str, range(2, 11)), range(4))
    )
    assert len(actual) == len(set(actual)) == 360
    assert set(actual) == expected
