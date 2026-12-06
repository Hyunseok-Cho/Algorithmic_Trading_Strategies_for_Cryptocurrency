"""Migrate in-scope BTC YAMLs without changing legacy sources; retain every source mapping."""

import argparse
import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

from cli.backtest import validate_strategy
from guardrails.errors import ConfigurationError
from guardrails.models import BacktestConfig
from report_jobs.inventory import read_inventory
from settings import effective_config, merge_settings, read_yaml
from strategies.base import ParameterizedStrategy

START = "2024-01-01T00:00:00Z"
END = "2026-11-01T00:00:00Z"


def normalized(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: normalized(item) for key, item in sorted(value.items())}
    if isinstance(value, (tuple, list)):
        return [normalized(item) for item in value]
    if isinstance(value, Decimal):
        text = format(value, "f")
        return text.rstrip("0").rstrip(".") if "." in text else text
    if isinstance(value, str):
        try:
            number = Decimal(value)
            if number.is_finite():
                return normalized(number)
        except ArithmeticError:
            pass
        return value
    return value


def migrate(root: Path, manifest_path: Path) -> dict[str, Any]:
    if manifest_path.exists():
        existing: dict[str, Any] = read_inventory(manifest_path)
        if existing.get("profile") == "binance-taker-funded":
            return existing
    sources: list[Path] = []
    for directory in ("backend/config", "backend_dev/config", "backtest_configs"):
        sources.extend(
            path
            for path in (root / directory).rglob("*.yaml")
            if not path.name.startswith("migrated_")
        )
    records: list[dict[str, Any]] = []
    canonical: dict[str, str] = {}
    for source in sorted(sources):
        relative = source.relative_to(root).as_posix()
        record: dict[str, Any] = {
            "source": relative,
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        }
        try:
            values = read_yaml(source)
            if source.is_relative_to(root / "backtest_configs"):
                values = merge_settings(read_yaml(root / "config/defaults.yaml"), values)
            record.update(
                strategy=values.get("strategy_id"),
                version=values.get("strategy_version", "v1"),
                symbol=values.get("symbol"),
                original_start=str(values.get("start_time")),
                original_end=str(values.get("end_time")),
            )
            if values.get("strategy_id") == "donchian":
                record.update(
                    status="excluded", reason="Donchian is outside approved research scope"
                )
            elif values.get("symbol") not in ("BTC/USDT", "BTC/USDT:USDT"):
                record.update(status="excluded", reason="Only BTC is in approved research scope")
            else:
                leverage = Decimal(str(values.get("leverage", 1)))
                if leverage != leverage.to_integral_value():
                    raise ValueError("Leverage is not an integer")
                values.update(leverage=int(leverage), start_time=START, end_time=END)
                config = BacktestConfig.model_validate(values)
                if (
                    config.market_type.value == "perpetual"
                    and config.funding_mode.value == "strict"
                    and (
                        config.expected_funding_times is None
                        or config.funding_schedule_source is None
                    )
                ):
                    raise ValueError(
                        "Strict funding has no audited schedule; cannot invent a funding policy"
                    )
                chosen = validate_strategy(config)
                if isinstance(chosen, ParameterizedStrategy):
                    config = BacktestConfig.model_validate(
                        config.model_dump()
                        | {"strategy_parameters": chosen.parameters.model_dump(mode="json")}
                    )
                identity = json.dumps(
                    normalized(config.model_dump(mode="json")),
                    sort_keys=True,
                    separators=(",", ":"),
                )
                key = hashlib.sha256(identity.encode()).hexdigest()
                if key not in canonical:
                    filename = f"migrated_{config.market_type.value}_{config.direction_mode.value}_{config.leverage}x_sl{config.stop_loss_pct or 'none'}_tp{config.take_profit_pct or 'none'}_{key[:12]}.yaml"
                    target = (
                        root
                        / "backtest_configs"
                        / config.strategy_id.value
                        / config.strategy_version
                        / filename
                    )
                    target.parent.mkdir(parents=True, exist_ok=True)
                    content = effective_config(config)
                    if target.exists() and target.read_text(encoding="utf-8") != content:
                        raise ValueError(
                            "Migration destination already contains different settings"
                        )
                    target.write_text(content, encoding="utf-8")
                    canonical[key] = target.relative_to(root).as_posix()
                    record["status"] = "migrated"
                else:
                    record["status"] = "duplicate"
                record.update(
                    target=canonical[key],
                    config_sha256=key,
                    evaluation_start=START,
                    evaluation_end_exclusive=END,
                )
        except (ArithmeticError, ConfigurationError, ValueError, OSError) as error:
            record.update(status="blocked", reason=str(error))
        records.append(record)
    payload = {
        "schema_version": 1,
        "evaluation_start": START,
        "evaluation_end_exclusive": END,
        "scope": "BTC spot/perpetual 1h, four implemented strategy families; no ETH/SOL/Donchian",
        "counts": dict(Counter(item["status"] for item in records)),
        "unique_configs": len(canonical),
        "records": records,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    payload = migrate(root, root / "docs/migrations/backtest-config-map.json")
    print(
        json.dumps(
            {key: value for key, value in payload.items() if key != "records"}, ensure_ascii=False
        )
    )


if __name__ == "__main__":
    main()
