"""Keep the runtime and research tools independent of removed source trees."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REMOVED = {"backend", "backend_dev", "trading_lab"}


def test_removed_trees_are_absent_and_not_imported() -> None:
    assert not (ROOT / "backend").exists()
    assert not (ROOT / "backend_dev").exists()
    for directory in ("src", "guardrails", "report_jobs", "migrations"):
        for path in (ROOT / directory).rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    assert not {alias.name.split(".")[0] for alias in node.names} & REMOVED, path
                elif isinstance(node, ast.ImportFrom) and node.module:
                    assert node.module.split(".")[0] not in REMOVED, path


def test_retired_migration_executors_are_absent() -> None:
    for name in (
        "legacy_reference.py",
        "migrate_configs.py",
        "expand_bollinger_v4.py",
        "verify_bollinger_diagnostics.py",
    ):
        assert not (ROOT / "report_jobs" / name).exists()
