"""Create independent ASFC data tables; never modify previous project tables.

Revision ID: asfc_0001
Revises: None
"""

import sqlalchemy as sa
from alembic import op

revision = "asfc_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "asfc_markets",
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("market_type", sa.String(16), nullable=False),
        sa.PrimaryKeyConstraint("symbol", name="pk_asfc_markets"),
        sa.CheckConstraint(
            "(symbol = 'BTC/USDT' AND market_type = 'spot') OR "
            "(symbol = 'BTC/USDT:USDT' AND market_type = 'perpetual')",
            name="ck_asfc_markets_supported_market",
        ),
    )
    op.create_table(
        "asfc_candles",
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("time", sa.DateTime(timezone=True), nullable=False),
        *(
            sa.Column(name, sa.Numeric(), nullable=False)
            for name in ("open", "high", "low", "close", "volume")
        ),
        sa.PrimaryKeyConstraint("symbol", "time", name="pk_asfc_candles"),
        sa.ForeignKeyConstraint(["symbol"], ["asfc_markets.symbol"], name="fk_asfc_candles_symbol"),
        sa.CheckConstraint(
            "open > 0 AND high > 0 AND low > 0 AND close > 0 AND volume >= 0 "
            "AND low <= open AND low <= close AND high >= open AND high >= close",
            name="ck_asfc_candles_ohlcv",
        ),
        sa.CheckConstraint(
            " AND ".join(
                f"{c} > '-Infinity'::numeric AND {c} < 'Infinity'::numeric"
                for c in ("open", "high", "low", "close", "volume")
            ),
            name="ck_asfc_candles_finite",
        ),
        sa.CheckConstraint(
            "date_trunc('hour', time AT TIME ZONE 'UTC') = time AT TIME ZONE 'UTC'",
            name="ck_asfc_candles_hourly",
        ),
    )
    op.create_table(
        "asfc_funding_rates",
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rate", sa.Numeric(), nullable=False),
        sa.Column("mark_price", sa.Numeric(), nullable=True),
        sa.Column("source", sa.String(256), nullable=False),
        sa.PrimaryKeyConstraint("symbol", "time", name="pk_asfc_funding_rates"),
        sa.ForeignKeyConstraint(
            ["symbol"], ["asfc_markets.symbol"], name="fk_asfc_funding_rates_symbol"
        ),
        sa.CheckConstraint("symbol = 'BTC/USDT:USDT'", name="ck_asfc_funding_rates_perpetual"),
        sa.CheckConstraint(
            "rate > '-Infinity'::numeric AND rate < 'Infinity'::numeric "
            "AND (mark_price IS NULL OR (mark_price > 0 AND mark_price < 'Infinity'::numeric))",
            name="ck_asfc_funding_rates_finite",
        ),
        sa.CheckConstraint("length(trim(source)) > 0", name="ck_asfc_funding_rates_source"),
    )


def downgrade() -> None:
    # Explicit downgrade removes ASFC data only; never run it automatically.
    op.drop_table("asfc_funding_rates")
    op.drop_table("asfc_candles")
    op.drop_table("asfc_markets")
