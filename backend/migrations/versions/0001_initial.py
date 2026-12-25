"""Initial ServicePulse schema and reference locations.

Revision ID: 0001_initial
Revises:
Create Date: 2026-03-29
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LOCATIONS = [
    {"slug": "mayfair", "name": "Mayfair", "capacity": 120, "timezone": "Europe/London"},
    {"slug": "soho", "name": "Soho", "capacity": 85, "timezone": "Europe/London"},
    {"slug": "chelsea", "name": "Chelsea", "capacity": 65, "timezone": "Europe/London"},
]


def upgrade() -> None:
    locations = op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(length=64), nullable=False, unique=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
    )
    op.bulk_insert(locations, LOCATIONS)

    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="toast"),
        sa.Column("external_id", sa.String(length=160), nullable=False),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("placed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("service", sa.String(length=16), nullable=False),
        sa.Column("covers", sa.Integer(), nullable=False),
        sa.Column("gross_sales", sa.Numeric(12, 2), nullable=False),
        sa.Column("discounts", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("tax", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("tips", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="completed"),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="GBP"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("provider", "external_id", name="uq_orders_provider_external_id"),
    )
    op.create_index("ix_orders_business_date", "orders", ["business_date"])
    op.create_index("ix_orders_location_id", "orders", ["location_id"])

    op.create_table(
        "refunds",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="toast"),
        sa.Column("external_id", sa.String(length=160), nullable=False),
        sa.Column(
            "order_id",
            sa.Integer(),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.UniqueConstraint("provider", "external_id", name="uq_refunds_provider_external_id"),
    )
    op.create_index("ix_refunds_order_id", "refunds", ["order_id"])
    op.create_index("ix_refunds_business_date", "refunds", ["business_date"])

    op.create_table(
        "reservations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="opentable"),
        sa.Column("external_id", sa.String(length=160), nullable=False),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("service", sa.String(length=16), nullable=False),
        sa.Column("reserved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("party_size", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("provider", "external_id", name="uq_reservations_provider_external_id"),
    )
    op.create_index("ix_reservations_business_date", "reservations", ["business_date"])
    op.create_index("ix_reservations_location_id", "reservations", ["location_id"])

    op.create_table(
        "ad_performance",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="google_ads"),
        sa.Column("campaign_id", sa.String(length=160), nullable=False),
        sa.Column("campaign_name", sa.String(length=255), nullable=False),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("impressions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("clicks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("spend", sa.Numeric(12, 2), nullable=False),
        sa.Column("attributed_revenue", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="GBP"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "provider",
            "campaign_id",
            "business_date",
            name="uq_ad_performance_provider_campaign_date",
        ),
    )
    op.create_index("ix_ad_performance_business_date", "ad_performance", ["business_date"])
    op.create_index("ix_ad_performance_location_id", "ad_performance", ["location_id"])

    op.create_table(
        "sync_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_group_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("trigger", sa.String(length=16), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("records_fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_upserted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pages_fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
    )
    op.create_index("ix_sync_runs_run_group_id", "sync_runs", ["run_group_id"])
    op.create_index("ix_sync_runs_provider_date", "sync_runs", ["provider", "business_date"])

    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("rule_key", sa.String(length=64), nullable=False),
        sa.Column("scope_key", sa.String(length=64), nullable=False),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=True),
        sa.Column("business_date", sa.Date(), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("metric", sa.String(length=64), nullable=False),
        sa.Column("observed_value", sa.Numeric(16, 4), nullable=True),
        sa.Column("threshold", sa.Numeric(16, 4), nullable=True),
        sa.Column("unit", sa.String(length=16), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "rule_key", "scope_key", "business_date", name="uq_alerts_rule_scope_date"
        ),
    )
    op.create_index("ix_alerts_business_date", "alerts", ["business_date"])

    op.create_table(
        "daily_reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("business_date", sa.Date(), nullable=False, unique=True),
        sa.Column(
            "generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("required_sources", sa.JSON(), nullable=False),
        sa.Column("successful_sources", sa.JSON(), nullable=False),
        sa.Column("missing_sources", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    op.create_table(
        "daily_report_statements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "report_id",
            sa.Integer(),
            sa.ForeignKey("daily_reports.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("metric_key", sa.String(length=64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("metric_value", sa.Numeric(18, 4), nullable=True),
        sa.Column("metric_unit", sa.String(length=16), nullable=True),
    )
    op.create_index(
        "ix_daily_report_statements_report_id", "daily_report_statements", ["report_id"]
    )

    op.create_table(
        "pipeline_locks",
        sa.Column("name", sa.String(length=64), primary_key=True),
        sa.Column("owner", sa.String(length=64), nullable=False),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("pipeline_locks")
    op.drop_index("ix_daily_report_statements_report_id", table_name="daily_report_statements")
    op.drop_table("daily_report_statements")
    op.drop_table("daily_reports")
    op.drop_index("ix_alerts_business_date", table_name="alerts")
    op.drop_table("alerts")
    op.drop_index("ix_sync_runs_provider_date", table_name="sync_runs")
    op.drop_index("ix_sync_runs_run_group_id", table_name="sync_runs")
    op.drop_table("sync_runs")
    op.drop_index("ix_ad_performance_location_id", table_name="ad_performance")
    op.drop_index("ix_ad_performance_business_date", table_name="ad_performance")
    op.drop_table("ad_performance")
    op.drop_index("ix_reservations_location_id", table_name="reservations")
    op.drop_index("ix_reservations_business_date", table_name="reservations")
    op.drop_table("reservations")
    op.drop_index("ix_refunds_business_date", table_name="refunds")
    op.drop_index("ix_refunds_order_id", table_name="refunds")
    op.drop_table("refunds")
    op.drop_index("ix_orders_location_id", table_name="orders")
    op.drop_index("ix_orders_business_date", table_name="orders")
    op.drop_table("orders")
    op.drop_table("locations")
