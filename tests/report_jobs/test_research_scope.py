"""Scientific grid coverage and normalization of historical runtime inputs."""

from itertools import product
from pathlib import Path

import pytest

from report_jobs import audit_research_scope
from report_jobs.inventory import write_inventory
from report_jobs.protocol import research_scope_exclusion
from report_jobs.validation_state import config_digest
from settings import load_config, read_yaml

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def inventory_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "repo"
    target = "backtest_configs/macd/v1/sample.yaml"
    source = root / target
    source.parent.mkdir(parents=True)
    source.write_bytes((ROOT / "backtest_configs/macd/v1/spot_long_1x.yaml").read_bytes())
    (root / "config").mkdir()
    (root / "config/binance_taker.yaml").write_bytes(
        (ROOT / "config/binance_taker.yaml").read_bytes()
    )
    config = load_config(source, defaults_path=None)
    write_inventory(
        root / "docs/migrations/backtest-config-map.json",
        dict(
            unique_configs=1,
            counts={"migrated": 1},
            records=[
                dict(
                    target=target,
                    config_sha256=config_digest(config),
                    status="migrated",
                    strategy="macd",
                    version="v1",
                )
            ],
        ),
    )
    monkeypatch.setattr(audit_research_scope, "EXPECTED_COUNTS", {"macd/v1": 1})
    return root


def test_current_inventory_audit_requires_no_migration_sources(inventory_root: Path) -> None:
    result = audit_research_scope.audit(inventory_root, inventory_root / "audit")
    assert result["validation_passed"] and result["indexed"] == 1
    assert not result["errors"]


@pytest.mark.parametrize("mutation", ["identity", "extra"])
def test_inventory_audit_rejects_changed_or_unindexed_yaml(
    inventory_root: Path, mutation: str
) -> None:
    path = inventory_root / "backtest_configs/macd/v1/sample.yaml"
    if mutation == "identity":
        path.write_text(path.read_text().replace("fast: 12", "fast: 11"))
    else:
        path.with_name("unindexed.yaml").write_bytes(path.read_bytes())
    result = audit_research_scope.audit(inventory_root, inventory_root / "audit")
    assert not result["validation_passed"] and result["errors"]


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
