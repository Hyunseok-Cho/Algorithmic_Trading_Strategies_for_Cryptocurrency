"""Resumable identical-input legacy/new runs and complete per-YAML report exports."""

import argparse
import atexit
import hashlib
import json
import time
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, text

from cli.backtest import environment_file
from data import load_backtest_data
from database.connection import DatabaseSettings, build_engine, session_factory
from database.repository import MarketDataRepository
from engine import run_backtest
from guardrails.models import BacktestConfig, Candle, FundingRate
from guardrails.reporting import SourceConfig
from report_jobs.inventory import read_inventory
from report_jobs.legacy_reference import compare, reference_run, save_reference
from report_jobs.validation_state import (
    COMPARISON_SCHEMA,
    config_digest,
    file_digest,
    latest_records,
    reusable_record,
    validation_fingerprint,
)
from reporting import ReportService, build_report
from reporting.service import _code_identity
from settings import load_config

_ENGINE: Engine | None = None
_CACHE: dict[str, tuple[tuple[Candle, ...], tuple[FundingRate, ...]]] = {}


def initialize() -> None:
    global _ENGINE
    _ENGINE = build_engine(DatabaseSettings())
    atexit.register(_ENGINE.dispose)


def inputs(config: BacktestConfig) -> tuple[tuple[Candle, ...], tuple[FundingRate, ...]]:
    if _ENGINE is None:
        initialize()
    assert _ENGINE is not None
    key = hashlib.sha256(
        config.model_dump_json(
            include={
                "symbol",
                "start_time",
                "end_time",
                "warmup_bars",
                "funding_mode",
                "expected_funding_times",
                "funding_schedule_source",
            }
        ).encode()
    ).hexdigest()
    if key not in _CACHE:
        with session_factory(_ENGINE)() as session, session.begin():
            session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            bars, rates = load_backtest_data(MarketDataRepository(session), config)
        _CACHE[key] = tuple(bars), tuple(rates)
    return _CACHE[key]


def execute(root_string: str, output_string: str, item: dict[str, Any]) -> dict[str, Any]:
    root, output = Path(root_string), Path(output_string)
    started = time.monotonic()
    base = {
        "config": item["target"],
        "config_sha256": item["config_sha256"],
        "strategy": item["strategy"],
        "version": item["version"],
    }
    try:
        path = root / item["target"]
        config = load_config(path, defaults_path=None)
        if config_digest(config) != item["config_sha256"]:
            raise ValueError("Configuration changed since inventory generation")
        if (
            item["strategy"] != config.strategy_id.value
            or item["version"] != config.strategy_version
        ):
            raise ValueError("Inventory strategy/version does not match the YAML")
        validator_hash = validation_fingerprint(root)
        bars, rates = inputs(config)
        result = run_backtest(config, bars, funding=rates)
        old = reference_run(root, config, bars, rates)
        report = build_report(
            result,
            requested_config=config,
            source_config=SourceConfig(
                yaml_name=path.name,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            ),
            candles=bars,
            funding=rates,
        )
        parity = compare(report, old)
        destination = ReportService(output / "runs").export(report)
        reference_path = output / "references" / (item["config_sha256"] + ".json.gz")
        save_reference(reference_path, old)
        return base | {
            "status": "completed",
            "comparison_schema": COMPARISON_SCHEMA,
            "validation_sha256": validator_hash,
            "reference_sha256": file_digest(reference_path),
            "new_source_sha256": report.source_sha256,
            "source_yaml_sha256": report.source_config.sha256,
            "seconds": round(time.monotonic() - started, 2),
            "data_sha256": result.data_sha256,
            "report_dir": str(destination),
            "reference_file": str(reference_path),
            "market_type": config.market_type.value,
            "direction": config.direction_mode.value,
            "leverage": config.leverage,
            "stop_loss_pct": str(config.stop_loss_pct),
            "take_profit_pct": str(config.take_profit_pct),
            "summary": report.summary.model_dump(mode="json"),
            "parity": parity,
            "strategy_diagnostics_verified": config.strategy_id.value == "bollinger_mr"
            and parity["status"] == "matched",
        }
    except Exception as error:
        return base | {
            "status": "failed",
            "error_type": type(error).__name__,
            "error": str(error)[:1500],
            "seconds": round(time.monotonic() - started, 2),
        }


def run(
    root: Path,
    output: Path,
    *,
    representatives: bool,
    workers: int,
    resume: bool,
    strategy: str | None = None,
    version: str | None = None,
) -> bool:
    manifest = read_inventory(root / "docs/migrations/backtest-config-map.json")
    items = [item for item in manifest["records"] if item["status"] == "migrated"]
    if len(items) != manifest["unique_configs"] or len(
        {item["config_sha256"] for item in items}
    ) != len(items):
        raise ValueError("Inventory count or unique configuration identity mismatch")
    items = [
        item
        for item in items
        if (strategy is None or item["strategy"] == strategy)
        and (version is None or item["version"] == version)
    ]
    if not items:
        raise ValueError("No configurations match the requested execution scope")
    if representatives:
        selected: dict[tuple[str, str], dict[str, Any]] = {}
        for item in items:
            selected.setdefault((item["strategy"], item["version"]), item)
        items = list(selected.values())
    output.mkdir(parents=True, exist_ok=True)
    selection = manifest | {
        "records": items,
        "unique_configs": len(items),
        "counts": {"migrated": len(items)},
    }
    selection_path = output / "execution_inventory.json"
    if resume and selection_path.exists():
        previous_selection = json.loads(selection_path.read_text(encoding="utf-8"))
        if {row["config_sha256"] for row in previous_selection["records"]} != {
            row["config_sha256"] for row in items
        }:
            raise ValueError("Execution scope changed; use a new output directory")
    selection_path.write_text(json.dumps(selection, indent=2) + "\n", encoding="utf-8")
    ledger = output / ("representatives.jsonl" if representatives else "runs.jsonl")
    previous: set[str] = set()
    current_source_hash = _code_identity()[2]
    validator_hash = validation_fingerprint(root)
    records = latest_records(ledger)
    if resume and ledger.exists():
        for item in items:
            record = records.get(item["config_sha256"])
            if record and reusable_record(root, record, item, current_source_hash, validator_hash):
                previous.add(item["config_sha256"])
    items = [item for item in items if item["config_sha256"] not in previous]
    print(
        json.dumps({"pending": len(items), "resumed": len(previous), "workers": workers}),
        flush=True,
    )
    if not items:
        return True
    passed = True
    with (
        environment_file(None, False),
        ProcessPoolExecutor(max_workers=workers, initializer=initialize) as pool,
        ledger.open("a", encoding="utf-8") as stream,
    ):
        futures = [pool.submit(execute, str(root), str(output), item) for item in items]
        for index, future in enumerate(as_completed(futures), 1):
            record = future.result()
            passed = (
                passed
                and record["status"] == "completed"
                and record.get("parity", {}).get("status") == "matched"
            )
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
            stream.flush()
            print(
                json.dumps(
                    {
                        "done": index,
                        "total": len(items),
                        "strategy": record["strategy"],
                        "version": record["version"],
                        "status": record["status"],
                        "parity": record.get("parity", {}).get("status"),
                        "seconds": record["seconds"],
                    }
                ),
                flush=True,
            )
    return passed


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--representatives", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--strategy", choices=("rsi", "macd", "rsi_macd", "bollinger_mr"))
    parser.add_argument("--version", choices=tuple(f"v{n}" for n in range(1, 7)))
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--output", type=Path, default=Path("outputs/migration-validation"))
    args = parser.parse_args(argv)
    if not 1 <= args.workers <= 8:
        parser.error("workers must be between 1 and 8")
    passed = run(
        Path.cwd(),
        args.output.resolve(),
        representatives=args.representatives,
        workers=args.workers,
        resume=args.resume,
        strategy=args.strategy,
        version=args.version,
    )
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
