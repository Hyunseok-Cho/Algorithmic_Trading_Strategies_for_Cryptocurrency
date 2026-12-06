"""Extend completed Bollinger comparisons to every exported legacy strategy diagnostic."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from cli.backtest import environment_file
from data.fingerprint import fingerprint
from guardrails.reporting import ReportResult
from report_jobs.legacy_reference import compare, reference_run, save_reference
from report_jobs.validate_backtests import initialize, inputs
from report_jobs.validation_state import (
    COMPARISON_SCHEMA,
    config_digest,
    file_digest,
    latest_records,
    reusable_record,
    validation_fingerprint,
)
from reporting.service import _code_identity
from settings import load_config


def verify(root_string: str, row: dict[str, Any]) -> dict[str, Any]:
    root = Path(root_string)
    config = load_config(root / row["config"], defaults_path=None)
    bars, rates = inputs(config)
    if fingerprint(bars, rates) != row["data_sha256"]:
        raise ValueError("Data changed since original run; do not compare a different dataset")
    reference = reference_run(root, config, bars, rates)
    result = ReportResult.model_validate_json(
        (Path(row["report_dir"]) / "result.json").read_text(encoding="utf-8")
    )
    if (
        config_digest(config) != row["config_sha256"]
        or result.requested_config != config
        or result.source_sha256 != _code_identity()[2]
    ):
        raise ValueError("Original result no longer matches the current configuration/source")
    parity = compare(result, reference)
    save_reference(Path(row["reference_file"]), reference)
    return row | {
        "parity": parity,
        "strategy_diagnostics_verified": parity["status"] == "matched",
        "validation_sha256": validation_fingerprint(root),
        "comparison_schema": COMPARISON_SCHEMA,
        "reference_sha256": file_digest(Path(row["reference_file"])),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outputs/migration-validation"))
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    root = Path.cwd()
    ledger = args.output / "runs.jsonl"
    rows = latest_records(ledger).values()
    selected = {
        row["config_sha256"]: row
        for row in rows
        if row["status"] == "completed" and row["strategy"] == "bollinger_mr"
    }
    update_path = args.output / "bollinger_diagnostics.json"
    updates = json.loads(update_path.read_text(encoding="utf-8")) if update_path.exists() else {}
    source_hash, validator_hash = _code_identity()[2], validation_fingerprint(root)
    selected = {
        key: row
        for key, row in selected.items()
        if key not in updates
        or updates[key].get("report_dir") != row.get("report_dir")
        or not reusable_record(
            root,
            updates[key],
            {"target": row["config"], "config_sha256": key},
            source_hash,
            validator_hash,
        )
    }
    with (
        environment_file(None, False),
        ProcessPoolExecutor(max_workers=args.workers, initializer=initialize) as pool,
    ):
        futures = [pool.submit(verify, str(root), row) for row in selected.values()]
        for number, future in enumerate(as_completed(futures), 1):
            row = future.result()
            updates[row["config_sha256"]] = row
            print(
                json.dumps(
                    {
                        "diagnostics_done": number,
                        "total": len(selected),
                        "version": row["version"],
                        "parity": row["parity"]["status"],
                    }
                ),
                flush=True,
            )
    # Separate completion file is merged only after the parent batch finishes writing.
    (args.output / "bollinger_diagnostics.json").write_text(
        json.dumps(updates, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if any(row.get("parity", {}).get("status") != "matched" for row in updates.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
