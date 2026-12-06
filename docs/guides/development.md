# Migration development and CI

The root project is a migration scaffold. It does not yet run backtests.
<!-- Migration in progress: do not modify backend/ or backend_dev/. Keep them unchanged until migration is approved. -->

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

On Linux, use `.venv/bin/python` instead. The distribution name is `asfc`, version `0.0.2`. Use the root virtual environment for migration development.
The installation check selects exactly one wheel matching the current project name and version in `dist/`.

## Packaging

Install the feature packages from `src/` and the root `guardrails/` package.
The standalone settings module is also included. No installed CLI command is registered yet.
Runtime dependencies are declared now for the planned features. CLI behavior and configuration loading arrive with later migration PRs. A future `asfc` command can be registered separately; the distribution name does not create a command automatically.
Source distributions include configuration templates and migration/test sources, and exclude generated results.

## PR checks

`Migration CI` runs for PRs targeting main, pushes to main, and manual dispatches:

- Static checks: Ruff lint and formatting for the new structure only.
- Type checks: strict mypy checks for the new structure only.
- Package installation (ubuntu-latest / windows-latest): build source and wheel distributions, install the wheel in a fresh virtual environment, and import all feature modules and runtime dependencies from outside the checkout, verify the distribution version, and run pip check. Both module paths and the environment prefix are resolved before comparison to support Windows short paths.

Guardrails, configuration loading, data access, indicators, the common engine, and all 18 strategy versions are implemented. CLI and reporting entry points remain migration work. Passing the current checks does not establish correctness on the full historical research dataset.
Guardrails and YAML configuration tests now run in CI; see [configuration.md](configuration.md). Data validation and PostgreSQL integration checks now run as **Data and PostgreSQL**; see [data-database.md](data-database.md). Indicators now run as **Indicator calculations**; see [indicators.md](indicators.md). The **Engine and strategies** jobs validate the common engine and all 18 strategy versions on Ubuntu and Windows, including offline one-month YAML result roundtrips; see [strategies.md](strategies.md). CLI smoke tests and complete report outputs will follow. Placeholder tests are not reported as passing tests.

After the workflow has run successfully, configure the job checks as required checks for main in GitHub Settings > Rules > Rulesets (or branch protection). A workflow alone does not block merging. Review requirements are a separate repository setting.
