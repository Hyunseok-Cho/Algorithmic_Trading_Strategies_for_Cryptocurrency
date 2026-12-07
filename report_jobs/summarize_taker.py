"""Write small per-version review tables without committing reproducible outputs."""

import argparse
import csv
import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from report_jobs.validation_state import AUDIT_SCHEMA, VALIDATION_KIND, validation_fingerprint
from reporting.service import _code_identity


def flatten(value: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    result = {}
    for key, item in value.items():
        name = f"{prefix}.{key}" if prefix else key
        if isinstance(item, dict):
            result.update(flatten(item, name))
        else:
            result[name] = item
    return result


def display(value: Any) -> str:
    if value is None or value == "":
        return "N/A"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False).replace("|", "\\|")
    try:
        number = Decimal(str(value))
        if number.is_finite():
            return f"{number:.4f}".rstrip("0").rstrip(".")
    except InvalidOperation:
        pass
    return str(value).replace("|", "\\|").replace("\n", " ")


def summarize(output: Path) -> None:
    analysis = output / "analysis"
    result = json.loads((analysis / "analysis.json").read_text(encoding="utf-8"))
    if (
        result.get("audit_schema") != AUDIT_SCHEMA
        or result.get("validation_kind") != VALIDATION_KIND
        or not result["validation_passed"]
        or result.get("analysis_mode") != "full"
        or result.get("audit_completed") is not True
        or result.get("provenance", {}).get("new_source_sha256s") != [_code_identity()[2]]
        or result.get("provenance", {}).get("validation_sha256")
        != validation_fingerprint(Path.cwd())
    ):
        raise ValueError("Refuse to publish an unvalidated or stale experiment")
    with (analysis / "all_config_metrics.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    groups: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        groups[(row["strategy"], row["version"])].append(row)
    versions = []
    overview = [
        "# BTC market-taker results",
        "",
        f"Validation: schema {AUDIT_SCHEMA}, {VALIDATION_KIND}; no reference engine is executed.",
        "",
        "2024-01-01 inclusive to 2026-11-01 exclusive (UTC); 100-hour warmup.",
        "Spot fee 0.1%, perpetual fee 0.05% per fill; 5 bps modeled slippage; actual perpetual funding.",
        "Funding is signed cash flow: positive means received, negative means paid.",
        "These are in-sample grid maxima; market, leverage and sizing differ between rows.",
        "",
        "| Strategy | Version | Configs | Return min / median / max (%) | Best MDD (%) | Full tables |",
        "|---|---|---:|---|---:|---|",
    ]
    for version in result["versions"]:
        family, name = version["strategy"], version["version"]
        selected = groups[(family, name)]
        best = next(row for row in selected if row["config"] == version["best_return_config"])
        path = analysis / "strategies" / family / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        parameters: dict[str, set[str]] = defaultdict(set)
        for row in selected:
            values = {
                key.removeprefix("config."): value
                for key, value in row.items()
                if key
                in (
                    "config.market_type",
                    "config.direction_mode",
                    "config.leverage",
                    "config.stop_loss_pct",
                    "config.take_profit_pct",
                    "config.allocation_pct",
                )
            }
            values.update(flatten(json.loads(row["config.strategy_parameters"]), "parameters"))
            for key, item in values.items():
                parameters[key].add(str(item) if item is not None else "None")
        lines = [
            f"# {family} {name}",
            "",
            f"Configurations: {len(selected)}.",
            "",
            "## Parameter values (discrete sets, not all Cartesian combinations)",
            "",
            "| Parameter | Values |",
            "|---|---|",
        ]
        lines.extend(
            f"| {key} | {', '.join(sorted(values))} |" for key, values in sorted(parameters.items())
        )
        lines.extend(
            [
                "",
                "## Highest-return configuration: every summary and table statistic",
                "",
                f"Config: `{best['config']}`.",
                "",
                f"Report bundle: `{best['report_dir']}`.",
                "",
                "N/A denotes an undefined metric; reasons are retained below and in summary.json.",
                "",
                "| Element | Value |",
                "|---|---|",
            ]
        )
        all_metrics = {
            key: value
            for key, value in best.items()
            if not key.startswith("config.") and key not in ("report_dir", "config")
        }
        lines.extend(f"| {key} | {display(value)} |" for key, value in sorted(all_metrics.items()))
        lines.extend(
            [
                "",
                "## Every numeric metric across this version",
                "",
                "| Metric | Defined | N/A | Min | Median | Max |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for key, metric in sorted(version["metrics"].items()):
            lines.append(
                f"| {key} | {metric['defined']} | {metric['null_or_not_numeric']} | "
                f"{display(metric['min'])} | {display(metric['median'])} | {display(metric['max'])} |"
            )
        lines.extend(
            [
                "",
                "## All configurations",
                "",
                "The adjacent CSV contains every configuration and every exported metric without rounding.",
                "",
                "| Config | Return (%) | MDD (%) | Trades | Fees (USDT) | Funding (USDT) |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for row in sorted(selected, key=lambda row: Decimal(row["total_return_pct"]), reverse=True):
            lines.append(
                f"| {Path(row['config']).name} | {display(row['total_return_pct'])} | "
                f"{display(row['max_drawdown_pct'])} | {row['trade_count']} | "
                f"{display(row['total_fees'])} | {display(row['total_funding'])} |"
            )
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with path.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(selected[0]))
            writer.writeheader()
            writer.writerows(selected)
        span = version["metrics"]["total_return_pct"]
        overview.append(
            f"| {family} | {name} | {len(selected)} | {display(span['min'])} / "
            f"{display(span['median'])} / {display(span['max'])} | "
            f"{display(best['max_drawdown_pct'])} | [All elements](strategies/{family}/{name}.md) |"
        )
        versions.append(
            dict(
                strategy=family,
                version=name,
                parameters={key: sorted(value) for key, value in parameters.items()},
                best=best,
            )
        )
    overview.extend(
        [
            "",
            f"All {len(rows)} configurations and every result field: `all_config_metrics.csv`.",
            "Per-version numeric distributions: `metrics_by_version.csv`.",
            "Per-run result.json, summary.json, trades.csv, fills.csv, equity_curve.csv, daily_statistics.csv,",
            "diagnostics.json, effective_config.yaml, report.xlsx and manifest.json remain in the report directories.",
            "See the repository validation protocol for execution and liquidation approximation limits.",
        ]
    )
    (analysis / "README.md").write_text("\n".join(overview) + "\n", encoding="utf-8")
    (analysis / "version_results.json").write_text(
        json.dumps(versions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outputs/research-validation"))
    summarize(parser.parse_args().output)
