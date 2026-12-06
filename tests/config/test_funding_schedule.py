"""Pinned schedules resolve relative to YAML and reject tampering or wrong windows."""

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from guardrails.errors import ConfigurationError
from settings import load_config, read_yaml

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "backtest_configs/rsi/v1/fut_long_1x.yaml"


def test_pinned_schedule_uses_identical_lf_bytes_on_all_platforms() -> None:
    raw = (ROOT / "config/funding/btcusdt_2024_2026.json").read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"\n")
    assert read_yaml(SAMPLE)["funding_schedule"]["sha256"] == hashlib.sha256(raw).hexdigest()


@pytest.mark.parametrize("mutation", [None, "checksum", "symbol", "end_time"])
def test_pinned_schedule_validation(tmp_path: Path, mutation: str | None) -> None:
    original = load_config(SAMPLE, defaults_path=None)
    values = read_yaml(SAMPLE)
    payload = json.loads((ROOT / "config/funding/btcusdt_2024_2026.json").read_text())
    if mutation == "symbol":
        payload["symbol"] = "BTC/USDT"
    elif mutation == "end_time":
        payload["end_time"] = "2026-10-31T00:00:00Z"
    raw = json.dumps(payload).encode()
    (tmp_path / "schedule.json").write_bytes(raw)
    values["funding_schedule"] = {
        "path": "schedule.json",
        "sha256": "0" * 64 if mutation == "checksum" else hashlib.sha256(raw).hexdigest(),
    }
    source = tmp_path / "backtest.yaml"
    source.write_text(yaml.safe_dump(values), encoding="utf-8")
    if mutation:
        with pytest.raises(ConfigurationError, match="schedule"):
            load_config(source, defaults_path=None)
    else:
        assert load_config(source, defaults_path=None) == original


def test_schedule_cannot_override_inline_schedule(tmp_path: Path) -> None:
    values = read_yaml(SAMPLE)
    values["funding_schedule"]["path"] = str(ROOT / "config/funding/btcusdt_2024_2026.json")
    values["expected_funding_times"] = []
    source = tmp_path / "backtest.yaml"
    source.write_text(yaml.safe_dump(values), encoding="utf-8")
    with pytest.raises(ConfigurationError, match="either"):
        load_config(source, defaults_path=None)
