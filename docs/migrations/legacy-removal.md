# Legacy removal and validation modes

The production runtime and research jobs no longer depend on `backend/`,
`backend_dev/` or `trading_lab`. The pre-removal source and numerical-parity workflow
remain available in Git at revision `6294016a`. Historical configuration-map source
paths and SHA-256 values are retained as provenance labels; no current tool opens
those deleted source paths.

## Removed and retained responsibilities

- Removed 1,407 tracked legacy files, the live reference-engine bridge, migration
  discovery/generators and supplemental legacy diagnostic executor.
- Kept the production engine, all 18 versions, all 1,000 YAMLs, ASFC schema/data
  APIs, CLI, report exporters and the compact comparison/validation documents.
- Kept numeric canonicalization and research policy in `report_jobs/protocol.py`.
- Current inventory auditing validates the actual committed YAML set, profile and
  selected version policy without old code or optional historical report files.
- Current batches and analyses use schema 4 `report_integrity`, not legacy parity.
- Removed unused direct NumPy, pandas and Typer dependencies. The CLI uses argparse;
  numerical code uses Decimal and report export uses openpyxl.
- Ignored local leftovers from the two removed directories were moved to
  `outputs/legacy-archive/`. They are not runtime inputs and are not committed.
  PostgreSQL data volumes and other local report/output directories were not removed.

## Historical evidence versus current audits

| Mode | Meaning | Source/evidence |
|---|---|---|
| Schema 3 migration parity | New implementation compared with the declared retained reference on identical inputs | Archived 1,000-case result and source at `6294016a` |
| Schema 4 report integrity | Current engine outputs pass identity/checksum/accounting/data audits | New execution directory; no old engine imports |

The old full verdict is not erased, recalculated or silently promoted. Its source
and validator hashes describe the earlier workflow. Old output directories cannot
be resumed as schema 4, and old analyses cannot be published by the current
summarizer. For historical parity reproduction, use a separate checkout at the
pre-removal revision and follow that revision's instructions with a new output
root. Do not copy retired implementation code back into the current runtime.

The current [protocol](validation-protocol.md) and
[workflow](../guides/research-workflow.md) describe independent production execution.
Current integrity audits alone do not prove algorithmic correctness; deterministic
engine/indicator/strategy tests and the preserved numerical comparison provide
separate evidence. Real-exchange modeling limits still apply.

## CI and packaging

The **Research configuration and report audits** check replaces
**Configuration migration and parity**. CI verifies canonical research scope,
report binding/cache safety and absence of retired imports/trees. If required-check
rules still name the old check, replace that selection with the new check name.
Clean wheel verification rejects importable retired packages and executes a
synthetic backtest plus all ten report exporters in an isolated environment.

## Removal verification

- All 1,000 canonical YAMLs pass the independent inventory/profile audit with zero errors.
- 671 offline tests passed; 18 integration/network tests were deselected.
- Ruff lint/format and strict mypy passed (111 source files).
- A clean wheel verified 57 project modules and 9 dependency imports, rejected
  importable retired packages, passed both CLI entry points, and ran a real
  synthetic engine-to-ten-file-report smoke without the removed dependencies.
- All 18 strategy versions completed full-period representative BTC backtests,
  schema-4 audits and summary publication with zero errors. This is a selected
  18-case post-removal check, not a new full 1,000-case execution verdict.
- Each of those 18 results exactly matches its saved pre-removal production result:
  requested/effective configuration, complete summary, trades, fills, hourly equity,
  daily statistics, diagnostics and data-quality fields. This is saved-result
  regression, not execution of a removed reference engine.
- The production source fingerprint and 1,000 YAML identities are unchanged.
- The archived 1,000-case schema-3 verdict remains byte-identical; current analysis
  rejects its output directory before writing files.

Final selected evidence is under `outputs/legacy-removal-verified/`; detailed
checks and baseline comparisons are under `outputs/legacy-removal/`. These remain
ignored. The PostgreSQL dataset/volume and existing report outputs were preserved.
No remote CI result is claimed by this local verification record.

Production SHA-256: `c785a5c547750f6f07b93b60a803d460c9ae12b7e13a189c1c6c2563a973f3cc`.

Current schema-4 auditor SHA-256: `19732fd8e10d4f0dc12542efb7ceecd843c0235f533c8b65527f6b7fe53384bf`.
