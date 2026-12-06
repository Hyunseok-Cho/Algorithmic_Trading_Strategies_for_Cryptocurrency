"""Real PostgreSQL -> CLI -> complete reports in an isolated disposable schema."""

import json
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from cli.backtest import main
from data import load_backtest_data
from data.service import DataRepository
from data.validation import HOUR
from database.repository import MarketDataRepository
from guardrails.enums import Symbol
from guardrails.models import BacktestConfig, Candle, FundingRate
from guardrails.reporting import ReportResult
from settings import effective_config
from tests.fixtures.engine import candles, config
from tests.fixtures.market_data import START

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("future", [False, True])
def test_real_postgres_cli_read_only_report(
    future: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    url = os.environ.get("ASFC_TEST_DATABASE_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("ASFC_TEST_DATABASE_URL required for CLI PostgreSQL CI")
        pytest.skip("Set ASFC_TEST_DATABASE_URL to a disposable PostgreSQL database")
    admin = create_engine(url, hide_parameters=True)
    schema = "asfc_cli_" + uuid4().hex
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_engine(
        url,
        hide_parameters=True,
        connect_args={"options": f"-c timezone=UTC -c search_path={schema}"},
    )
    try:
        with engine.begin() as connection:
            migration = Config(str(ROOT / "alembic.ini"))
            migration.attributes["connection"] = connection
            command.upgrade(migration, "head")
        bars = candles([100, 90, 80, 90, 100, 110])
        rates = (
            [FundingRate(time=START + 4 * HOUR, rate="0.001", mark_price="100", source="cli-test")]
            if future
            else []
        )
        request = config(
            6,
            strategy_id="rsi",
            strategy_parameters={"period": 2},
            start_time=START + 2 * HOUR,
            warmup_bars=2,
            **(
                {
                    "market_type": "perpetual",
                    "symbol": "BTC/USDT:USDT",
                    "funding_mode": "strict",
                    "expected_funding_times": [rates[0].time],
                    "funding_schedule_source": "cli-test",
                }
                if future
                else {}
            ),
        )
        with Session(engine) as session, session.begin():
            repo = MarketDataRepository(session)
            repo.store_candles(Symbol(request.symbol), bars)
            if future:
                repo.store_funding(Symbol.BTC_PERPETUAL, rates)
        for name in list(os.environ):
            if name.startswith("ASFC_DB_"):
                monkeypatch.delenv(name)
        monkeypatch.setenv("ASFC_DB_NAME", "cli_test")
        monkeypatch.setenv("ASFC_DB_USER", "cli_test")
        monkeypatch.setenv("ASFC_DB_PASSWORD", "ci_test_only")

        def cli_engine(settings: object) -> Engine:
            return engine

        monkeypatch.setattr("cli.backtest.build_engine", cli_engine)

        def checked_load(
            repo: DataRepository, request: BacktestConfig
        ) -> tuple[list[Candle], list[FundingRate]]:
            assert isinstance(repo, MarketDataRepository)
            assert repo.session.scalar(text("SHOW transaction_read_only")) == "on"
            assert repo.session.scalar(text("SHOW transaction_isolation")) == "repeatable read"
            return load_backtest_data(repo, request)

        monkeypatch.setattr("cli.backtest.load_backtest_data", checked_load)
        source = tmp_path / "rsi.yaml"
        source.write_text(effective_config(request))
        assert (
            main(["--config", str(source), "--no-env", "--outputs-dir", str(tmp_path / "outputs")])
            == 0
        )
        payload = json.loads(capsys.readouterr().out)
        destination = Path(payload["output_dir"])
        report = ReportResult.model_validate_json((destination / "result.json").read_text())
        assert report.summary.trade_count == 1 and len(list(destination.iterdir())) == 10
        assert report.data_quality.funding_completeness_verified is future
        assert report.summary.total_funding < 0 if future else report.summary.total_funding == 0
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()
