# Migration development and CI

The root project is a migration scaffold. It does not yet run backtests.
`backend/` and `backend_dev/` remain unchanged backups and are excluded from root checks and distributions.

## Local setup

From the repository root, create a Python 3.12+ virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m build
.\.venv\Scripts\python.exe tests/packaging/check_install.py
```

On Linux, use `.venv/bin/python` instead. Use a separate environment from the legacy backend: both distributions currently use the name `trading-lab`.
Before repeating a build, remove old files from `dist/`; the installation check expects exactly one wheel.

## Packaging

Install the feature packages from `src/` and the root `guardrails/` package.
The standalone settings module is also included. No installed CLI command is registered yet.
Runtime dependencies, CLI behavior, and configuration loading arrive with later migration PRs.
Source distributions include configuration templates and migration/test sources, but exclude legacy backups and generated results.

## PR checks

`Migration CI` runs for PRs targeting main, pushes to main, and manual dispatches:

- Static checks: Ruff lint and formatting for the new structure only.
- Type checks: strict mypy checks for the new structure only.
- Package installation (ubuntu-latest / windows-latest): build source and wheel distributions, install the wheel in a fresh virtual environment, and import all feature modules from outside the checkout.

Current implementation files and component test files are placeholders. Passing these checks verifies the development and packaging foundation, not trading correctness.
DB integration, YAML validation, CLI smoke tests, component tests, and representative backtest tests will be added alongside their implementations. Placeholder tests are not reported as passing tests.

After the workflow has run successfully, configure the four job checks as required checks for main in GitHub Settings > Rules > Rulesets (or branch protection). A workflow alone does not block merging. Review requirements are a separate repository setting.
