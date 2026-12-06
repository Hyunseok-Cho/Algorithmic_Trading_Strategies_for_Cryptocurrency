"""Configuration scope, semantic deduplication and exact legacy parity checks."""

import json
from decimal import Decimal
from pathlib import Path

from data.validation import HOUR
from engine import run_backtest
from report_jobs.inventory import read_inventory
from report_jobs.legacy_reference import compare, reference_run
from report_jobs.migrate_configs import END, START, migrate, normalized
from settings import effective_config, load_config
from tests.fixtures.engine import candles, config
from tests.fixtures.market_data import START as DATA_START

ROOT = Path(__file__).resolve().parents[2]


def test_scope_mapping_and_semantic_deduplication(tmp_path: Path) -> None:
    source = tmp_path / "backend/config"
    source.mkdir(parents=True)
    request = config(6, strategy_id="rsi", strategy_parameters={"period": 2}, warmup_bars=2)
    text = effective_config(request)
    (source / "one.yaml").write_text(text)
    (source / "duplicate.yaml").write_text(text.replace("leverage: 1", 'leverage: "1"'))
    (source / "eth.yaml").write_text(text.replace("BTC/USDT", "ETH/USDT"))
    (source / "donchian.yaml").write_text(text.replace("strategy_id: rsi", "strategy_id: donchian"))
    payload = migrate(tmp_path, tmp_path / "mapping.json")
    assert payload["counts"] == {"duplicate": 1, "excluded": 2, "migrated": 1}
    target = next(item["target"] for item in payload["records"] if item["status"] == "migrated")
    migrated = load_config(tmp_path / target, defaults_path=None)
    assert migrated.start_time.isoformat() == START.replace("Z", "+00:00")
    assert migrated.end_time.isoformat() == END.replace("Z", "+00:00")
    assert (source / "one.yaml").read_text() == text
    assert migrate(tmp_path, tmp_path / "mapping.json")["counts"] == payload["counts"]


def test_normalization_preserves_decimal_precision() -> None:
    assert normalized(Decimal("1.000")) == normalized("1") == "1"
    assert (
        normalized(Decimal("1.234567890123456789012345678901234567890"))
        == "1.23456789012345678901234567890123456789"
    )
    assert normalized("BTC/USDT") == "BTC/USDT"


def test_taker_standardization_deduplicates_cost_variants_and_is_repeatable(tmp_path: Path) -> None:
    from report_jobs.standardize_configs import standardize

    directory = tmp_path / "backtest_configs/rsi/v1"
    directory.mkdir(parents=True)
    (tmp_path / "config/funding").mkdir(parents=True)
    (tmp_path / "config/defaults.yaml").write_text("exchange: binance\n")
    (tmp_path / "config/binance_taker.yaml").write_text(
        "fees: {spot: '0.001', perpetual: '0.0005'}\nwarmup_bars: 100\nslippage_bps: '5'\n"
    )
    (tmp_path / "config/funding/btcusdt_2024_2026.json").write_text("{}")
    request = config(6, strategy_id="rsi", strategy_parameters={"period": 2}, warmup_bars=2)
    records = []
    for index, fee in enumerate(("0.001", "0.0005")):
        target = directory / f"sample{index}.yaml"
        changed = type(request).model_validate(request.model_dump() | {"fee_rate_open": fee})
        target.write_text(effective_config(changed))
        records.append(
            dict(
                source=f"legacy{index}.yaml",
                target=target.relative_to(tmp_path).as_posix(),
                status="migrated",
            )
        )
    (tmp_path / "docs/migrations").mkdir(parents=True)
    manifest = tmp_path / "docs/migrations/backtest-config-map.json"
    manifest.write_text(json.dumps({"records": records}))
    result = standardize(tmp_path)
    assert result["unique_configs"] == 1
    assert result["counts"] == {"migrated": 1, "duplicate": 1}
    before = manifest.read_bytes()
    assert standardize(tmp_path) == result
    assert manifest.read_bytes() == before


def test_committed_manifest_is_complete_and_executable() -> None:
    manifest = read_inventory(ROOT / "docs/migrations/backtest-config-map.json")
    sources = [item["source"] for item in manifest["records"]]
    assert len(sources) == len(set(sources))
    assert manifest["unique_configs"] == sum(
        item["status"] == "migrated" for item in manifest["records"]
    )
    for row in manifest["records"]:
        if row["status"] in ("migrated", "duplicate"):
            request = load_config(ROOT / row["target"], defaults_path=None)
            assert request.symbol.value in ("BTC/USDT", "BTC/USDT:USDT")
            assert request.strategy_id.value != "donchian"
            assert request.start_time.isoformat() == START.replace("Z", "+00:00")
            assert request.end_time.isoformat() == END.replace("Z", "+00:00")
            assert request.warmup_bars == 100
            assert not Path(row["target"]).name.startswith("migrated_")
            fee = Decimal("0.001") if request.market_type.value == "spot" else Decimal("0.0005")
            assert request.fee_rate_open == request.fee_rate_close == fee
            if request.market_type.value == "perpetual":
                assert request.funding_mode.value == "strict"
                assert (
                    request.expected_funding_times and len(request.expected_funding_times) == 3105
                )
        else:
            assert row["reason"]


def test_reference_bridge_uses_same_bars_and_detects_changes() -> None:
    request = config(
        6,
        strategy_id="rsi",
        strategy_parameters={"period": 2},
        start_time=DATA_START + 2 * HOUR,
        warmup_bars=2,
    )
    bars = tuple(candles([100, 90, 80, 90, 100, 110]))
    current = run_backtest(request, bars)
    legacy = reference_run(ROOT, request, bars, ())
    assert compare(current, legacy)["status"] == "matched"
    legacy["trades"][0]["exit_reason"] = "different"
    mismatch = compare(current, legacy)
    assert mismatch["status"] == "different"
    assert mismatch["first_differences"][0]["field"] == "exit_reason"


def test_audit_rejects_modified_output(tmp_path: Path) -> None:
    from report_jobs.analyze_validation import audit_bundle
    from reporting import ReportService
    from tests.reporting.test_reporting import example

    folder = ReportService(tmp_path).export(example())
    assert audit_bundle(folder) == []
    (folder / "summary.json").write_text("{}")
    assert "checksum mismatch: summary.json" in audit_bundle(folder)


def test_analysis_refuses_incomplete_batch(tmp_path: Path) -> None:
    import pytest

    from report_jobs.analyze_validation import summarize

    output = tmp_path / "output"
    output.mkdir()
    (output / "runs.jsonl").write_text("")
    with pytest.raises(ValueError, match="incomplete"):
        summarize(ROOT, output)


def test_streamed_details_reconcile_report_tables(tmp_path: Path) -> None:
    from report_jobs.result_details import details
    from reporting import ReportService
    from tests.reporting.test_reporting import example

    report = example()
    folder = ReportService(tmp_path).export(report)
    statistics = details(folder, report.summary.model_dump(mode="json"))
    assert statistics["mean_r"] == statistics["median_r"] == 1
    assert statistics["fee_reconciliation"] == statistics["daily_pnl_reconciliation"] == 0
    assert statistics["trade_pnl_reconciliation"] == 0
    assert statistics["exit_reasons"] == {"take_profit": 1}
    assert statistics["fills"] == 2 and statistics["invalid_fill_links"] == 0


def test_complete_analysis_includes_null_metrics_and_table_details(tmp_path: Path) -> None:
    from report_jobs.analyze_validation import summarize
    from reporting import ReportService
    from tests.reporting.test_reporting import example

    root = tmp_path / "repo"
    (root / "docs/migrations").mkdir(parents=True)
    (root / "docs/migrations/backtest-config-map.json").write_text(
        json.dumps(
            {
                "unique_configs": 1,
                "counts": {"migrated": 1},
                "evaluation_start": "2024-01-01",
                "evaluation_end_exclusive": "2024-01-02",
            }
        )
    )
    report = example()
    output = tmp_path / "out"
    folder = ReportService(output / "runs").export(report)
    row = {
        "config": "example.yaml",
        "config_sha256": "test",
        "strategy": "macd",
        "version": "v1",
        "status": "completed",
        "report_dir": str(folder),
        "summary": report.summary.model_dump(mode="json"),
        "new_source_sha256": report.source_sha256,
        "parity": {"status": "matched"},
        "market_type": "perpetual",
        "direction": "long_short",
    }
    (output / "runs.jsonl").write_text(json.dumps(row) + "\n")
    result = summarize(root, output)
    assert result["validation_passed"]
    metrics = result["versions"][0]["metrics"]
    assert metrics["sortino_ratio"]["defined"] == 0 and metrics["sortino_ratio"]["min"] is None
    assert metrics["detail.mean_r"]["median"] == "1"
    assert "config.strategy_parameters" in (output / "analysis/all_config_metrics.csv").read_text()
    # A complete selected experiment remains complete when the repository has other cases.
    mapping = root / "docs/migrations/backtest-config-map.json"
    (output / "execution_inventory.json").write_bytes(mapping.read_bytes())
    global_inventory = json.loads(mapping.read_text())
    global_inventory["unique_configs"] = 965
    mapping.write_text(json.dumps(global_inventory))
    selected = summarize(root, output)
    assert selected["validation_passed"] and selected["expected"] == 1


def test_legacy_bollinger_diagnostics_are_compared(tmp_path: Path) -> None:
    from guardrails.reporting import SourceConfig
    from reporting import build_report
    from tests.fixtures.strategies import strategy_config

    prices = [100, 100, 100, 80, 88, 88, 70, 70, 100, 100, 100, 80, 88, 88]
    request = strategy_config(
        "bollinger_mr",
        "v6",
        len(prices),
        strategy_parameters={
            "period": 4,
            "deviations": "1",
            "long_stop_loss_pct": "8",
            "long_skip_signals": 2,
        },
    )
    bars = tuple(candles(prices))
    current = run_backtest(request, bars)
    report = build_report(
        current,
        requested_config=request,
        source_config=SourceConfig(yaml_name="test.yaml", sha256="test"),
        candles=bars,
    )
    previous = reference_run(ROOT, request, bars, ())
    assert compare(report, previous)["status"] == "matched"
    previous["strategy_diagnostics"]["counters"]["long_stop_events"] += 1
    assert compare(report, previous)["difference_counts"]["strategy_counters"] == 1
