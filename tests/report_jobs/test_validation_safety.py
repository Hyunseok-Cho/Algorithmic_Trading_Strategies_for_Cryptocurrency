"""Negative contracts for authoritative audits, publication, retries and provenance."""

import json
import sys
from concurrent.futures import Future
from pathlib import Path
from typing import Any

import pytest

from report_jobs import analyze_validation, validate_backtests
from report_jobs.inventory import read_inventory
from report_jobs.standardize_configs import standardize
from report_jobs.summarize_taker import summarize as publish
from report_jobs.validation_state import (
    AUDIT_SCHEMA,
    VALIDATION_KIND,
    reusable_record,
    validation_fingerprint,
)
from reporting.service import _code_identity
from settings import effective_config, load_config
from tests.fixtures.validation import validation_case

ROOT = Path(__file__).resolve().parents[2]


def write_row(output: Path, row: dict[str, Any]) -> None:
    (output / "runs.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")


def test_partial_analysis_cannot_publish_corrupt_complete_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, output, folder, _ = validation_case(tmp_path)
    (folder / "summary.json").write_text("{}")
    result = analyze_validation.summarize(root, output, partial=True)
    assert result["complete"] and not result["validation_passed"] and not result["audit_completed"]
    monkeypatch.chdir(root)
    with pytest.raises(ValueError, match="unvalidated"):
        publish(output)


@pytest.mark.parametrize("field,value", [("return", "999"), ("strategy", "rsi"), ("data", "wrong")])
def test_full_analysis_rejects_ledger_misidentification(
    tmp_path: Path, field: str, value: str
) -> None:
    root, output, _, row = validation_case(tmp_path)
    if field == "return":
        row["summary"]["total_return_pct"] = value
    elif field == "strategy":
        row["strategy"] = value
    else:
        row["data_sha256"] = value
    write_row(output, row)
    result = analyze_validation.summarize(root, output)
    assert not result["validation_passed"] and result["audit_errors"]


def test_valid_full_analysis_can_publish(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root, output, _, _ = validation_case(tmp_path)
    result = analyze_validation.summarize(root, output)
    assert result["validation_passed"]
    monkeypatch.chdir(root)
    publish(output)
    assert (output / "analysis/README.md").is_file()


def test_publication_rejects_changed_production_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from report_jobs import summarize_taker

    root, output, _, _ = validation_case(tmp_path)
    assert analyze_validation.summarize(root, output)["validation_passed"]
    monkeypatch.chdir(root)
    monkeypatch.setattr(summarize_taker, "_code_identity", lambda: (None, False, "changed"))
    with pytest.raises(ValueError, match="stale"):
        publish(output)


@pytest.mark.parametrize("passed", [True, False])
def test_analysis_cli_exit_code(monkeypatch: pytest.MonkeyPatch, passed: bool) -> None:
    monkeypatch.setattr(sys, "argv", ["analyze_validation"])
    monkeypatch.setattr(
        analyze_validation, "summarize", lambda *a, **k: {"validation_passed": passed}
    )
    if passed:
        analyze_validation.main()
    else:
        with pytest.raises(SystemExit) as error:
            analyze_validation.main()
        assert error.value.code == 1


@pytest.mark.parametrize("passed", [True, False])
def test_batch_cli_exit_code(monkeypatch: pytest.MonkeyPatch, passed: bool) -> None:
    monkeypatch.setattr(validate_backtests, "run", lambda *a, **k: passed)
    if passed:
        validate_backtests.main([])
    else:
        with pytest.raises(SystemExit) as error:
            validate_backtests.main([])
        assert error.value.code == 1


@pytest.mark.parametrize(
    "status,kind,passed",
    [
        ("completed", "report_integrity", True),
        ("failed", "report_integrity", False),
        ("completed", "wrong_method", False),
    ],
)
@pytest.mark.parametrize("representatives", [False, True])
def test_resume_retries_latest_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    status: str,
    kind: str,
    passed: bool,
    representatives: bool,
) -> None:
    root, output, _, row = validation_case(tmp_path)
    failed = row | {"status": "failed", "error": "last attempt failed"}
    (output / "runs.jsonl").write_text(json.dumps(row) + "\n" + json.dumps(failed) + "\n")
    submissions = []

    class Pool:
        def __init__(self, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> "Pool":
            return self

        def __exit__(self, *args: Any) -> None:
            pass

        def submit(self, fn: Any, *args: Any) -> Future[dict[str, Any]]:
            submissions.append(args)
            future: Future[dict[str, Any]] = Future()
            future.set_result(row | {"seconds": 0, "status": status, "validation_kind": kind})
            return future

    monkeypatch.setattr(validate_backtests, "ProcessPoolExecutor", Pool)
    assert (
        validate_backtests.run(
            root, output, representatives=representatives, workers=1, resume=True
        )
        is passed
    )
    assert len(submissions) == 1
    assert (output / "runs.jsonl").is_file()
    assert not (output / "representatives.jsonl").exists()


@pytest.mark.parametrize(
    "relative", ["report_jobs/protocol.py", "report_jobs/validate_backtests.py"]
)
def test_report_audit_changes_invalidate_cache(tmp_path: Path, relative: str) -> None:
    root, output, _, row = validation_case(tmp_path)
    item = read_inventory(output / "execution_inventory.json")["records"][0]
    before = validation_fingerprint(root)
    assert reusable_record(root, row, item, _code_identity()[2], before)
    changed = root / relative
    changed.parent.mkdir(parents=True, exist_ok=True)
    changed.write_text("# Changed audit implementation\n")
    after = validation_fingerprint(root)
    assert before != after
    assert not reusable_record(root, row, item, _code_identity()[2], after)
    result = analyze_validation.summarize(root, output)
    assert not result["validation_passed"]


def test_new_yaml_is_enrolled_during_standardization(tmp_path: Path) -> None:
    root, _, _, row = validation_case(tmp_path)
    (root / "config/funding").mkdir(parents=True)
    for relative in (
        "config/funding/btcusdt_2024_2026.json",
        "config/binance_taker.yaml",
        "config/defaults.yaml",
    ):
        (root / relative).write_bytes((ROOT / relative).read_bytes())
    source = root / row["config"]
    original = load_config(source, defaults_path=None)
    original = type(original).model_validate(
        original.model_dump() | {"stop_loss_pct": None, "take_profit_pct": None}
    )
    source.write_text(effective_config(original))
    changed = type(original).model_validate(
        original.model_dump() | {"strategy_parameters": {"fast": 11}}
    )
    source.with_name("new.yaml").write_text(effective_config(changed))
    result = standardize(root)
    assert result["unique_configs"] == result["counts"]["migrated"] == 2
    assert len({entry["target"] for entry in result["records"]}) == 2
    assert standardize(root) == result
    # Recreating a cleaned-up input filename must not duplicate provenance records.
    recreated = source.with_name("new.yaml")
    recreated.write_text(effective_config(changed))
    repeated = standardize(root)
    names = [entry.get("source") for entry in repeated["records"] if entry.get("source")]
    assert len(names) == len(set(names))
    assert repeated["unique_configs"] == repeated["counts"]["migrated"] == 2


def test_missing_snapshot_fails_authoritative_audit(tmp_path: Path) -> None:
    root, output, _, _ = validation_case(tmp_path)
    (output / "data_snapshot.json").unlink()
    assert not analyze_validation.summarize(root, output)["validation_passed"]


@pytest.mark.parametrize("mutation", ["file", "ledger"])
def test_corrupt_cached_result_is_not_reused(tmp_path: Path, mutation: str) -> None:
    root, output, folder, row = validation_case(tmp_path)
    item = read_inventory(output / "execution_inventory.json")["records"][0]
    if mutation == "file":
        (folder / "summary.json").write_text("{}")
    else:
        row["summary"]["total_return_pct"] = "999"
    assert not reusable_record(root, row, item, _code_identity()[2], validation_fingerprint(root))


def test_execute_exports_a_bound_production_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from report_jobs.validation_state import bound_report_errors, config_digest
    from tests.fixtures.engine import candles
    from tests.fixtures.strategies import strategy_config

    prices = [100, 100, 100, 100, 90, 90, 110, 110, 90, 90, 110, 110]
    config = strategy_config("macd", "v1", len(prices))
    source = tmp_path / "sample.yaml"
    source.write_text(effective_config(config))
    item = dict(
        target=str(source), config_sha256=config_digest(config), strategy="macd", version="v1"
    )
    monkeypatch.setattr(validate_backtests, "inputs", lambda _: (tuple(candles(prices)), ()))
    row = validate_backtests.execute(str(ROOT), str(tmp_path / "runs"), item)
    assert row["status"] == "completed" and row["validation_kind"] == VALIDATION_KIND
    assert row["audit_schema"] == AUDIT_SCHEMA and "parity" not in row
    assert not bound_report_errors(Path(row["report_dir"]), row, item, ROOT)


def test_execute_rejects_mislabelled_inventory_before_data_loading(tmp_path: Path) -> None:
    root, output, _, row = validation_case(tmp_path)
    item = read_inventory(output / "execution_inventory.json")["records"][0]
    item["strategy"] = "rsi"
    result = validate_backtests.execute(str(root), str(output), item)
    assert result["status"] == "failed" and "strategy/version" in result["error"]


def test_schema3_parity_is_not_promoted_to_current_integrity(tmp_path: Path) -> None:
    root, output, _, row = validation_case(tmp_path)
    analyze_validation.summarize(root, output)
    analysis_path = output / "analysis/analysis.json"
    before = analysis_path.read_bytes()
    item = read_inventory(output / "execution_inventory.json")["records"][0]
    row.pop("audit_schema")
    row.pop("validation_kind")
    row.update(comparison_schema=3, parity={"status": "matched"})
    write_row(output, row)
    assert not reusable_record(root, row, item, _code_identity()[2], validation_fingerprint(root))
    with pytest.raises(ValueError, match="Historical/different"):
        analyze_validation.summarize(root, output)
    assert analysis_path.read_bytes() == before


def test_rehashed_diagnostics_still_require_typed_binding(tmp_path: Path) -> None:
    from report_jobs.validation_state import bundle_errors, file_digest

    root, output, folder, _ = validation_case(tmp_path)
    diagnostics = folder / "diagnostics.json"
    payload = json.loads(diagnostics.read_text())
    payload["strategy_counters"] = {"unexpected": 1}
    diagnostics.write_text(json.dumps(payload))
    manifest_path = folder / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"]["diagnostics.json"].update(
        bytes=diagnostics.stat().st_size, sha256=file_digest(diagnostics)
    )
    manifest_path.write_text(json.dumps(manifest))
    assert not bundle_errors(folder)
    result = analyze_validation.summarize(root, output)
    assert not result["validation_passed"]
    assert "Diagnostics/report mismatch" in str(result["audit_errors"])


def test_source_yaml_bytes_are_bound_even_when_semantics_unchanged(tmp_path: Path) -> None:
    root, output, _, row = validation_case(tmp_path)
    path = root / row["config"]
    path.write_text(path.read_text() + "\n# Changed source bytes\n")
    result = analyze_validation.summarize(root, output)
    assert not result["validation_passed"]
    assert "Source YAML bytes changed" in str(result["audit_errors"])


def test_historical_output_directory_is_not_overwritten(tmp_path: Path) -> None:
    root, output, _, _ = validation_case(tmp_path)
    path = output / "execution_inventory.json"
    selection = json.loads(path.read_text())
    selection.pop("audit_schema")
    path.write_text(json.dumps(selection))
    before = path.read_bytes()
    ledger_before = (output / "runs.jsonl").read_bytes()
    with pytest.raises(ValueError, match="different validation schema"):
        validate_backtests.run(root, output, representatives=False, workers=1, resume=True)
    with pytest.raises(ValueError, match="Historical/different"):
        analyze_validation.summarize(root, output)
    assert path.read_bytes() == before
    assert (output / "runs.jsonl").read_bytes() == ledger_before
