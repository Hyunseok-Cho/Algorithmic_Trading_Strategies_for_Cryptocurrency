"""Materialize the legacy V4 sweep: two directions, five leverages, nine SLs, four skips."""

import hashlib
import json
from collections import Counter
from itertools import product
from pathlib import Path
from typing import Any

import yaml

from cli.backtest import validate_strategy
from guardrails.models import BacktestConfig
from report_jobs.inventory import read_inventory, write_inventory
from report_jobs.migrate_configs import normalized
from settings import load_config, read_yaml


def key(config: BacktestConfig) -> tuple[str, int, str, int]:
    return (
        config.direction_mode.value,
        config.leverage,
        str(config.strategy_parameters["short_stop_loss_pct"]),
        int(str(config.strategy_parameters["short_skip_signals"])),
    )


def expand(root: Path) -> dict[str, Any]:
    directory = root / "backtest_configs/bollinger_mr/v4"
    old_paths = sorted(directory.glob("*.yaml"))
    base = read_yaml(old_paths[0])
    previous = {
        path.relative_to(root).as_posix(): key(load_config(path, defaults_path=None))
        for path in old_paths
    }
    inventory_path = root / "docs/migrations/backtest-config-map.json"
    inventory = read_inventory(inventory_path)
    source = root / "backend_dev/run_bollinger_skip_sweep.py"
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    targets = {}
    hashes = {}
    for direction, leverage, stop, skips in product(
        ("long_short", "short_only"), range(1, 6), range(2, 11), range(4)
    ):
        values = base | {"direction_mode": direction, "leverage": leverage, "allocation_pct": "100"}
        values["strategy_parameters"] = dict(base["strategy_parameters"]) | {
            "short_stop_loss_pct": str(stop),
            "short_skip_signals": skips,
        }
        side = "ls" if direction == "long_short" else "short"
        target = directory / f"fut_{side}_{leverage}x_ssl{stop}_skip{skips}.yaml"
        target.write_text(yaml.safe_dump(values, sort_keys=True), encoding="utf-8")
        config = load_config(target, defaults_path=None)
        validate_strategy(config)
        identity = key(config)
        targets[identity] = target.relative_to(root).as_posix()
        hashes[identity] = hashlib.sha256(
            json.dumps(normalized(config.model_dump(mode="json")), sort_keys=True).encode()
        ).hexdigest()
    covered = set()
    for row in inventory["records"]:
        previous_identity = previous.get(row.get("target", ""))
        if previous_identity is not None:
            row.update(
                target=targets[previous_identity],
                config_sha256=hashes[previous_identity],
                status="duplicate" if previous_identity in covered else "migrated",
            )
            covered.add(previous_identity)
    for identity, target_name in targets.items():
        if identity in covered:
            continue
        direction, leverage, stop_text, skips = identity
        inventory["records"].append(
            dict(
                source=f"backend_dev/run_bollinger_skip_sweep.py#{direction}/L{leverage}/SL{stop_text}/N{skips}",
                source_sha256=source_hash,
                strategy="bollinger_mr",
                version="v4",
                symbol="BTC/USDT:USDT",
                status="migrated",
                target=target_name,
                config_sha256=hashes[identity],
                evaluation_start=inventory["evaluation_start"],
                evaluation_end_exclusive=inventory["evaluation_end_exclusive"],
                origin="Materialized legacy runtime sweep; not an original YAML file",
            )
        )
    inventory["counts"] = dict(Counter(row["status"] for row in inventory["records"]))
    inventory["unique_configs"] = inventory["counts"]["migrated"]
    write_inventory(inventory_path, inventory)
    replacements = {root / target for target in targets.values()}
    for path in old_paths:
        if path not in replacements:
            path.unlink()
    return {"v4_configs": len(targets), "repository_configs": inventory["unique_configs"]}


if __name__ == "__main__":
    print(json.dumps(expand(Path.cwd())))
