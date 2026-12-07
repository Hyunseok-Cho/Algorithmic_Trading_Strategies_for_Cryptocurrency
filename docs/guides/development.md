# Development and CI

The root project runs the complete YAML-to-DB-to-backtest-to-report pipeline.

## Local setup

From the repository root, create a Python 3.12+ virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pytest -m "not integration and not network"
.\.venv\Scripts\python.exe -m build
.\.venv\Scripts\python.exe tests/packaging/check_install.py
```

On Linux, use `.venv/bin/python` instead. The distribution name is `asfc`, version `0.0.2`. Use the root virtual environment for project development.
The installation check selects exactly one wheel matching the current project name and version in `dist/`.

## Packaging

Install the feature packages from `src/` and the root `guardrails/` package.
The standalone settings module is also included. The installed `asfc --config <YAML>` command and `python -m cli` run the DB-to-report pipeline; see [cli.md](cli.md).
Runtime dependencies support the implemented features. CLI behavior is documented in [cli.md](cli.md). The console entry point is explicitly registered in `pyproject.toml`.
Source distributions include configuration templates and migration/test sources, and exclude generated results.

## PR checks

`ASFC CI` runs for PRs targeting main, pushes to main, and manual dispatches:

- Static checks: Ruff lint and formatting for the new structure only.
- Type checks: strict mypy checks for the new structure only.
- Package installation (ubuntu-latest / windows-latest): build source and wheel distributions, install the wheel in a fresh virtual environment, and import all feature modules and runtime dependencies from outside the checkout, verify the distribution version, and run pip check. Both module paths and the environment prefix are resolved before comparison to support Windows short paths.

Guardrails, configuration loading, data access, indicators, the common engine, all 18 strategy versions, report bundles and CLI wiring are implemented. See [research-workflow.md](research-workflow.md) for full historical validation; CI primarily uses deterministic synthetic inputs and a disposable PostgreSQL service.
Guardrails and YAML configuration tests now run in CI; see [configuration.md](configuration.md). Data validation and PostgreSQL integration checks now run as **Data and PostgreSQL**; see [data-database.md](data-database.md). Indicators now run as **Indicator calculations**; see [indicators.md](indicators.md). The **Engine and strategies** jobs validate the common engine and all 18 strategy versions on Ubuntu and Windows, including offline one-month YAML result roundtrips; see [strategies.md](strategies.md). The **Report outputs** jobs validate report bundles and all-version one-month output pipelines on Ubuntu and Windows; see [reporting.md](reporting.md). The **CLI smoke** jobs validate CLI behavior on Ubuntu and Windows. The PostgreSQL job additionally verifies real CLI database-to-report execution. Placeholder tests are not reported as passing tests.

After the workflow has run successfully, configure the job checks as required checks for main in GitHub Settings > Rules > Rulesets (or branch protection). A workflow alone does not block merging. Review requirements are a separate repository setting.

## PostgreSQL integration checks

Use a dedicated disposable test database and set `ASFC_TEST_DATABASE_URL` only in
the test process environment. Never commit that value. Then run:

```powershell
python -m pytest tests/data tests/database tests/cli/test_postgres_cli.py
```

Integration fixtures isolate ASFC schemas and clean up their own objects. Ordinary
offline runs deselect `integration` and `network`; the real-data historical batch
is a different validation layer. Do not equate either layer alone with complete
real-exchange simulation accuracy. Package/CLI checks and the history audit are
described separately in [research-workflow.md](research-workflow.md).

## Research audits after legacy removal

The **Research configuration and report audits** job replaces the retired
**Configuration migration and parity** check. It tests inventory/profile identity,
report integrity, cache provenance and source-tree independence, and runs the
current 1,000-case inventory audit without database or legacy source access.
Update required-check selections if they still name the retired check.
Current batches use schema 4 `report_integrity`; they do not execute old engines.
The archived schema-3 numerical comparison remains separate evidence.
