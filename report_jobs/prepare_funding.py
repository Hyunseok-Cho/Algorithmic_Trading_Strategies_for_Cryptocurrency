"""Download public BTC funding, audit every eight-hour settlement, and upsert ASFC only."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cli.backtest import environment_file
from data.provider import MILLISECOND, BinanceProvider
from data.validation import validate_funding
from database.connection import DatabaseSettings, build_engine, session_factory, transaction
from database.repository import MarketDataRepository
from guardrails.enums import MarketType, Symbol
from report_jobs.migrate_configs import END, START


def prepare(root: Path) -> None:
    start, end = datetime.fromisoformat(START), datetime.fromisoformat(END)
    provider = BinanceProvider(MarketType.PERPETUAL)
    rates = []
    cursor = start
    try:
        while cursor < end:
            page = provider.fetch_funding(Symbol.BTC_PERPETUAL, cursor, end, 1000)
            if not page:
                break
            rates.extend(page)
            cursor = page[-1].time + MILLISECOND
    finally:
        provider.close()
    validate_funding(rates, start, end)
    # Audit coverage independently of the returned list; retain exact exchange timestamps.
    slots = [start + timedelta(hours=8) * n for n in range((end - start) // timedelta(hours=8))]
    if len(rates) != len(slots) or any(
        not slot <= rate.time < slot + timedelta(seconds=60)
        for slot, rate in zip(slots, rates, strict=True)
    ):
        raise ValueError("BTC funding does not cover every expected eight-hour settlement")
    if any(rate.mark_price is None for rate in rates):
        raise ValueError("Historical settlement mark prices are required")
    raw = json.dumps([rate.model_dump(mode="json") for rate in rates], separators=(",", ":"))
    archive = root / "outputs/binance-taker-validation/funding_history.json"
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_text(raw + "\n", encoding="utf-8")
    schedule = {
        "symbol": Symbol.BTC_PERPETUAL.value,
        "start_time": START,
        "end_time": END,
        "source": "binance:/fapi/v1/fundingRate;audited-eight-hour-BTC-settlements",
        "retrieved_at": datetime.now(UTC).isoformat(),
        "events": len(rates),
        "history_sha256": hashlib.sha256(raw.encode()).hexdigest(),
        "expected_funding_times": [rate.time.isoformat().replace("+00:00", "Z") for rate in rates],
    }
    path = root / "config/funding/btcusdt_2024_2026.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        if any(previous[key] != schedule[key] for key in schedule if key != "retrieved_at"):
            raise ValueError("Funding history changed; review before replacing the pinned schedule")
    with environment_file(None, False):
        engine = build_engine(DatabaseSettings())
        try:
            with transaction(session_factory(engine)) as session:
                stored = MarketDataRepository(session).store_funding(Symbol.BTC_PERPETUAL, rates)
        finally:
            engine.dispose()
    if not path.exists():
        path.write_bytes((json.dumps(schedule, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({"events": len(rates), "stored": stored, "schedule": str(path)}))


if __name__ == "__main__":
    prepare(Path.cwd())
