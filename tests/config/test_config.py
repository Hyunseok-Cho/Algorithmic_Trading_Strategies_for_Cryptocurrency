"""Configuration merging, safe parsing, snapshots, and runtime environment tests."""

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from guardrails.errors import ConfigurationError
from settings import RuntimeSettings, effective_config, load_config, merge_settings, read_yaml

ROOT = Path(__file__).resolve().parents[2]
SPOT = ROOT / "backtest_configs/rsi/v1/spot_long_1x.yaml"
DEFAULTS = ROOT / "config/defaults.yaml"


def test_all_committed_configs_validate() -> None:
    paths = list((ROOT / "backtest_configs").rglob("*.yaml"))
    assert paths
    for path in paths:
        config = load_config(path, defaults_path=DEFAULTS)
        assert config.strategy_id == path.parent.parent.name
        assert config.strategy_version == path.parent.name


def test_merge_nested_values_explicit_null_and_no_mutation() -> None:
    defaults: dict[str, Any] = {"parameters": {"period": 14, "threshold": 30}, "sl": 2, "list": [1]}
    overrides = {"parameters": {"period": 20}, "sl": None, "list": [2]}
    merged = merge_settings(defaults, overrides)
    assert merged == {"parameters": {"period": 20, "threshold": 30}, "sl": None, "list": [2]}
    merged["parameters"]["threshold"] = 50
    assert defaults["parameters"]["threshold"] == 30


def test_effective_config_round_trip_without_defaults(tmp_path: Path) -> None:
    config = load_config(SPOT, defaults_path=DEFAULTS)
    snapshot = tmp_path / "snapshot.yaml"
    snapshot.write_text(effective_config(config), encoding="utf-8")
    assert load_config(snapshot, defaults_path=None) == config


def test_relative_paths_use_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    sample = tmp_path / "run.yaml"
    sample.write_text(effective_config(load_config(SPOT, defaults_path=DEFAULTS)), encoding="utf-8")
    assert load_config("run.yaml", defaults_path=None).symbol == "BTC/USDT"
    assert not (tmp_path / "outputs").exists()


@pytest.mark.parametrize(
    "content",
    [
        "",
        "[]",
        "a: 1\na: 2",
        "a: {b: 1, b: 2}",
        "1: value",
        "a: [",
        "a: &a [*a]",
        "a: &a [1]\nb: *a",
        "a: !!python/object/apply:os.system ['whoami']",
        "a: {<<: {b: 1}}",
    ],
)
def test_ambiguous_or_unsafe_yaml_is_rejected(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigurationError):
        read_yaml(path)


def test_missing_invalid_encoding_and_oversized_files(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    with pytest.raises(ConfigurationError):
        read_yaml(path)
    path.write_bytes(b"\xff")
    with pytest.raises(ConfigurationError):
        read_yaml(path)
    path.write_bytes(b"x" * 1_048_577)
    with pytest.raises(ConfigurationError, match="exceeds"):
        read_yaml(path)


def test_invalid_merged_settings_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "invalid.yaml"
    for content in ("leverage: 2", "leverage: '2'", "fee_rate_open: .nan", "extra: 1"):
        path.write_text(SPOT.read_text() + "\n" + content, encoding="utf-8")
        with pytest.raises(ConfigurationError):
            load_config(path, defaults_path=DEFAULTS)


def test_decimal_scalar_precision(tmp_path: Path) -> None:
    path = tmp_path / "run.yaml"
    path.write_text(
        SPOT.read_text().replace(
            "fee_rate_open: '0.001'", "fee_rate_open: 0.0001234567890123456789"
        ),
        encoding="utf-8",
    )
    assert (
        str(load_config(path, defaults_path=DEFAULTS).fee_rate_open) == "0.0001234567890123456789"
    )


def test_runtime_environment_is_explicit_and_has_no_directory_side_effects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "not-created"
    monkeypatch.setenv("ASFC_OUTPUTS_DIR", str(output))
    monkeypatch.setenv("ASFC_LOG_LEVEL", "DEBUG")
    settings = RuntimeSettings()
    assert settings.outputs_dir == output.resolve()
    assert settings.log_level == "DEBUG"
    assert not output.exists()
    monkeypatch.setenv("ASFC_LOG_LEVEL", "INVALID")
    with pytest.raises(ValidationError):
        RuntimeSettings()


@pytest.mark.parametrize("content", ["a: 1\n---\nb: 2", "a: " + "[" * 32 + "1" + "]" * 32])
def test_multiple_documents_and_deep_nesting_are_rejected(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigurationError):
        read_yaml(path)


def test_yaml_decimal_strategy_parameters_remain_json_compatible(tmp_path: Path) -> None:
    path = tmp_path / "parameters.yaml"
    path.write_text("strategy_parameters: {threshold: 0.1234567890123456789}", encoding="utf-8")
    assert read_yaml(path)["strategy_parameters"]["threshold"] == "0.1234567890123456789"


def test_typo_in_defaults_is_not_hidden_by_run_config(tmp_path: Path) -> None:
    defaults = tmp_path / "defaults.yaml"
    defaults.write_text(DEFAULTS.read_text() + "\nlevergae: 2", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="levergae"):
        load_config(SPOT, defaults_path=defaults)
