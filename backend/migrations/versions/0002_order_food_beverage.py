"""Add nullable food and beverage sales to orders.

Revision ID: 0002_food_beverage
Revises: 0001_initial
Create Date: 2026-12-27
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_food_beverage"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("food_sales", sa.Numeric(12, 2), nullable=True))
    op.add_column("orders", sa.Column("beverage_sales", sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "beverage_sales")
    op.drop_column("orders", "food_sales")
