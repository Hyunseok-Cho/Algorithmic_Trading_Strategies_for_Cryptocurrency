"""A fully bound, hand-calculated report and isolated execution inventory."""

import json
from pathlib import Path
from typing import Any

from guardrails.reporting import SourceConfig
from report_jobs.validation_state import (
    COMPARISON_SCHEMA,
    config_digest,
    file_digest,
    validation_fingerprint,
)
from reporting import ReportService
from settings import effective_config
from tests.reporting.test_reporting import example


def validation_case(base: Path) -> tuple[Path, Path, Path, dict[str, Any]]:
    root, output = base / "repo", base / "out"
    source = root / "backtest_configs/macd/v1/sample.yaml"
    source.parent.mkdir(parents=True)
    report = example()
    source.write_text(effective_config(report.requested_config), encoding="utf-8")
    report = report.model_copy(
        update={"source_config": SourceConfig(yaml_name=source.name, sha256=file_digest(source))}
    )
    directory = ReportService(output / "runs").export(report)
    reference = output / "reference.json"
    reference.write_text("{}", encoding="utf-8")
    config = report.requested_config
    row: dict[str, Any] = dict(
        config=source.relative_to(root).as_posix(),
        config_sha256=config_digest(config),
        strategy=config.strategy_id.value,
        version=config.strategy_version,
        status="completed",
        report_dir=str(directory),
        summary=report.summary.model_dump(mode="json"),
        new_source_sha256=report.source_sha256,
        source_yaml_sha256=report.source_config.sha256,
        comparison_schema=COMPARISON_SCHEMA,
        validation_sha256=validation_fingerprint(root),
        reference_file=str(reference),
        reference_sha256=file_digest(reference),
        parity={"status": "matched"},
        market_type=config.market_type.value,
        direction=config.direction_mode.value,
        leverage=config.leverage,
        data_sha256=report.data_sha256,
    )
    inventory = dict(
        unique_configs=1,
        counts={"migrated": 1},
        evaluation_start=config.start_time.isoformat(),
        evaluation_end_exclusive=config.end_time.isoformat(),
        records=[
            dict(
                target=row["config"],
                config_sha256=row["config_sha256"],
                status="migrated",
                strategy=row["strategy"],
                version=row["version"],
            )
        ],
    )
    (root / "docs/migrations").mkdir(parents=True)
    (root / "docs/migrations/backtest-config-map.json").write_text(
        json.dumps(inventory), encoding="utf-8"
    )
    (output / "execution_inventory.json").write_text(json.dumps(inventory), encoding="utf-8")
    (output / "data_snapshot.json").write_text(
        json.dumps(
            dict(
                data=[
                    dict(
                        symbol=config.symbol.value,
                        windows=[
                            dict(warmup_bars=config.warmup_bars, data_sha256=report.data_sha256)
                        ],
                    )
                ]
            )
        ),
        encoding="utf-8",
    )
    (output / "runs.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    return root, output, directory, row
