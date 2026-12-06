"""Explicit BTC-only synchronization or read-only audit of approved research data."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text

from cli.backtest import environment_file
from data.fingerprint import fingerprint
from data.provider import BinanceProvider
from data.service import sync_candles
from data.validation import HOUR, validate_candles
from database.connection import DatabaseSettings, build_engine, session_factory, transaction
from database.repository import MarketDataRepository
from guardrails.enums import Symbol
from report_jobs.inventory import read_inventory
from settings import load_config


def audit(root: Path, output: Path, *, sync: bool = False) -> dict[str, Any]:
    mapping = read_inventory(root / "docs/migrations/backtest-config-map.json")
    configs = [
        load_config(root / row["target"], defaults_path=None)
        for row in mapping["records"]
        if row["status"] == "migrated"
    ]
    requirements: dict[Symbol, tuple[datetime, datetime]] = {}
    for config in configs:
        start = config.start_time - config.warmup_bars * HOUR
        old = requirements.get(config.symbol)
        requirements[config.symbol] = (
            min(start, old[0]) if old else start,
            max(config.end_time, old[1]) if old else config.end_time,
        )
    results = []
    with environment_file(None, False):
        engine = build_engine(DatabaseSettings())
        try:
            factory = session_factory(engine)
            for symbol, (start, end) in sorted(requirements.items()):
                if sync:
                    provider = BinanceProvider(symbol.market_type)
                    try:
                        with transaction(factory) as session:
                            sync_candles(
                                provider,
                                MarketDataRepository(session),
                                symbol,
                                start,
                                end,
                                now=datetime.now(UTC),
                            )
                    finally:
                        provider.close()
                with factory() as session, session.begin():
                    session.execute(text("SET TRANSACTION READ ONLY"))
                    bars = MarketDataRepository(session).candles(symbol, start, end)
                    rates = (
                        MarketDataRepository(session).funding(symbol, configs[0].start_time, end)
                        if symbol.market_type.value == "perpetual"
                        else []
                    )
                validate_candles(bars, start, end)
                windows = []
                for warmup in sorted(
                    {config.warmup_bars for config in configs if config.symbol is symbol}
                ):
                    evaluation_start = min(
                        config.start_time for config in configs if config.symbol is symbol
                    )
                    window_start = evaluation_start - warmup * HOUR
                    offset = (window_start - start) // HOUR
                    selected = bars[offset:]
                    windows.append(
                        dict(
                            warmup_bars=warmup,
                            candles=len(selected),
                            data_sha256=fingerprint(selected, rates),
                        )
                    )
                results.append(
                    dict(
                        symbol=symbol.value,
                        start=start.isoformat(),
                        end_exclusive=end.isoformat(),
                        candles=len(bars),
                        data_sha256=fingerprint(bars, rates),
                        coverage="complete",
                        windows=windows,
                        funding_events=len(rates),
                        funding="Audited Binance settlement rates and historical mark prices"
                        if rates
                        else "Not applicable: spot",
                    )
                )
        finally:
            engine.dispose()
    payload = {
        "evaluation_start": mapping["evaluation_start"],
        "evaluation_end_exclusive": mapping["evaluation_end_exclusive"],
        "generated_at": datetime.now(UTC).isoformat(),
        "source": "Binance public spot/USDT-perpetual 1h OHLCV",
        "data": results,
    }
    if output.exists():
        previous = json.loads(output.read_text(encoding="utf-8"))
        old_hashes = {item["symbol"]: item["data_sha256"] for item in previous["data"]}
        new_hashes = {item["symbol"]: item["data_sha256"] for item in payload["data"]}
        if old_hashes != new_hashes:
            raise ValueError("Data changed since snapshot; use a new validation output root")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sync",
        action="store_true",
        help="Explicitly download/upsert all required candles; default only audits existing DB data",
    )
    parser.add_argument(
        "--output", type=Path, default=Path("outputs/migration-validation/data_snapshot.json")
    )
    args = parser.parse_args()
    print(json.dumps(audit(Path.cwd(), args.output, sync=args.sync)))


if __name__ == "__main__":
    main()
