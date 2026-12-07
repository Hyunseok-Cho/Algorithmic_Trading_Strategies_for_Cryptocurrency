"""Audit the committed research inventory without migration sources or external artifacts."""

import argparse
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

from cli.backtest import validate_strategy
from report_jobs.inventory import read_inventory
from report_jobs.protocol import END, START, research_scope_exclusion
from report_jobs.validation_state import config_digest
from settings import load_config, read_yaml

EXPECTED_COUNTS = {
    "rsi/v1": 16,
    "rsi/v2": 135,
    "rsi/v3": 135,
    "macd/v1": 6,
    "macd/v2": 54,
    "macd/v3": 54,
    "rsi_macd/v1": 6,
    "rsi_macd/v2": 54,
    "rsi_macd/v3": 54,
    "rsi_macd/v4": 15,
    "rsi_macd/v5": 15,
    "rsi_macd/v6": 15,
    "bollinger_mr/v1": 32,
    "bollinger_mr/v2": 16,
    "bollinger_mr/v3": 17,
    "bollinger_mr/v4": 360,
    "bollinger_mr/v5": 11,
    "bollinger_mr/v6": 5,
}


def audit(root: Path, output: Path) -> dict[str, Any]:
    inventory = read_inventory(root / "docs/migrations/backtest-config-map.json")
    items = [row for row in inventory["records"] if row["status"] == "migrated"]
    profile = read_yaml(root / "config/binance_taker.yaml")
    errors = []
    indexed = {row["target"] for row in items}
    actual = {
        path.relative_to(root).as_posix() for path in (root / "backtest_configs").rglob("*.yaml")
    }
    counts = dict(Counter(f"{row['strategy']}/{row['version']}" for row in items))
    if len(items) != inventory["unique_configs"] or len(
        {row["config_sha256"] for row in items}
    ) != len(items):
        errors.append("Inventory count or unique identity mismatch")
    if indexed != actual or len(indexed) != len(items):
        errors.append("Inventory paths differ from the committed YAML set")
    if counts != EXPECTED_COUNTS:
        errors.append("Research version counts differ from the approved protocol")
    for row in items:
        path = (root / row["target"]).resolve()
        if not path.is_relative_to((root / "backtest_configs").resolve()):
            errors.append(f"Configuration path outside backtest_configs: {row['target']}")
            continue
        try:
            config = load_config(path, defaults_path=None)
            validate_strategy(config)
            if config_digest(config) != row["config_sha256"]:
                raise ValueError("Configuration identity differs from inventory")
            if (config.strategy_id.value, config.strategy_version) != (
                row["strategy"],
                row["version"],
            ):
                raise ValueError("Strategy/version differs from inventory")
            if config.start_time.isoformat() != START.replace(
                "Z", "+00:00"
            ) or config.end_time.isoformat() != END.replace("Z", "+00:00"):
                raise ValueError("Evaluation window differs from protocol")
            if config.warmup_bars != profile["warmup_bars"] or config.slippage_bps != Decimal(
                str(profile["slippage_bps"])
            ):
                raise ValueError("Warmup/slippage differs from profile")
            if (
                config.fee_rate_open != Decimal(str(profile["fees"][config.market_type.value]))
                or config.fee_rate_close != config.fee_rate_open
            ):
                raise ValueError("Fees differ from profile")
            if config.market_type.value == "perpetual" and config.funding_mode.value != "strict":
                raise ValueError("Perpetual research requires strict funding")
            reason = research_scope_exclusion(config.model_dump(mode="json"))
            if reason:
                raise ValueError(reason)
        except (OSError, ValueError, KeyError) as error:
            errors.append(f"{row['target']}: {error}")
    result = dict(
        validation_kind="inventory_audit",
        validation_passed=not errors,
        expected=sum(EXPECTED_COUNTS.values()),
        indexed=len(items),
        files=len(actual),
        groups=counts,
        errors=errors,
    )
    output.mkdir(parents=True, exist_ok=True)
    (output / "scope_audit.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outputs/research-scope"))
    args = parser.parse_args()
    result = audit(Path.cwd(), args.output)
    print(json.dumps(result))
    if not result["validation_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
