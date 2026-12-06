"""CLI argument/configuration checks and an offline full report smoke test."""

import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from cli.backtest import environment_file, main
from data.validation import HOUR
from guardrails.errors import DataValidationError
from guardrails.reporting import ReportResult
from settings import effective_config
from tests.fixtures.engine import candles, config
from tests.fixtures.market_data import START

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "backtest_configs/rsi/v1/spot_long_only_1x_slnone_tpnone.yaml"


@pytest.mark.parametrize("entry", [["-m", "cli"], [str(ROOT / "run_backtest.py")]])
def test_python_entry_help_and_check(entry: list[str], tmp_path: Path) -> None:
    for options in (["--help"], ["--config", str(SAMPLE), "--check"]):
        process = subprocess.run(
            [sys.executable, *entry, *options],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert process.returncode == 0, process.stderr
        assert (
            "--config" in process.stdout
            if options == ["--help"]
            else json.loads(process.stdout)["status"] == "valid"
        )


def test_config_required() -> None:
    with pytest.raises(SystemExit) as error:
        main([])
    assert error.value.code == 2


def test_invalid_config_does_not_connect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> None:
        pytest.fail("Invalid config must not connect")

    monkeypatch.setattr("cli.backtest.build_engine", forbidden)
    path = tmp_path / "bad.yaml"
    path.write_text("strategy_id: unknown\n")
    assert main(["--config", str(path)]) == 2
    assert "Configuration error" in capsys.readouterr().err


def test_check_needs_no_environment_or_database(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> None:
        pytest.fail("--check must not touch database or dotenv")

    monkeypatch.setattr("cli.backtest.environment_file", forbidden)
    monkeypatch.setattr("cli.backtest.build_engine", forbidden)
    assert main(["--config", str(SAMPLE), "--check"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "valid"


def test_dotenv_precedence_filter_and_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ASFC_DB_NAME", raising=False)
    monkeypatch.setenv("ASFC_DB_USER", "environment-user")
    monkeypatch.delenv("UNRELATED_TEST", raising=False)
    path = tmp_path / ".env"
    path.write_text("ASFC_DB_NAME=from-file\nASFC_DB_USER=file-user\nUNRELATED_TEST=ignored\n")
    with environment_file(path, False):
        assert os.environ["ASFC_DB_NAME"] == "from-file"
        assert os.environ["ASFC_DB_USER"] == "environment-user"
        assert "UNRELATED_TEST" not in os.environ
    assert "ASFC_DB_NAME" not in os.environ
    with environment_file(path, True):
        assert "ASFC_DB_NAME" not in os.environ


def setup_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in list(os.environ):
        if key.startswith("ASFC_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("ASFC_DB_NAME", "test")
    monkeypatch.setenv("ASFC_DB_USER", "test")
    monkeypatch.setenv("ASFC_DB_PASSWORD", "private-test-secret")


def test_missing_credentials_are_redacted(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    setup_settings(monkeypatch)
    monkeypatch.delenv("ASFC_DB_NAME")
    assert main(["--config", str(SAMPLE), "--no-env"]) == 2
    output = capsys.readouterr()
    assert "private-test-secret" not in output.err and "name" in output.err


def test_database_errors_are_redacted(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    setup_settings(monkeypatch)

    def fail(*args: Any, **kwargs: Any) -> None:
        raise OperationalError(
            "postgresql://test:private-test-secret@host/db", {}, Exception("private-test-secret")
        )

    monkeypatch.setattr("cli.backtest.build_engine", fail)
    assert main(["--config", str(SAMPLE), "--no-env"]) == 3
    error = capsys.readouterr().err
    assert "Database error" in error and "private-test-secret" not in error


def test_full_cli_smoke_and_disposal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    setup_settings(monkeypatch)
    request = config(
        6,
        strategy_id="rsi",
        strategy_parameters={"period": 2},
        start_time=START + 2 * HOUR,
        warmup_bars=2,
    )
    source = tmp_path / "rsi.yaml"
    source.write_text(effective_config(request))
    events: list[str] = []

    class Engine:
        def dispose(self) -> None:
            events.append("dispose")

    class Session:
        def __enter__(self) -> "Session":
            return self

        def __exit__(self, *args: object) -> None:
            pass

        @contextmanager
        def begin(self) -> Any:
            yield

        def execute(self, statement: object) -> None:
            assert "REPEATABLE READ, READ ONLY" in str(statement)
            events.append("read-only")

    monkeypatch.setattr("cli.backtest.build_engine", lambda settings: Engine())
    monkeypatch.setattr("cli.backtest.session_factory", lambda engine: Session)
    monkeypatch.setattr("cli.backtest.MarketDataRepository", lambda session: object())
    monkeypatch.setattr(
        "cli.backtest.load_backtest_data",
        lambda repo, cfg: (candles([100, 90, 80, 90, 100, 110]), []),
    )
    output = tmp_path / "outputs"
    assert main(["--config", str(source), "--no-env", "--outputs-dir", str(output)]) == 0
    payload = json.loads(capsys.readouterr().out)
    folder = Path(payload["output_dir"])
    report = ReportResult.model_validate_json((folder / "result.json").read_text())
    assert report.summary.trade_count == 1 and len(list(folder.iterdir())) == 10
    assert events == ["read-only", "dispose"]

    def missing(*args: Any) -> None:
        raise DataValidationError("Missing candles")

    monkeypatch.setattr("cli.backtest.load_backtest_data", missing)
    assert main(["--config", str(source), "--no-env", "--outputs-dir", str(output)]) == 4
    assert events[-1] == "dispose"
