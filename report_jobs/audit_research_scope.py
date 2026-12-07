"""Inventory runtime grids and historical batch overrides without executing legacy scripts."""

import argparse
import csv
import json
import re
from collections import Counter
from decimal import Decimal
from itertools import product
from pathlib import Path
from typing import Any

import yaml

from cli.backtest import validate_strategy
from guardrails.models import BacktestConfig
from report_jobs.inventory import read_inventory, write_inventory
from report_jobs.migrate_configs import END, START
from report_jobs.validation_state import config_digest, file_digest
from settings import load_config, read_yaml
from strategies.base import ConfigTransformer, ParameterizedStrategy


def normalize(
    values: dict[str, Any], schedule: dict[str, Any], profile: dict[str, Any]
) -> BacktestConfig:
    values = dict(values)
    values.pop("funding_schedule", None)
    perpetual = values["market_type"] == "perpetual"
    leverage = Decimal(str(values.get("leverage", 1)))
    if leverage != leverage.to_integral_value():
        raise ValueError("Leverage must be an integer")
    fee = profile["fees"]["perpetual" if perpetual else "spot"]
    values.update(
        start_time=START,
        end_time=END,
        warmup_bars=profile["warmup_bars"],
        leverage=int(leverage),
        fee_rate_open=fee,
        fee_rate_close=fee,
        slippage_bps=profile["slippage_bps"],
        funding_mode="strict",
        expected_funding_times=schedule["expected_funding_times"] if perpetual else None,
        funding_schedule_source=schedule["source"] if perpetual else None,
    )
    parameters = dict(values.get("strategy_parameters", {}))
    for key in ("macd_filter", "exit_rule"):
        parameters.pop(key, None)  # Legacy effective-request reporting labels, not inputs.
    values["strategy_parameters"] = parameters
    config = BacktestConfig.model_validate(values)
    strategy = validate_strategy(config)
    if isinstance(strategy, ParameterizedStrategy):
        config = BacktestConfig.model_validate(
            config.model_dump()
            | {"strategy_parameters": strategy.parameters.model_dump(mode="json")}
        )
    return config


def semantic_digest(config: BacktestConfig) -> str:
    strategy = validate_strategy(config)
    return config_digest(
        strategy.effective_config(config) if isinstance(strategy, ConfigTransformer) else config
    )


def research_scope_exclusion(values: dict[str, Any]) -> str | None:
    # Seminar version definitions reserve matched-notional sizing for V5/V6.
    if (
        values.get("strategy_id") == "bollinger_mr"
        and values.get("strategy_version") in ("v1", "v2", "v3", "v4")
        and Decimal(str(values.get("allocation_pct", 100))) != 100
    ):
        return "Historical sizing comparison outside the seminar's Bollinger V1-V4 scope"
    if values.get("strategy_id") == "rsi_macd" and values.get("strategy_version") in (
        "v4",
        "v5",
        "v6",
    ):
        mode = values.get("direction_mode")
        parameters = values.get("strategy_parameters", {})
        if (
            values["strategy_version"] in ("v5", "v6")
            and parameters.get("reentry_lock") != "short_only"
        ):
            return "V5/V6 follow-up experiments apply reentry locks to shorts only"
        directional = parameters.get("directional_protection")
        sides = (
            ("long", "short")
            if mode == "long_short"
            else (("long",) if mode == "long_only" else ("short",))
        )
        for side in sides:
            protection = directional.get(side, {}) if directional else values
            expected = (Decimal(4), Decimal(12)) if side == "long" else (Decimal(2), Decimal(4))
            actual = tuple(protection.get(key) for key in ("stop_loss_pct", "take_profit_pct"))
            if (
                any(value is None for value in actual)
                or tuple(map(Decimal, map(str, actual))) != expected
            ):
                return "Follow-up SL/TP is fixed: long 4/12 and short 2/4"
        if mode == "long_short" and not directional:
            return "Long-short follow-up experiments require separate long/short protection"
    return None


def portable(config: BacktestConfig, schedule_hash: str) -> dict[str, Any]:
    values = config.model_dump(mode="json")
    values.update(expected_funding_times=None, funding_schedule_source=None)
    if config.market_type.value == "perpetual":
        values["funding_schedule"] = dict(
            path="../../../config/funding/btcusdt_2024_2026.json", sha256=schedule_hash
        )
    return values


def original_request(path: Path) -> dict[str, Any]:
    # Read a bounded prefix: legacy request objects precede the large trade/equity tables.
    with path.open(encoding="utf-8-sig") as stream:
        prefix = stream.read(1_048_576)
    match = re.search(r'"request"\s*:\s*', prefix)
    if match is None:
        raise ValueError("Legacy result has no request in its bounded metadata prefix")
    value, _ = json.JSONDecoder().raw_decode(prefix, match.end())
    if not isinstance(value, dict):
        raise ValueError("Legacy request must be a mapping")
    return value


def audit(root: Path, output: Path, *, materialize: str = "none") -> dict[str, Any]:
    manifest_path = root / "docs/migrations/backtest-config-map.json"
    inventory = read_inventory(manifest_path)
    schedule_path = root / "config/funding/btcusdt_2024_2026.json"
    schedule = json.loads(schedule_path.read_bytes())
    schedule_hash = file_digest(schedule_path)
    profile = read_yaml(root / "config/binance_taker.yaml")
    existing = {
        row["config_sha256"]: row["target"]
        for row in inventory["records"]
        if row["status"] == "migrated"
    }
    semantic = {
        semantic_digest(load_config(root / target, defaults_path=None)): target
        for target in existing.values()
    }
    v5_base = load_config(
        root / "backtest_configs/rsi_macd/v5/fut_ls_1x_lsl4_ltp12_ssl2_stp4.yaml",
        defaults_path=None,
    ).model_dump(mode="json")
    records: list[dict[str, Any]] = []
    missing: dict[str, tuple[BacktestConfig, dict[str, Any]]] = {}

    def consider(source: str, values: dict[str, Any], group: str, source_file: Path) -> None:
        record: dict[str, Any] = dict(
            source=source, group=group, source_file=source_file.relative_to(root).as_posix()
        )
        if values.get("strategy_id") == "donchian" or values.get("symbol") not in (
            "BTC/USDT",
            "BTC/USDT:USDT",
        ):
            record.update(status="excluded", reason="Outside approved BTC/four-family scope")
        elif reason := research_scope_exclusion(values):
            record.update(status="excluded", reason=reason)
        else:
            try:
                config = normalize(values, schedule, profile)
                digest = config_digest(config)
                effective = semantic_digest(config)
                matched = existing.get(digest) or semantic.get(effective)
                record.update(
                    config_sha256=digest,
                    strategy=config.strategy_id.value,
                    version=config.strategy_version,
                    status="covered" if matched else "missing",
                    target=matched,
                )
                if matched is None:
                    missing.setdefault(digest, (config, record))
            except (ValueError, KeyError, TypeError) as error:
                record.update(status="unsupported", reason=str(error))
        records.append(record)

    sweep = root / "backend_dev/run_v5_sweep.py"
    for version, mode, leverage in product(
        ("v4", "v5", "v6"), ("long_only", "short_only", "long_short"), range(1, 6)
    ):
        values = v5_base | dict(strategy_version=version, direction_mode=mode, leverage=leverage)
        values["strategy_parameters"] = dict(v5_base["strategy_parameters"])
        if version == "v4":
            values["strategy_parameters"].pop("reentry_lock")
        if mode != "long_short":
            values["strategy_parameters"]["directional_protection"] = None
            values.update(
                stop_loss_pct="4" if mode == "long_only" else "2",
                take_profit_pct="12" if mode == "long_only" else "4",
            )
        consider(
            f"selected-followup#{version}/{mode}/L{leverage}",
            values,
            "rsi_macd_selected_v4_v6",
            root / "config/binance_taker.yaml",
        )
    for leverage, stop, target, lock in product(
        range(1, 6),
        range(2, 11),
        (None, *range(4, 21, 2)),
        ("none", "short_only", "long_only", "both"),
    ):
        values = v5_base | dict(
            leverage=leverage,
            stop_loss_pct=str(stop),
            take_profit_pct=None if target is None else str(target),
        )
        values["strategy_parameters"] = dict(v5_base["strategy_parameters"]) | dict(
            reentry_lock=lock, directional_protection=None
        )
        consider(
            f"{sweep.relative_to(root).as_posix()}#L{leverage}/SL{stop}/TP{target}/lock-{lock}",
            values,
            "rsi_macd_v5_grid",
            sweep,
        )

    rsi_base = load_config(
        root / "backtest_configs/rsi/v1/spot_long_1x.yaml", defaults_path=None
    ).model_dump(mode="json")
    rsi_script = root / "backend/scripts/run_backtest_batch.py"
    consider(
        f"{rsi_script.relative_to(root).as_posix()}#BTC/v1/spot",
        rsi_base,
        "rsi_runtime_matrix",
        rsi_script,
    )
    for version, mode, leverage in product(
        ("v1", "v2", "v3"), ("long_only", "short_only", "long_short"), range(1, 6)
    ):
        for rsi_stop in (None,) if version == "v1" else range(2, 11):
            values = rsi_base | dict(
                strategy_version=version,
                market_type="perpetual",
                symbol="BTC/USDT:USDT",
                direction_mode=mode,
                leverage=leverage,
                stop_loss_pct=None if rsi_stop is None else str(rsi_stop),
                take_profit_pct=str(2 * rsi_stop)
                if version == "v3" and rsi_stop is not None
                else None,
            )
            consider(
                f"{rsi_script.relative_to(root).as_posix()}#BTC/{version}/{mode}/L{leverage}/SL{rsi_stop}",
                values,
                "rsi_runtime_matrix",
                rsi_script,
            )

    boll_base = load_config(
        root / "backtest_configs/bollinger_mr/v4/fut_ls_1x_ssl2_skip0.yaml", defaults_path=None
    ).model_dump(mode="json")
    boll_script = root / "backend_dev/run_bollinger_skip_sweep.py"
    for mode, leverage, short_stop, skip in product(
        ("long_short", "short_only"), range(1, 6), range(2, 11), range(4)
    ):
        values = boll_base | dict(direction_mode=mode, leverage=leverage)
        values["strategy_parameters"] = dict(boll_base["strategy_parameters"]) | dict(
            short_stop_loss_pct=str(short_stop), short_skip_signals=skip
        )
        consider(
            f"{boll_script.relative_to(root).as_posix()}#{mode}/L{leverage}/SL{short_stop}/N{skip}",
            values,
            "bollinger_v4_runtime_grid",
            boll_script,
        )

    for parent in (root / "backend/reports/batches", root / "backend_dev/reports/batches"):
        for summary in sorted(parent.glob("*/summary.csv")):
            with summary.open(encoding="utf-8-sig", newline="") as stream:
                for index, row in enumerate(csv.DictReader(stream)):
                    if row.get("status") != "succeeded":
                        continue
                    try:
                        request = original_request(Path(row["report_directory"]) / "result.json")
                        consider(
                            f"{summary.relative_to(root).as_posix()}#row-{index + 1}",
                            request,
                            summary.parent.name,
                            summary,
                        )
                    except (OSError, ValueError, KeyError) as error:
                        records.append(
                            dict(
                                source=f"{summary.relative_to(root).as_posix()}#row-{index + 1}",
                                group=summary.parent.name,
                                status="unavailable",
                                reason=str(error),
                            )
                        )

    added = []
    if materialize != "none":
        for digest, (config, origin) in missing.items():
            if materialize == "v5" and origin["group"] != "rsi_macd_v5_grid":
                continue
            side = {"long_only": "long", "short_only": "short", "long_short": "ls"}[
                config.direction_mode.value
            ]
            stem = f"{'spot' if config.market_type.value == 'spot' else 'fut'}_{side}_{config.leverage}x"
            if config.strategy_id.value == "rsi_macd":
                if config.strategy_parameters.get("directional_protection") is not None:
                    stem += "_lsl4_ltp12_ssl2_stp4"
                else:
                    stem += f"_sl{config.stop_loss_pct}_tp{config.take_profit_pct}"
            else:
                stem += f"_{config.strategy_parameters.get('exit_middle', 'dynamic')}"
            target = (
                Path("backtest_configs")
                / config.strategy_id.value
                / config.strategy_version
                / (stem + ".yaml")
            )
            if (root / target).exists():
                raise ValueError(f"Destination collision: {target}")
            (root / target).write_text(
                yaml.safe_dump(portable(config, schedule_hash), sort_keys=True), encoding="utf-8"
            )
            if config_digest(load_config(root / target, defaults_path=None)) != digest:
                raise ValueError("Generated configuration changed identity")
            inventory["records"].append(
                dict(
                    source=origin["source"],
                    source_sha256=file_digest(root / origin["source_file"]),
                    strategy=config.strategy_id.value,
                    version=config.strategy_version,
                    symbol=config.symbol.value,
                    status="migrated",
                    target=target.as_posix(),
                    config_sha256=digest,
                    evaluation_start=START,
                    evaluation_end_exclusive=END,
                    origin="Materialized audited legacy runtime experiment",
                )
            )
            added.append(digest)
            origin.update(status="materialized", target=target.as_posix())
        inventory["counts"] = dict(Counter(row["status"] for row in inventory["records"]))
        inventory["unique_configs"] = inventory["counts"]["migrated"]
        write_inventory(manifest_path, inventory)

    output.mkdir(parents=True, exist_ok=True)
    result = dict(
        before=len(existing),
        added=len(added),
        after=inventory["unique_configs"],
        groups={
            group: dict(Counter(row["status"] for row in records if row["group"] == group))
            for group in sorted({row["group"] for row in records})
        },
        missing_unique=len(missing),
        records=records,
    )
    evidence = root / "Reports/RSI_MACD_V5_BTC_Futures/comparison.csv"
    if evidence.is_file():
        with evidence.open(encoding="utf-8-sig", newline="") as stream:
            old_cases = [
                (
                    int(row["leverage"]),
                    int(row["stop_loss_pct"]),
                    None if not row["take_profit_pct"] else int(row["take_profit_pct"]),
                    row["reentry_lock"],
                )
                for row in csv.DictReader(stream)
            ]
        expected_cases = set(
            product(
                range(1, 6),
                range(2, 11),
                (None, *range(4, 21, 2)),
                ("none", "short_only", "long_only", "both"),
            )
        )
        if len(old_cases) != 1800 or set(old_cases) != expected_cases:
            raise ValueError("Historical V5 CSV does not match the declared runtime grid")
        result["historical_v5_csv"] = dict(
            path=evidence.relative_to(root).as_posix(),
            rows=len(old_cases),
            sha256=file_digest(evidence),
            full_grid_verified=True,
        )
    (output / "scope_audit.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materialize", choices=("none", "v5", "supported"), default="none")
    parser.add_argument("--output", type=Path, default=Path("outputs/schema3-validation/scope"))
    args = parser.parse_args()
    result = audit(Path.cwd(), args.output, materialize=args.materialize)
    print(json.dumps({key: value for key, value in result.items() if key != "records"}))
