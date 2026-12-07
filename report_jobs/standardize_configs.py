"""Apply one explicit BTC market-taker research profile to the migration inventory."""

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml

from cli.backtest import validate_strategy
from guardrails.models import BacktestConfig
from report_jobs.inventory import read_inventory, write_inventory
from report_jobs.migrate_configs import END, START, normalized
from settings import load_config, read_yaml
from strategies.base import ParameterizedStrategy


def standardize(root: Path) -> dict[str, Any]:
    manifest_path = root / "docs/migrations/backtest-config-map.json"
    inventory: dict[str, Any] = read_inventory(manifest_path)
    schedule_path = root / "config/funding/btcusdt_2024_2026.json"
    schedule_raw = schedule_path.read_bytes()
    schedule = json.loads(schedule_raw)
    profile = read_yaml(root / "config/binance_taker.yaml")
    old_paths = sorted((root / "backtest_configs").rglob("*.yaml"))
    groups: dict[str, dict[str, Any]] = {}
    aliases: dict[str, str] = {}
    source_hashes = {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in old_paths
    }
    for path in old_paths:
        config = load_config(path, defaults_path=root / "config/defaults.yaml")
        values = config.model_dump(mode="json")
        fee = profile["fees"][config.market_type.value]
        values.update(
            start_time=START,
            end_time=END,
            warmup_bars=profile["warmup_bars"],
            slippage_bps=profile["slippage_bps"],
            fee_rate_open=fee,
            fee_rate_close=fee,
            funding_mode="strict",
            expected_funding_times=None,
            funding_schedule_source=None,
        )
        if config.market_type.value == "perpetual":
            values.update(
                expected_funding_times=schedule["expected_funding_times"],
                funding_schedule_source=schedule["source"],
            )
        checked = BacktestConfig.model_validate(values)
        strategy = validate_strategy(checked)
        if isinstance(strategy, ParameterizedStrategy):
            checked = BacktestConfig.model_validate(
                checked.model_dump()
                | {"strategy_parameters": strategy.parameters.model_dump(mode="json")}
            )
        identity = json.dumps(normalized(checked.model_dump(mode="json")), sort_keys=True)
        digest = hashlib.sha256(identity.encode()).hexdigest()
        groups[digest] = checked.model_dump(mode="json")
        aliases[path.relative_to(root).as_posix()] = digest
    targets: dict[str, str] = {}
    names: dict[str, int] = defaultdict(int)
    for digest, values in sorted(groups.items()):
        market = "spot" if values["market_type"] == "spot" else "fut"
        side = {"long_only": "long", "short_only": "short", "long_short": "ls"}[
            values["direction_mode"]
        ]
        stem = f"{market}_{side}_{values['leverage']}x"
        if values["strategy_id"] == "bollinger_mr" and values["strategy_version"] == "v1":
            stem += f"_{values['strategy_parameters']['exit_middle']}"
        if values["stop_loss_pct"] is not None:
            stem += f"_sl{values['stop_loss_pct']}"
        if values["take_profit_pct"] is not None:
            stem += f"_tp{values['take_profit_pct']}"
        params = values["strategy_parameters"]
        if directional := params.get("directional_protection"):
            for side, prefix in (("long", "l"), ("short", "s")):
                stem += (
                    f"_{prefix}sl{directional[side]['stop_loss_pct']}"
                    f"_{prefix}tp{directional[side]['take_profit_pct']}"
                )
        for key, label in (
            ("long_stop_loss_pct", "lsl"),
            ("long_take_profit_pct", "ltp"),
            ("short_stop_loss_pct", "ssl"),
            ("short_take_profit_pct", "stp"),
        ):
            if params.get(key) is not None:
                stem += f"_{label}{params[key]}"
        if values["strategy_id"] == "bollinger_mr" and values["strategy_version"] == "v4":
            stem += f"_skip{params['short_skip_signals']}"
        directory = Path("backtest_configs") / values["strategy_id"] / values["strategy_version"]
        base = (directory / stem).as_posix()
        names[base] += 1
        if names[base] > 1:
            stem += f"_p{names[base]}"
        target = directory / (stem + ".yaml")
        if market == "fut":
            values["expected_funding_times"] = None
            values["funding_schedule_source"] = None
            values["funding_schedule"] = {
                "path": "../../../config/funding/btcusdt_2024_2026.json",
                "sha256": hashlib.sha256(schedule_raw).hexdigest(),
            }
        (root / target).write_text(yaml.safe_dump(values, sort_keys=True), encoding="utf-8")
        targets[digest] = target.as_posix()
    # Delete only the enumerated old YAMLs inside this repository, after all replacements exist.
    replacement_paths = {root / target for target in targets.values()}
    seen = set()
    indexed = {row.get("target") for row in inventory["records"]}
    source_names = {row.get("source") for row in inventory["records"]}
    for source, digest in aliases.items():
        if source not in indexed:
            values = groups[digest]
            prior = next(
                (
                    row
                    for row in inventory["records"]
                    if row.get("source_sha256") == source_hashes[source]
                    and (
                        row.get("source") == source
                        or str(row.get("source", "")).startswith(source + "#")
                    )
                ),
                None,
            )
            if prior is not None:
                prior["target"] = source
                continue
            source_name = (
                source if source not in source_names else f"{source}#{source_hashes[source]}"
            )
            inventory["records"].append(
                dict(
                    source=source_name,
                    source_sha256=source_hashes[source],
                    target=source,
                    strategy=values["strategy_id"],
                    version=values["strategy_version"],
                    symbol=values["symbol"],
                    origin="New user-authored configuration",
                )
            )
            source_names.add(source_name)
    for row in inventory["records"]:
        if row.get("target") not in aliases:
            continue
        digest = aliases[row["target"]]
        row.update(
            target=targets[digest],
            config_sha256=digest,
            status="duplicate" if digest in seen else "migrated",
        )
        seen.add(digest)
    inventory.update(
        profile="binance-taker-funded",
        evaluation_start=START,
        evaluation_end_exclusive=END,
        counts=dict(Counter(row["status"] for row in inventory["records"])),
        unique_configs=len(groups),
    )
    if inventory["counts"].get("migrated", 0) != len(groups):
        raise ValueError("Every canonical configuration must have an inventory entry")
    write_inventory(manifest_path, inventory)
    for path in old_paths:
        if path not in replacement_paths:
            path.unlink()
    return inventory


if __name__ == "__main__":
    result = standardize(Path.cwd())
    print(json.dumps({key: value for key, value in result.items() if key != "records"}))
