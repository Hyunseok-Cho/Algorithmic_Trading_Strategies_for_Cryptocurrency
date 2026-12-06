"""Audit all completed bundles and summarize every numeric result by strategy/version."""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Any

from report_jobs.inventory import read_inventory
from report_jobs.result_details import details
from report_jobs.validation_state import (
    COMPARISON_SCHEMA,
    bound_report_errors,
    bundle_errors,
    latest_records,
    validation_fingerprint,
)
from reporting.service import _code_identity
from settings import load_config


def audit_bundle(directory: Path) -> list[str]:
    return bundle_errors(directory)


def audit_details(
    directory: str,
    summary: dict[str, Any],
    row: dict[str, Any],
    expected: dict[str, Any],
    root: str,
) -> tuple[list[str], dict[str, Any]]:
    path = Path(directory)
    errors = audit_bundle(path)
    if errors:
        return errors, {}
    errors.extend(bound_report_errors(path, row, expected, Path(root)))
    return errors, details(path, summary)


def _decimal(value: object) -> Decimal | None:
    if value is None or isinstance(value, (bool, dict, list, tuple)):
        return None
    try:
        number = Decimal(str(value))
    except ArithmeticError:
        return None
    return number if number.is_finite() else None


def summarize(root: Path, output: Path, *, partial: bool = False) -> dict[str, Any]:
    mapping_path = output / "execution_inventory.json"
    if not mapping_path.exists():
        mapping_path = root / "docs/migrations/backtest-config-map.json"
    mapping = read_inventory(mapping_path)
    snapshot_path = output / "data_snapshot.json"
    snapshot = (
        json.loads(snapshot_path.read_text(encoding="utf-8")) if snapshot_path.exists() else None
    )
    known_windows = {
        (item["symbol"], window["warmup_bars"]): window["data_sha256"]
        for item in (snapshot["data"] if snapshot else [])
        for window in item.get("windows", [])
    }
    records = latest_records(output / "runs.jsonl")
    validator_hash = validation_fingerprint(root)
    diagnostics_path = output / "bollinger_diagnostics.json"
    diagnostic_updates = (
        json.loads(diagnostics_path.read_text(encoding="utf-8"))
        if diagnostics_path.exists()
        else {}
    )
    diagnostics_verified = 0
    for key, update in diagnostic_updates.items():
        if (
            key in records
            and records[key].get("status") == update.get("status") == "completed"
            and all(
                records[key].get(field) == update.get(field)
                for field in (
                    "config",
                    "config_sha256",
                    "strategy",
                    "version",
                    "report_dir",
                    "data_sha256",
                    "source_yaml_sha256",
                    "new_source_sha256",
                )
            )
            and update.get("validation_sha256") == validator_hash
        ):
            records[key].update(
                {
                    field: update[field]
                    for field in (
                        "parity",
                        "strategy_diagnostics_verified",
                        "reference_sha256",
                        "validation_sha256",
                        "comparison_schema",
                    )
                    if field in update
                }
            )
            diagnostics_verified += 1
    diagnostics_verified = sum(
        bool(row.get("strategy_diagnostics_verified")) for row in records.values()
    )
    expected = mapping["unique_configs"]
    expected_keys = {
        item["config_sha256"] for item in mapping.get("records", []) if item["status"] == "migrated"
    }
    expected_items = {
        item["config_sha256"]: item
        for item in mapping.get("records", [])
        if item["status"] == "migrated"
    }
    if (
        expected <= 0
        or len(expected_items) != expected
        or sum(item["status"] == "migrated" for item in mapping.get("records", [])) != expected
    ):
        raise ValueError("Invalid execution inventory count or duplicate identities")
    complete = (
        set(records) == expected_keys
        and len(records) == expected
        and all(row["status"] == "completed" for row in records.values())
    )
    if not partial and not complete:
        raise ValueError(
            f"Batch incomplete: {len(records)}/{expected}; do not publish final analysis"
        )
    analysis = output / "analysis"
    analysis.mkdir(parents=True, exist_ok=True)
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    full_rows: list[dict[str, Any]] = []
    audits = []
    if not partial and not known_windows:
        audits.append({"errors": ["Approved data snapshot missing or empty"]})
    source_hash = _code_identity()[2]
    inspected: dict[str, tuple[list[str], dict[str, Any]]] = {}
    if not partial:
        completed_rows = [row for row in records.values() if row["status"] == "completed"]
        if len(completed_rows) < 8:
            inspected = {
                row["config_sha256"]: audit_details(
                    row["report_dir"],
                    row["summary"],
                    row,
                    expected_items[row["config_sha256"]],
                    str(root),
                )
                for row in completed_rows
            }
        else:
            with ProcessPoolExecutor(max_workers=4) as pool:
                futures = {
                    pool.submit(
                        audit_details,
                        row["report_dir"],
                        row["summary"],
                        row,
                        expected_items[row["config_sha256"]],
                        str(root),
                    ): row["config_sha256"]
                    for row in completed_rows
                }
                for number, future in enumerate(as_completed(futures), 1):
                    inspected[futures[future]] = future.result()
                    if number % 50 == 0 or number == len(completed_rows):
                        print(
                            json.dumps({"audit_done": number, "total": len(completed_rows)}),
                            flush=True,
                        )
    for row in records.values():
        if row["status"] != "completed":
            continue
        if not partial and (
            row.get("validation_sha256") != validator_hash
            or row.get("comparison_schema") != COMPARISON_SCHEMA
        ):
            audits.append(
                {
                    "config": row["config"],
                    "errors": [
                        "Comparison implementation changed or provenance missing; rerun validation"
                    ],
                }
            )
        if not partial and row.get("new_source_sha256") != source_hash:
            audits.append(
                {"config": row["config"], "errors": ["Run source differs from current source"]}
            )
        if (
            not partial
            and row["strategy"] == "bollinger_mr"
            and not row.get("strategy_diagnostics_verified")
        ):
            audits.append(
                {
                    "config": row["config"],
                    "errors": ["Bollinger diagnostic reference comparison missing"],
                }
            )
        if not partial:
            errors = inspected[row["config_sha256"]][0]
            if errors:
                audits.append({"config": row["config"], "errors": errors})
        if not partial:
            row["details"] = inspected[row["config_sha256"]][1]
            for key in (
                "invalid_fill_links",
                "fee_reconciliation",
                "daily_pnl_reconciliation",
                "daily_completed_reconciliation",
                "trade_pnl_reconciliation",
            ):
                value = row["details"].get(key)
                if value is not None and abs(Decimal(str(value))) > Decimal("1e-8"):
                    audits.append(
                        {"config": row["config"], "errors": [f"detail invariant: {key} = {value}"]}
                    )
        groups[(row["strategy"], row["version"])].append(row)
        applied_config = load_config(
            Path(row["report_dir"]) / "effective_config.yaml", defaults_path=None
        ).model_dump(mode="json")
        schedule_times = applied_config.pop("expected_funding_times", None)
        if schedule_times is not None:
            applied_config["expected_funding_times_count"] = len(schedule_times)
            applied_config["expected_funding_times_sha256"] = hashlib.sha256(
                json.dumps(schedule_times, separators=(",", ":")).encode()
            ).hexdigest()
        if not partial and known_windows:
            expected_hash = known_windows.get(
                (applied_config["symbol"], applied_config["warmup_bars"])
            )
            if expected_hash != row.get("data_sha256"):
                audits.append(
                    {
                        "config": row["config"],
                        "errors": ["Run data fingerprint differs from approved snapshot window"],
                    }
                )
        full_rows.append(
            {
                key: value
                for key, value in row.items()
                if key not in ("summary", "parity", "details")
            }
            | row["summary"]
            | {f"config.{key}": value for key, value in applied_config.items()}
            | {f"detail.{key}": value for key, value in row.get("details", {}).items()}
            | {"parity": row["parity"]["status"]}
        )
    fields = sorted({key for row in full_rows for key in row})
    with (analysis / "all_config_metrics.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in full_rows:
            writer.writerow(
                {
                    key: json.dumps(value, ensure_ascii=False, default=str)
                    if isinstance(value, (dict, list))
                    else value
                    for key, value in row.items()
                }
            )
    detailed = []
    versions = []
    text = [
        "# BTC configuration migration validation",
        "",
        f"Execution: {'COMPLETE' if complete else 'INCOMPLETE'}",
        f"Validation: {'NOT AUDITED' if partial else ('PASSED' if not audits and all(row.get('parity', {}).get('status') == 'matched' for row in records.values()) else 'FAILED')}",
        "",
        f"Evaluation: {mapping['evaluation_start']} <= time < {mapping['evaluation_end_exclusive']} (UTC).",
        "",
        "All common ledger, hourly equity, daily statistics and shared summary fields are compared on identical inputs. Hourly-versus-daily risk definitions and new-only metrics are classified separately.",
        "",
        "This is a parameter-grid audit, not an out-of-sample ranking. Groups mix market, direction, leverage, allocation, costs and protection settings; selecting the best row has selection bias.",
        "",
        "| Strategy | Version | Runs | Matched | Return min / median / max (%) | Best MDD (%) |",
        "|---|---|---:|---:|---|---:|",
    ]
    for (family, version), rows in sorted(groups.items()):
        summaries = [
            row["summary"]
            | {f"detail.{key}": value for key, value in row.get("details", {}).items()}
            for row in rows
        ]
        numeric_keys = sorted(
            {
                key
                for summary in summaries
                for key, value in summary.items()
                if (value is None or _decimal(value) is not None)
                and key not in ("max_drawdown_start", "max_drawdown_end")
            }
        )
        metrics = {}
        for key in numeric_keys:
            values = [
                value for summary in summaries if (value := _decimal(summary.get(key))) is not None
            ]
            item = {
                "strategy": family,
                "version": version,
                "metric": key,
                "defined": len(values),
                "null_or_not_numeric": len(rows) - len(values),
                "min": str(min(values)) if values else None,
                "median": str(median(values)) if values else None,
                "max": str(max(values)) if values else None,
            }
            detailed.append(item)
            metrics[key] = item
        best = max(rows, key=lambda row: Decimal(row["summary"]["total_return_pct"]))
        matched = sum(row["parity"]["status"] == "matched" for row in rows)
        entry = {
            "strategy": family,
            "version": version,
            "runs": len(rows),
            "matched": matched,
            "metrics": metrics,
            "best_return_config": best["config"],
            "best_return_summary": best["summary"],
            "best_return_report_dir": best["report_dir"],
            "market_direction_counts": dict(
                Counter(f"{row['market_type']}/{row['direction']}" for row in rows)
            ),
        }
        versions.append(entry)
        returns = metrics["total_return_pct"]
        text.append(
            f"| {family} | {version} | {len(rows)} | {matched} | {Decimal(returns['min']):.2f} / {Decimal(returns['median']):.2f} / {Decimal(returns['max']):.2f} | {Decimal(best['summary']['max_drawdown_pct']):.2f} |"
        )
    for entry in versions:
        s = entry["best_return_summary"]
        text.extend(
            [
                "",
                f"## {entry['strategy']} {entry['version']}",
                "",
                f"Runs: {entry['runs']}; matching references: {entry['matched']}. Market/direction mix: {entry['market_direction_counts']}.",
                "",
                f"Highest in-grid return: `{entry['best_return_config']}`.",
                "",
                f"Return {s['total_return_pct']}%; max drawdown {s['max_drawdown_pct']}%; Sharpe {s['sharpe_ratio']}; Sortino {s['sortino_ratio']}; volatility {s['volatility_annual_pct']}%; exposure {s['market_exposure_pct']}%; liquidations {s['liquidation_count']} ({s['liquidation_rate_pct']}%).",
                "",
                f"Trades {s['trade_count']}; win rate {s['win_rate_pct']}%; profit factor {s['profit_factor']}; expectancy {s['expectancy']} USDT; fees {s['total_fees']} USDT; funding {s['total_funding']} USDT; buy-and-hold excess {s['excess_return_pct']} percentage points.",
                "",
                "Every numeric summary element's min/median/max and defined/null counts are in `metrics_by_version.csv`; every configuration's complete summary, counters and report paths are in `all_config_metrics.csv`. Per-trade risk/R, fills and hourly/daily series are retained in each run's ten-file bundle.",
            ]
        )
    with (analysis / "metrics_by_version.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "strategy",
                "version",
                "metric",
                "defined",
                "null_or_not_numeric",
                "min",
                "median",
                "max",
            ],
        )
        writer.writeheader()
        writer.writerows(detailed)
    legacy_digest = hashlib.sha256()
    for directory in (
        "backend/src/trading_lab",
        "backend_dev/indicators",
        "backend_dev/strategies",
        "backend_dev/backtesting",
        "backend_dev/reporting",
    ):
        for path in sorted((root / directory).rglob("*.py")):
            legacy_digest.update(path.relative_to(root).as_posix().encode())
            legacy_digest.update(path.read_bytes())
    result = {
        "complete": complete,
        "analysis_mode": "partial" if partial else "full",
        "audit_completed": not partial and complete,
        "validation_passed": not partial
        and complete
        and not audits
        and all(row.get("parity", {}).get("status") == "matched" for row in records.values()),
        "expected": expected,
        "recorded": len(records),
        "completed": len(full_rows),
        "matched": sum(
            row.get("parity", {}).get("status") == "matched" for row in records.values()
        ),
        "failed": [row for row in records.values() if row["status"] != "completed"],
        "differences": [
            row for row in records.values() if row.get("parity", {}).get("status") == "different"
        ],
        "audit_errors": audits,
        "source_counts": mapping["counts"],
        "provenance": {
            "legacy_source_sha256": legacy_digest.hexdigest(),
            "new_source_sha256s": sorted(
                {row.get("new_source_sha256", "unknown") for row in records.values()}
            ),
            "data_snapshot": snapshot,
            "mapping_sha256": hashlib.sha256(mapping_path.read_bytes()).hexdigest(),
            "validation_sha256": validator_hash,
        },
        "bollinger_diagnostic_comparisons": diagnostics_verified,
        "versions": versions,
    }
    (analysis / "analysis.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8"
    )
    (analysis / "analysis.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outputs/migration-validation"))
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    result = summarize(Path.cwd(), args.output.resolve(), partial=args.partial)
    print(
        json.dumps(
            {key: value for key, value in result.items() if key != "versions"},
            ensure_ascii=False,
            default=str,
        )
    )
    if not args.partial and not result["validation_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
