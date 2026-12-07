# ASFC documentation

## Start here

- [Research workflow](guides/research-workflow.md): installation, local `.env`,
  PostgreSQL, migrations, data acquisition, CLI execution and full validation.
- [Strategy comparison](research/strategy-comparison.md): final audited experiment,
  controlled comparisons, per-version distributions and four family reviews.
- [Final validation record](research/final-validation.md): scope, data/code
  fingerprints, checks performed and reproducible evidence locations.

## Implementation and use

| Guide | Purpose |
|---|---|
| [CLI](guides/cli.md) | Entry points, dotenv precedence, output and exit codes |
| [Configuration](guides/configuration.md) | Shared settings, per-run YAML and guardrails |
| [Data/database](guides/data-database.md) | ASFC schema, collection, validation and transactions |
| [Indicators](guides/indicators.md) | RSI, EMA, MACD and Bollinger calculations |
| [Strategies](guides/strategies.md) | All 18 versions, protection, locks, skips and sizing |
| [Engine](guides/engine-rsi-v1.md) | Execution, costs, funding, liquidation and accounting |
| [Risk metrics](guides/risk-metrics.md) | Volatility, Sharpe, exposure, liquidation rate and R |
| [Reporting](guides/reporting.md) | Ten-file bundles, metric definitions and provenance |
| [Development](guides/development.md) | Local checks, packaging and CI responsibilities |

## Protocol and provenance

- [Validation protocol](migrations/validation-protocol.md): full-period assumptions,
  comparison rules and differences from real exchange execution.
- [Runtime scope audit](migrations/runtime-scope-audit.md): included/excluded
  experiments and superseded validation history.
- [Configuration inventory](migrations/backtest-config-map.json): 1,000 canonical
  configurations and small provenance parts. Current counts are RSI 286, MACD 114,
  RSI+MACD 159 and Bollinger 441.

Generated outputs and historical local presentations/reports are separate from
these committed documents. Full research parity needs the retained legacy source
in a repository checkout; the installed runtime does not import it. Legacy removal
and a subsequent release remain separate work after this validation/documentation stage.
<!-- Preserve backend/ and backend_dev/ until the separately approved removal stage. -->
