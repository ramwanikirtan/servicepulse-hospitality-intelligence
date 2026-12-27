from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from app.core.config import get_settings
from sqlalchemy import create_engine, inspect, text


def test_food_beverage_migration_preserves_existing_orders_as_unknown(
    tmp_path: Path, monkeypatch
) -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    db_path = tmp_path / "migration.db"
    url = f"sqlite+pysqlite:///{db_path.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    config = Config()
    config.set_main_option("script_location", str(backend_dir / "migrations"))
    engine = create_engine(url)
    try:
        command.upgrade(config, "0001_initial")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO orders ("
                    "provider, external_id, location_id, business_date, placed_at, service, "
                    "covers, gross_sales, discounts, tax, tips, status, currency"
                    ") VALUES ("
                    "'toast', 'legacy-1', "
                    "(SELECT id FROM locations WHERE slug = 'soho'), "
                    "'2026-03-28', '2026-03-28 12:00:00', 'lunch', 2, "
                    "120.00, 10.00, 24.00, 5.00, 'completed', 'GBP'"
                    ")"
                )
            )

        command.upgrade(config, "0002_food_beverage")
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT gross_sales, food_sales, beverage_sales "
                    "FROM orders WHERE external_id = 'legacy-1'"
                )
            ).one()
            assert Decimal(str(row.gross_sales)) == Decimal("120.00")
            assert row.food_sales is None
            assert row.beverage_sales is None

        command.downgrade(config, "0001_initial")
        columns = {column["name"] for column in inspect(engine).get_columns("orders")}
        assert "gross_sales" in columns
        assert "food_sales" not in columns
        assert "beverage_sales" not in columns
    finally:
        engine.dispose()
        get_settings.cache_clear()
