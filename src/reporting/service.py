"""Create reproducible report envelopes and atomically publish per-YAML bundles."""

import hashlib
import os
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from pydantic import BaseModel

import guardrails
from data.fingerprint import fingerprint
from data.validation import HOUR, validate_candles, validate_funding
from engine import run_backtest
from guardrails.enums import FundingMode, MarketType
from guardrails.models import BacktestConfig, BacktestResult, Candle, FundingRate
from guardrails.reporting import DataQuality, FileRecord, ReportManifest, ReportResult, SourceConfig
from reporting.analytics import METRIC_POLICY, report_analytics, trade_rows
from reporting.exporters import export_csv, export_excel, export_json
from settings import MAX_CONFIG_BYTES, effective_config, load_config
from strategies.base import Strategy


def _code_identity() -> tuple[str | None, bool | None, str]:
    source = Path(__file__).resolve().parents[1]
    roots = [
        source / name
        for name in ("cli", "data", "database", "engine", "indicators", "reporting", "strategies")
    ]
    roots.append(Path(guardrails.__file__).resolve().parent)
    digest = hashlib.sha256()
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            digest.update(f"{root.name}/{path.relative_to(root).as_posix()}\n".encode())
            digest.update(path.read_bytes())
    settings = source / "settings.py"
    if settings.is_file():
        digest.update(b"settings.py\n" + settings.read_bytes())
    repository = source.parent
    revision, dirty = None, None
    if (repository / ".git").exists():
        try:
            ref = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=repository,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            status = subprocess.run(
                ["git", "status", "--porcelain", "--untracked-files=no"],
                cwd=repository,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            revision = ref.stdout.strip() if ref.returncode == 0 else None
            dirty = bool(status.stdout.strip()) if status.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            pass
    return revision, dirty, digest.hexdigest()


def build_report(
    result: BacktestResult,
    *,
    requested_config: BacktestConfig,
    source_config: SourceConfig,
    candles: Sequence[Candle],
    funding: Sequence[FundingRate] = (),
) -> ReportResult:
    """Enrich an engine result; callers supply the exact validated inputs from that run."""
    result = BacktestResult.model_validate(result.model_dump())
    bars = tuple(Candle.model_validate(bar.model_dump()) for bar in candles)
    rates = tuple(FundingRate.model_validate(rate.model_dump()) for rate in funding)
    config = result.config
    if result.data_sha256 != fingerprint(bars, rates):
        raise ValueError("Report inputs do not match engine data fingerprint")
    if config.model_dump(exclude={"allocation_pct"}) != requested_config.model_dump(
        exclude={"allocation_pct"}
    ):
        raise ValueError("Requested configuration differs from the engine result")
    validate_candles(bars, config.start_time - config.warmup_bars * HOUR, config.end_time)
    validate_funding(rates, config.start_time, config.end_time)
    if config.market_type is MarketType.SPOT and rates:
        raise ValueError("Spot reports cannot include funding")
    verified = (
        config.market_type is MarketType.PERPETUAL and config.funding_mode is FundingMode.STRICT
    )
    if verified:
        if (
            config.expected_funding_times is None
            or config.funding_schedule_source is None
            or any(rate.mark_price is None for rate in rates)
        ):
            raise ValueError("Strict reports require funding schedule, provenance and marks")
        validate_funding(
            rates, config.start_time, config.end_time, expected_times=config.expected_funding_times
        )
    summary, curve, daily = report_analytics(result, bars)
    revision, dirty, source_hash = _code_identity()
    try:
        package_version = version("asfc")
    except PackageNotFoundError:
        package_version = "unknown"
    effective = BacktestConfig.model_validate(
        config.model_dump()
        | {
            "strategy_parameters": result.strategy_effective_parameters
            or config.strategy_parameters
        }
    )
    return ReportResult.model_validate(
        result.model_dump()
        | dict(
            run_id=uuid4(),
            created_at=datetime.now(UTC),
            package_version=package_version,
            code_revision=revision,
            code_dirty=dirty,
            source_sha256=source_hash,
            source_config=source_config,
            requested_config=requested_config,
            config=effective,
            summary=summary,
            equity_curve=curve,
            trades=trade_rows(result),
            daily_statistics=daily,
            data_quality=DataQuality(
                candle_count=len(bars),
                warmup_candle_count=config.warmup_bars,
                evaluation_candle_count=len(bars) - config.warmup_bars,
                funding_event_count=len(rates),
                data_start=bars[0].time,
                data_end_exclusive=bars[-1].time + HOUR,
                candle_coverage_valid=True,
                funding_policy=config.funding_mode.value,
                funding_completeness_verified=verified,
                funding_schedule_source=config.funding_schedule_source,
                data_sha256=fingerprint(bars, rates),
            ),
            metric_policy=METRIC_POLICY,
        )
    )


def _component(name: str) -> str:
    encoded = quote(name, safe="-_").replace(".", "%2E")
    if len(encoded) > 80:
        encoded = encoded[:60] + "_" + hashlib.sha256(name.encode()).hexdigest()[:16]
    if encoded.upper() in {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)),
    }:
        encoded = "_" + encoded
    return encoded or "config"


def _rows(records: Sequence[BaseModel]) -> list[dict[str, object]]:
    return [record.model_dump() for record in records]


def _pairs(values: Mapping[str, object]) -> list[dict[str, object]]:
    return [{"parameter": key, "value": value} for key, value in values.items()]


class ReportService:
    def __init__(self, output_root: str | Path = "outputs") -> None:
        self.root = Path(output_root).expanduser().resolve()
        # Windows may allow renaming a deep directory but fail to open its files
        # without an extended-length path. Keep returned paths usable as well.
        if os.name == "nt" and not str(self.root).startswith("\\\\?\\"):
            raw = str(self.root)
            self.root = Path(
                "\\\\?\\UNC\\" + raw[2:] if raw.startswith("\\\\") else "\\\\?\\" + raw
            )

    def run(
        self,
        config_path: str | Path,
        candles: Sequence[Candle],
        *,
        funding: Sequence[FundingRate] = (),
        defaults_path: str | Path | None = "config/defaults.yaml",
        strategy: Strategy | None = None,
    ) -> Path:
        source = Path(config_path).resolve()
        with source.open("rb") as stream:
            original = stream.read(MAX_CONFIG_BYTES + 1)
        if len(original) > MAX_CONFIG_BYTES:
            raise ValueError("Source YAML exceeds the configuration size limit")
        requested = load_config(source, defaults_path=defaults_path)
        with source.open("rb") as stream:
            current = stream.read(MAX_CONFIG_BYTES + 1)
        if current != original:
            raise ValueError("Source YAML changed during configuration loading")
        bars, rates = tuple(candles), tuple(funding)
        result = run_backtest(requested, bars, funding=rates, strategy=strategy)
        report = build_report(
            result,
            requested_config=requested,
            source_config=SourceConfig(
                yaml_name=source.name, sha256=hashlib.sha256(original).hexdigest()
            ),
            candles=bars,
            funding=rates,
        )
        return self.export(report)

    def export(self, report: ReportResult) -> Path:
        report = ReportResult.model_validate(report.model_dump())
        parent = (
            self.root
            / report.config.strategy_id.value
            / report.config.strategy_version
            / _component(Path(report.source_config.yaml_name).stem)
        )
        parent = parent.resolve()
        if not parent.is_relative_to(self.root):
            raise ValueError("Report destination escapes output root")
        parent.mkdir(parents=True, exist_ok=True)
        destination = (
            parent
            / f"{report.created_at.astimezone(UTC):%Y%m%dT%H%M%SZ}_{report.run_id}_{uuid4().hex[:8]}"
        )
        staging = parent / f".pending-{uuid4().hex}"
        staging.mkdir()  # Inherit parent permissions instead of protected Windows temp ACLs.
        try:
            self._write(staging, report)
            staging.rename(destination)
        except BaseException as error:
            if staging.exists():
                resolved = staging.resolve()
                if resolved.parent == parent and resolved.name.startswith(".pending-"):
                    try:
                        shutil.rmtree(resolved)
                    except OSError:
                        error.add_note("Could not remove this export's staging directory")
            raise
        return destination

    def _write(self, staging: Path, report: ReportResult) -> None:
        (staging / "effective_config.yaml").write_text(
            effective_config(report.config), encoding="utf-8"
        )
        (staging / "result.json").write_text(
            report.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
        export_json(
            staging / "summary.json",
            {
                "run_id": str(report.run_id),
                **report.summary.model_dump(),
                "metric_policy": report.metric_policy,
            },
        )
        diagnostics = {
            "data": report.data_quality.model_dump(),
            "strategy": report.strategy_diagnostics.model_dump(),
            "strategy_counters": report.summary.strategy_counters,
            "assumptions": report.assumptions,
            "warnings": report.warnings,
        }
        export_json(staging / "diagnostics.json", diagnostics)
        tables = {
            "Trades": report.trades,
            "Fills": report.fills,
            "EquityCurve": report.equity_curve,
            "DailyStatistics": report.daily_statistics,
        }
        filenames = {
            "Trades": "trades.csv",
            "Fills": "fills.csv",
            "EquityCurve": "equity_curve.csv",
            "DailyStatistics": "daily_statistics.csv",
        }
        from guardrails.models import Fill
        from guardrails.reporting import DailyStatistics, ReportEquityPoint, ReportTrade

        schemas: dict[str, type[BaseModel]] = {
            "Trades": ReportTrade,
            "Fills": Fill,
            "EquityCurve": ReportEquityPoint,
            "DailyStatistics": DailyStatistics,
        }
        sheets: dict[str, tuple[Sequence[str], Sequence[dict[str, object]]]] = {}
        sheets["Summary"] = (["parameter", "value"], _pairs(report.summary.model_dump()))
        risk_keys = (
            "max_drawdown",
            "max_drawdown_pct",
            "max_drawdown_start",
            "max_drawdown_end",
            "longest_underwater_seconds",
            "volatility_annual_pct",
            "sharpe_ratio",
            "sortino_ratio",
            "calmar_ratio",
            "market_exposure_pct",
            "liquidation_count",
            "liquidation_rate_pct",
            "na_reasons",
        )
        sheets["RiskAnalysis"] = (
            ["parameter", "value"],
            _pairs(
                {key: report.summary.model_dump()[key] for key in risk_keys} | report.metric_policy
            ),
        )
        parameters = {
            "source_yaml": report.source_config.yaml_name,
            "requested_config": report.requested_config.model_dump(),
            **report.config.model_dump(),
        }
        sheets["Parameters"] = (["parameter", "value"], _pairs(parameters))
        for name, records in tables.items():
            headers = list(schemas[name].model_fields)
            rows = _rows(records)
            sheets[name] = (headers, rows)
            export_csv(staging / filenames[name], headers, rows)
        diagnostic_summary = {
            f"data.{key}": value for key, value in report.data_quality.model_dump().items()
        }
        diagnostic_summary.update(report.summary.strategy_counters)
        diagnostic_summary.update(
            signal_band_snapshot_count=len(report.strategy_diagnostics.signal_bands),
            deferred_entry_count=len(report.strategy_diagnostics.deferred_entry_times),
        )
        sheets["Diagnostics"] = (["parameter", "value"], _pairs(diagnostic_summary))
        assumptions: list[dict[str, object]] = []
        for kind, texts in (("assumption", report.assumptions), ("warning", report.warnings)):
            for text in texts:
                assumptions.append({"kind": kind, "description": text})
        for key, text in report.summary.na_reasons.items():
            assumptions.append({"kind": "N/A", "description": f"{key}: {text}"})
        sheets["Assumptions"] = (["kind", "description"], assumptions)
        export_excel(staging / "report.xlsx", sheets)
        manifest = ReportManifest(
            schema_version=report.schema_version,
            model_version=report.model_version,
            package_version=report.package_version,
            run_id=report.run_id,
            generated_at=datetime.now(UTC),
            code_revision=report.code_revision,
            code_dirty=report.code_dirty,
            source_sha256=report.source_sha256,
            data_sha256=report.data_quality.data_sha256,
            source_config=report.source_config,
            files={
                path.name: FileRecord(
                    bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest()
                )
                for path in sorted(staging.iterdir())
            },
        )
        (staging / "manifest.json").write_text(
            manifest.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
