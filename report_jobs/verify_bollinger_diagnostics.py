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
    parity = compare(result, reference)
    save_reference(Path(row["reference_file"]), reference)
    return row | {"parity": parity, "strategy_diagnostics_verified": True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outputs/migration-validation"))
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    root = Path.cwd()
    ledger = args.output / "runs.jsonl"
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    selected = {
        row["config_sha256"]: row
        for row in rows
        if row["status"] == "completed" and row["strategy"] == "bollinger_mr"
    }
    update_path = args.output / "bollinger_diagnostics.json"
    updates = json.loads(update_path.read_text(encoding="utf-8")) if update_path.exists() else {}
    selected = {key: row for key, row in selected.items() if key not in updates}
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


if __name__ == "__main__":
    main()
