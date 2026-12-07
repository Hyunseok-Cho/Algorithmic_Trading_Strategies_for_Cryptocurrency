"""Scientific grid coverage and normalization of historical runtime inputs."""

import json
from itertools import product
from pathlib import Path

import pytest
import yaml

from report_jobs.audit_research_scope import (
    normalize,
    original_request,
    portable,
    research_scope_exclusion,
    semantic_digest,
)
from report_jobs.validation_state import file_digest
from settings import load_config, read_yaml

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("version", ["v1", "v2", "v3", "v4"])
def test_pre_matched_bollinger_scope_keeps_full_allocation(version: str) -> None:
    values = dict(strategy_id="bollinger_mr", strategy_version=version, allocation_pct="50")
    assert research_scope_exclusion(values) is not None
    assert research_scope_exclusion(values | {"allocation_pct": "100"}) is None
    for path in (ROOT / "backtest_configs/bollinger_mr" / version).glob("*.yaml"):
        assert str(read_yaml(path)["allocation_pct"]) == "100", path


@pytest.mark.parametrize("version", ["v5", "v6"])
def test_matched_bollinger_versions_remain_in_scope(version: str) -> None:
    assert (
        research_scope_exclusion(
            dict(strategy_id="bollinger_mr", strategy_version=version, allocation_pct="50")
        )
        is None
    )


def test_bollinger_v1_keeps_fixed_and_dynamic_with_same_sizing() -> None:
    directory = ROOT / "backtest_configs/bollinger_mr/v1"
    paths = list(directory.glob("*.yaml"))
    assert len(paths) == 32
    assert len(list(directory.glob("*_fixed.yaml"))) == 16
    assert len(list(directory.glob("*_dynamic.yaml"))) == 16
    assert not list(directory.glob("*_a*.yaml"))
    modes = [read_yaml(path)["strategy_parameters"]["exit_middle"] for path in paths]
    assert modes.count("fixed") == modes.count("dynamic") == 16
    expected = {
        f"{market}_{side}_{leverage}x_{mode}.yaml"
        for mode in ("fixed", "dynamic")
        for market, side, leverage in [
            ("spot", "long", 1),
            *product(("fut",), ("long", "short", "ls"), range(1, 6)),
        ]
    }
    assert {path.name for path in paths} == expected
    for path in paths:
        assert path.stem.endswith("_" + read_yaml(path)["strategy_parameters"]["exit_middle"])


@pytest.mark.parametrize("version", ["v4", "v5", "v6"])
def test_combined_followups_use_selected_protection(version: str) -> None:
    actual = []
    for path in (ROOT / "backtest_configs/rsi_macd" / version).glob("*.yaml"):
        values = read_yaml(path)
        assert research_scope_exclusion(values) is None
        if version in ("v5", "v6"):
            assert values["strategy_parameters"]["reentry_lock"] == "short_only"
            both_locked = values | {
                "strategy_parameters": values["strategy_parameters"] | {"reentry_lock": "both"}
            }
            assert research_scope_exclusion(both_locked) is not None
        assert values["market_type"] == "perpetual"
        actual.append((values["direction_mode"], values["leverage"]))
        if values["direction_mode"] == "long_short":
            assert values["strategy_parameters"]["directional_protection"] == {
                "long": {"stop_loss_pct": "4", "take_profit_pct": "12"},
                "short": {"stop_loss_pct": "2", "take_profit_pct": "4"},
            }
    assert len(actual) == len(set(actual)) == 15
    assert set(actual) == set(product(("long_only", "short_only", "long_short"), range(1, 6)))


def test_old_combined_sweep_is_not_recreated() -> None:
    base = read_yaml(ROOT / "backtest_configs/rsi_macd/v5/fut_ls_1x_lsl4_ltp12_ssl2_stp4.yaml")
    for stop, target, lock in product(
        range(2, 11), (None, *range(4, 21, 2)), ("none", "short_only", "long_only", "both")
    ):
        values = base | dict(stop_loss_pct=stop, take_profit_pct=target)
        values["strategy_parameters"] = dict(base["strategy_parameters"]) | dict(
            directional_protection=None, reentry_lock=lock
        )
        assert research_scope_exclusion(values) is not None


def test_normalization_preserves_allocation_and_rejects_retired_prototype() -> None:
    config = load_config(
        ROOT / "backtest_configs/bollinger_mr/v1/fut_ls_2x_dynamic.yaml", defaults_path=None
    )
    schedule = json.loads((ROOT / "config/funding/btcusdt_2024_2026.json").read_bytes())
    profile = read_yaml(ROOT / "config/binance_taker.yaml")
    values = config.model_dump(mode="json") | {"allocation_pct": "50"}
    normalized = normalize(values, schedule, profile)
    assert normalized.allocation_pct == 50 and normalized.warmup_bars == 100
    values["strategy_parameters"] = dict(values["strategy_parameters"]) | {
        "short_entry_cost_filter": True
    }
    with pytest.raises(ValueError):
        normalize(values, schedule, profile)


def test_matched_sizing_is_not_misclassified_as_missing() -> None:
    config = load_config(
        ROOT / "backtest_configs/bollinger_mr/v5/fut_ls_2x_ssl8.yaml", defaults_path=None
    )
    from strategies.base import ConfigTransformer
    from strategies.registry import create_strategy

    strategy = create_strategy(config)
    assert isinstance(strategy, ConfigTransformer)
    effective = strategy.effective_config(config)
    assert effective.allocation_pct != config.allocation_pct
    assert semantic_digest(config) == semantic_digest(effective)


def test_bounded_request_reader_and_portable_schedule(tmp_path: Path) -> None:
    config = load_config(
        ROOT / "backtest_configs/rsi_macd/v5/fut_ls_1x_lsl4_ltp12_ssl2_stp4.yaml",
        defaults_path=None,
    )
    path = tmp_path / "legacy.json"
    values = config.model_dump(mode="json")
    path.write_text(json.dumps({"request": values, "trades": [0] * 400000}))
    assert original_request(path) == values
    portable_values = portable(config, file_digest(ROOT / "config/funding/btcusdt_2024_2026.json"))
    assert portable_values["expected_funding_times"] is None
    assert len(yaml.safe_dump(portable_values)) < 10000
