"""Bind cached verdicts to their inputs, reports, and report-integrity implementation."""

import hashlib
import json
from pathlib import Path
from typing import Any

from guardrails.models import BacktestConfig
from guardrails.reporting import ReportManifest, ReportResult, ReportSummary
from report_jobs.protocol import normalized
from settings import load_config

AUDIT_SCHEMA = 4
VALIDATION_KIND = "report_integrity"


def validation_fingerprint(root: Path) -> str:
    digest = hashlib.sha256(f"report-integrity-schema:{AUDIT_SCHEMA}\n".encode())
    for path in sorted((root / "report_jobs").rglob("*.py")):
        digest.update(path.relative_to(root).as_posix().encode() + b"\n")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def config_digest(config: BacktestConfig) -> str:
    return hashlib.sha256(
        json.dumps(normalized(config.model_dump(mode="json")), sort_keys=True).encode()
    ).hexdigest()


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def latest_records(path: Path) -> dict[str, dict[str, Any]]:
    result = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            result[row["config_sha256"]] = row
    return result


def bundle_errors(directory: Path) -> list[str]:
    required = {
        "effective_config.yaml",
        "result.json",
        "summary.json",
        "trades.csv",
        "fills.csv",
        "equity_curve.csv",
        "daily_statistics.csv",
        "diagnostics.json",
        "report.xlsx",
    }
    if not (directory / "manifest.json").is_file():
        return ["manifest missing"]
    try:
        manifest = ReportManifest.model_validate_json((directory / "manifest.json").read_bytes())
        errors = [] if set(manifest.files) == required else ["expected exact nine payload files"]
        for name, metadata in manifest.files.items():
            if Path(name).name != name:
                errors.append("invalid manifest filename")
                continue
            path = directory / name
            if not path.is_file():
                errors.append(f"missing: {name}")
            elif path.stat().st_size != metadata.bytes or file_digest(path) != metadata.sha256:
                errors.append(f"checksum mismatch: {name}")
        return errors
    except (OSError, ValueError, TypeError, KeyError) as error:
        return [f"Invalid manifest: {error}"]


def bound_report_errors(
    directory: Path, row: dict[str, Any], expected: dict[str, Any], root: Path
) -> list[str]:
    """Use typed values so equivalent UTC spellings and Decimal strings compare equally."""
    try:
        report = ReportResult.model_validate_json((directory / "result.json").read_bytes())
        manifest = ReportManifest.model_validate_json((directory / "manifest.json").read_bytes())
        payload = json.loads((directory / "summary.json").read_bytes())
        run_id = payload.pop("run_id")
        policy = payload.pop("metric_policy")
        errors = []
        if (
            ReportSummary.model_validate(payload) != report.summary
            or ReportSummary.model_validate(row["summary"]) != report.summary
        ):
            errors.append("Report/ledger summary mismatch")
        if run_id != str(report.run_id) or policy != report.metric_policy:
            errors.append("Summary run identity or metric policy mismatch")
        if (
            manifest.run_id != report.run_id
            or manifest.source_sha256 != report.source_sha256
            or manifest.data_sha256 != report.data_sha256
            or manifest.source_config != report.source_config
        ):
            errors.append("Manifest/report identity mismatch")
        identities = dict(
            strategy=report.requested_config.strategy_id.value,
            version=report.requested_config.strategy_version,
            market_type=report.requested_config.market_type.value,
            direction=report.requested_config.direction_mode.value,
            leverage=report.requested_config.leverage,
            data_sha256=report.data_sha256,
            new_source_sha256=report.source_sha256,
            source_yaml_sha256=report.source_config.sha256,
            config_sha256=config_digest(report.requested_config),
        )
        for key, value in identities.items():
            if row.get(key) != value or (key in expected and expected[key] != value):
                errors.append(f"Report/ledger/inventory identity mismatch: {key}")
        if row.get("config") != expected["target"]:
            errors.append("Ledger/inventory configuration path mismatch")
        if (
            config_digest(load_config(root / expected["target"], defaults_path=None))
            != expected["config_sha256"]
        ):
            errors.append("Configuration changed since inventory generation")
        if report.source_config.yaml_name != Path(expected["target"]).name:
            errors.append("Source YAML name/report mismatch")
        if load_config(directory / "effective_config.yaml", defaults_path=None) != report.config:
            errors.append("Effective configuration/report mismatch")
        diagnostics = json.loads((directory / "diagnostics.json").read_bytes())
        if (
            type(report.data_quality).model_validate(diagnostics["data"]) != report.data_quality
            or type(report.strategy_diagnostics).model_validate(diagnostics["strategy"])
            != report.strategy_diagnostics
            or diagnostics["strategy_counters"] != report.summary.strategy_counters
            or tuple(diagnostics["assumptions"]) != report.assumptions
            or tuple(diagnostics["warnings"]) != report.warnings
        ):
            errors.append("Diagnostics/report mismatch")
        if file_digest(root / expected["target"]) != report.source_config.sha256:
            errors.append("Source YAML bytes changed since execution")
        return errors
    except (OSError, ValueError, TypeError, KeyError) as error:
        return [f"Invalid report binding: {error}"]


def reusable_record(
    root: Path, row: dict[str, Any], item: dict[str, Any], source_hash: str, validator_hash: str
) -> bool:
    try:
        return bool(
            row.get("status") == "completed"
            and row.get("validation_kind") == VALIDATION_KIND
            and row.get("audit_schema") == AUDIT_SCHEMA
            and row.get("new_source_sha256") == source_hash
            and row.get("validation_sha256") == validator_hash
            and row.get("config") == item["target"]
            and file_digest(root / item["target"]) == row.get("source_yaml_sha256")
            and config_digest(load_config(root / item["target"], defaults_path=None))
            == item["config_sha256"]
            and Path(row["report_dir"]).is_dir()
            and not bundle_errors(Path(row["report_dir"]))
            and not bound_report_errors(Path(row["report_dir"]), row, item, root)
        )
    except (OSError, ValueError, TypeError, KeyError):
        return False
