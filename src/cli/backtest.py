"""Noninteractive YAML -> read-only PostgreSQL -> backtest -> report CLI."""

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from importlib.resources import as_file, files
from pathlib import Path

from dotenv import dotenv_values
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from data import load_backtest_data
from database.connection import DatabaseSettings, build_engine, session_factory
from database.repository import MarketDataRepository
from engine import run_backtest
from guardrails.errors import ConfigurationError, DataValidationError
from guardrails.models import BacktestConfig
from guardrails.reporting import SourceConfig
from reporting import ReportService, build_report
from settings import MAX_CONFIG_BYTES, RuntimeSettings, load_config
from strategies.base import ConfigTransformer, Strategy
from strategies.registry import create_strategy


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(
        prog="asfc",
        description="Run a YAML backtest using stored PostgreSQL data and save a report bundle.",
    )
    command.add_argument(
        "--config",
        required=True,
        type=Path,
        help="Backtest YAML path (relative to the working directory).",
    )
    command.add_argument("--defaults", type=Path, help="Override the bundled common defaults YAML.")
    command.add_argument(
        "--outputs-dir", type=Path, help="Override ASFC_OUTPUTS_DIR (default: outputs)."
    )
    environment = command.add_mutually_exclusive_group()
    environment.add_argument(
        "--env-file",
        type=Path,
        help="Load this dotenv file; existing environment values take precedence.",
    )
    environment.add_argument(
        "--no-env", action="store_true", help="Do not load the optional working-directory .env."
    )
    command.add_argument(
        "--check",
        action="store_true",
        help="Validate YAML and strategy only; no dotenv, database or outputs.",
    )
    return command


@contextmanager
def default_file(override: Path | None) -> Iterator[Path]:
    if override is not None:
        yield override
        return
    bundled = files("cli").joinpath("defaults.yaml")
    if bundled.is_file():
        with as_file(bundled) as path:
            yield path
    else:
        # Editable checkouts use the same source YAML that wheel builds bundle.
        yield Path(__file__).resolve().parents[2] / "config" / "defaults.yaml"


@contextmanager
def environment_file(path: Path | None, disabled: bool) -> Iterator[None]:
    added: list[str] = []
    try:
        if not disabled:
            source = path if path is not None else Path.cwd() / ".env"
            if path is not None and not source.is_file():
                raise ConfigurationError("The specified dotenv file does not exist")
            if source.is_file():
                for key, value in dotenv_values(source, encoding="utf-8-sig").items():
                    if key.startswith("ASFC_") and value is not None and key not in os.environ:
                        os.environ[key] = value
                        added.append(key)
        yield
    finally:
        for key in added:
            os.environ.pop(key, None)


def validate_strategy(config: BacktestConfig) -> Strategy:
    chosen = create_strategy(config)
    effective = chosen.effective_config(config) if isinstance(chosen, ConfigTransformer) else config
    chosen.validate_config(effective)
    if config.warmup_bars < chosen.required_warmup_bars:
        raise ValueError(f"warmup_bars must be >= {chosen.required_warmup_bars}")
    return chosen


def _main(args: argparse.Namespace) -> int:
    try:
        with args.config.open("rb") as stream:
            source_bytes = stream.read(MAX_CONFIG_BYTES + 1)
        with default_file(args.defaults) as defaults:
            config = load_config(args.config, defaults_path=defaults)
        with args.config.open("rb") as stream:
            if stream.read(MAX_CONFIG_BYTES + 1) != source_bytes:
                raise ConfigurationError("Source YAML changed during configuration loading")
        chosen = validate_strategy(config)
    except (OSError, ValueError, ConfigurationError) as error:
        # ValidationError representations can contain input values. Show locations only.
        detail = (
            ", ".join(".".join(map(str, item["loc"])) for item in error.errors())
            if isinstance(error, ValidationError)
            else str(error)
        )
        print(f"Configuration error: {detail}", file=sys.stderr)
        return 2
    if args.check:
        print(
            json.dumps(
                {
                    "status": "valid",
                    "strategy": config.strategy_id.value,
                    "version": config.strategy_version,
                }
            )
        )
        return 0
    try:
        with environment_file(args.env_file, args.no_env):
            try:
                runtime = RuntimeSettings()
                database = DatabaseSettings()
            except ValidationError as error:
                fields = ", ".join(".".join(map(str, item["loc"])) for item in error.errors())
                print(
                    f"Environment configuration error: check ASFC settings ({fields}).",
                    file=sys.stderr,
                )
                return 2
            engine = build_engine(database)
            try:
                with session_factory(engine)() as session, session.begin():
                    # Snapshot candles and funding together; this command never writes DB data.
                    session.execute(
                        text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                    )
                    bars, funding = load_backtest_data(MarketDataRepository(session), config)
            finally:
                engine.dispose()
            result = run_backtest(config, bars, funding=funding, strategy=chosen)
            report = build_report(
                result,
                requested_config=config,
                source_config=SourceConfig(
                    yaml_name=args.config.name, sha256=hashlib.sha256(source_bytes).hexdigest()
                ),
                candles=bars,
                funding=funding,
            )
            destination = ReportService(
                args.outputs_dir if args.outputs_dir is not None else runtime.outputs_dir
            ).export(report)
    except SQLAlchemyError:
        print(
            "Database error: check PostgreSQL availability, ASFC_DB settings and applied migrations.",
            file=sys.stderr,
        )
        return 3
    except DataValidationError as error:
        print(f"Data error: {error}", file=sys.stderr)
        return 4
    except ConfigurationError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2
    except Exception:
        # DB drivers and OS errors can include credentials or connection strings.
        print(
            "Execution failed: check input data, output permissions and report limits.",
            file=sys.stderr,
        )
        return 5
    print(
        json.dumps(
            {
                "status": "completed",
                "run_id": str(report.run_id),
                "output_dir": str(destination),
                "strategy": report.config.strategy_id.value,
                "version": report.config.strategy_version,
                "trade_count": report.summary.trade_count,
                "net_pnl": str(report.summary.net_pnl),
            }
        )
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return _main(args)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
