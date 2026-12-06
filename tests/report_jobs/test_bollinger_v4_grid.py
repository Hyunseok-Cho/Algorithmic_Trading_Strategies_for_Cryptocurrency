"""The committed V4 grid must cover the complete legacy runtime experiment."""

import json
from itertools import product
from pathlib import Path

from report_jobs.expand_bollinger_v4 import expand, key
from report_jobs.inventory import read_inventory
from settings import load_config

ROOT = Path(__file__).resolve().parents[2]


def test_committed_v4_grid_has_every_combination_once() -> None:
    paths = list((ROOT / "backtest_configs/bollinger_mr/v4").glob("*.yaml"))
    actual = [key(load_config(path, defaults_path=None)) for path in paths]
    expected = set(
        product(("long_short", "short_only"), range(1, 6), map(str, range(2, 11)), range(4))
    )
    assert len(actual) == len(set(actual)) == 360
    assert set(actual) == expected


def test_grid_generation_is_complete_and_idempotent(tmp_path: Path) -> None:
    relative = "backtest_configs/bollinger_mr/v4/fut_ls_1x_ssl2_skip0.yaml"
    sample = tmp_path / relative
    sample.parent.mkdir(parents=True)
    sample.write_bytes((ROOT / relative).read_bytes())
    schedule = tmp_path / "config/funding/btcusdt_2024_2026.json"
    schedule.parent.mkdir(parents=True)
    schedule.write_bytes((ROOT / "config/funding/btcusdt_2024_2026.json").read_bytes())
    source = tmp_path / "backend_dev/run_bollinger_skip_sweep.py"
    source.parent.mkdir()
    source.write_text("# Legacy sweep provenance fixture\n")
    manifest = tmp_path / "docs/migrations/backtest-config-map.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        json.dumps(
            dict(
                evaluation_start="2024-01-01T00:00:00Z",
                evaluation_end_exclusive="2026-11-01T00:00:00Z",
                records=[dict(source="original.yaml", target=relative, status="migrated")],
            )
        )
    )
    assert expand(tmp_path) == {"v4_configs": 360, "repository_configs": 360}
    before = read_inventory(manifest)
    assert len(before["records"]) == 360
    assert expand(tmp_path) == {"v4_configs": 360, "repository_configs": 360}
    assert read_inventory(manifest) == before
