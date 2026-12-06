"""Explicit, side-effect-free settings and safe YAML configuration loading."""

import hashlib
import json
from collections.abc import Hashable, Mapping
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal, cast

import yaml
from pydantic import ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from yaml.nodes import MappingNode, Node, ScalarNode

from guardrails.errors import ConfigurationError
from guardrails.models import BacktestConfig

MAX_CONFIG_BYTES = 1_048_576


class RuntimeSettings(BaseSettings):
    """Read ASFC_* environment variables on construction, never at import time."""

    model_config = SettingsConfigDict(env_prefix="ASFC_", extra="forbid", frozen=True)
    outputs_dir: Path = Path("outputs")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @field_validator("outputs_dir")
    @classmethod
    def resolve_output(cls, value: Path) -> Path:
        return value.expanduser().resolve()


class ConfigLoader(yaml.SafeLoader):
    """SafeLoader with duplicate-key rejection and exact decimal values."""

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        result: dict[Hashable, Any] = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise ConfigurationError("YAML mapping keys must be strings")
            if key in result:
                raise ConfigurationError(f"Duplicate YAML key: {key}")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def _decimal(loader: ConfigLoader, node: ScalarNode) -> str:
    # Keep decimal precision without introducing non-JSON values in strategy parameters.
    raw = loader.construct_scalar(node).replace("_", "")
    try:
        value = Decimal(raw)
    except InvalidOperation as error:
        raise ConfigurationError(f"Unsupported YAML numeric value: {raw}") from error
    if not value.is_finite():
        raise ConfigurationError("YAML numbers must be finite")
    return str(value)


ConfigLoader.add_constructor("tag:yaml.org,2002:float", _decimal)


def _validate_yaml_tree(node: Node, depth: int = 0, visited: set[int] | None = None) -> None:
    """Disallow aliases and excessive nesting before constructing any objects."""
    if visited is None:
        visited = set()
    if id(node) in visited:
        raise ConfigurationError("YAML aliases are not supported")
    visited.add(id(node))
    if depth > 30:
        raise ConfigurationError("YAML nesting exceeds 30 levels")
    if isinstance(node, MappingNode):
        children = [child for pair in node.value for child in pair]
    elif isinstance(node, yaml.SequenceNode):
        children = node.value
    else:
        children = []
    for child in children:
        _validate_yaml_tree(child, depth + 1, visited)


def read_yaml(path: str | Path) -> dict[str, Any]:
    """Load a nonempty string-keyed mapping without tags, aliases, or duplicate keys."""
    source = Path(path).expanduser().resolve()
    try:
        with source.open("rb") as stream:
            raw = stream.read(MAX_CONFIG_BYTES + 1)
        if len(raw) > MAX_CONFIG_BYTES:
            raise ConfigurationError(f"Configuration exceeds {MAX_CONFIG_BYTES} bytes: {source}")
        loader = ConfigLoader(raw.decode("utf-8-sig"))
        try:
            node = loader.get_single_node()
            if node is None or not isinstance(node, MappingNode):
                raise ConfigurationError("YAML root must be a mapping")
            _validate_yaml_tree(node)
            result = loader.construct_document(node)
        finally:
            loader.dispose()
        return cast(dict[str, Any], result)
    except (OSError, UnicodeError, yaml.YAMLError, ValueError, RecursionError) as error:
        raise ConfigurationError(f"Cannot load YAML {source}: {error}") from error


def merge_settings(defaults: Mapping[str, Any], overrides: Mapping[str, Any]) -> dict[str, Any]:
    """Deep-merge mappings; scalars, lists, and explicit null replace defaults."""
    result = deepcopy(dict(defaults))
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge_settings(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def load_config(
    path: str | Path, *, defaults_path: str | Path | None = "config/defaults.yaml"
) -> BacktestConfig:
    """Resolve explicit paths from cwd; never infer settings from a YAML filename."""
    defaults = {} if defaults_path is None else read_yaml(defaults_path)
    overrides = read_yaml(path)
    schedule = overrides.pop("funding_schedule", None)
    if schedule is not None:
        if not isinstance(schedule, dict) or set(schedule) != {"path", "sha256"}:
            raise ConfigurationError("funding_schedule requires exactly path and sha256")
        try:
            location = Path(path).resolve().parent / schedule["path"]
            with location.open("rb") as stream:
                raw = stream.read(MAX_CONFIG_BYTES + 1)
            if len(raw) > MAX_CONFIG_BYTES:
                raise ValueError("Funding schedule exceeds size limit")
            if hashlib.sha256(raw).hexdigest() != schedule["sha256"]:
                raise ValueError("Funding schedule checksum mismatch")
            payload = json.loads(raw)
            merged = merge_settings(defaults, overrides)
            if any(payload[key] != merged.get(key) for key in ("symbol", "start_time", "end_time")):
                raise ValueError("Funding schedule symbol or evaluation window mismatch")
            if merged.get("expected_funding_times") is not None:
                raise ValueError("Specify either an inline schedule or a schedule file")
            overrides.update(
                expected_funding_times=payload["expected_funding_times"],
                funding_schedule_source=payload["source"],
            )
        except (OSError, ValueError, TypeError, KeyError) as error:
            raise ConfigurationError(f"Invalid funding schedule: {error}") from error
    unknown = (defaults.keys() | overrides.keys()) - BacktestConfig.model_fields.keys()
    if unknown:
        raise ConfigurationError(f"Unknown configuration fields: {', '.join(sorted(unknown))}")
    try:
        return BacktestConfig.model_validate(merge_settings(defaults, overrides))
    except ValidationError as error:
        raise ConfigurationError(f"Invalid backtest configuration {path}: {error}") from error


def effective_config(config: BacktestConfig) -> str:
    """Serialize the validated settings for reproducible output snapshots."""
    return yaml.safe_dump(config.model_dump(mode="json"), sort_keys=True, allow_unicode=True)
