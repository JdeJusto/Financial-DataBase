"""Unit tests for migration runner."""

from pathlib import Path

import pytest


class TestMigrationDiscovery:
    """Test that migrations can be discovered."""

    def test_migrations_dir_exists(self):
        """Test that migrations directory exists."""
        migrations_dir = Path(__file__).parent.parent.parent / "db" / "migrations"
        assert migrations_dir.exists()

    def test_has_28_migrations(self):
        """Test that we have exactly 28 migrations."""
        migrations_dir = Path(__file__).parent.parent.parent / "db" / "migrations"
        sql_files = list(migrations_dir.glob("*.sql"))
        assert len(sql_files) == 28

    def test_migrations_are_numbered(self):
        """Test that all migrations are properly numbered."""
        migrations_dir = Path(__file__).parent.parent.parent / "db" / "migrations"
        sql_files = list(migrations_dir.glob("*.sql"))
        names = [f.stem for f in sql_files]
        for name in names:
            # Should start with 4-digit number
            assert name[:4].isdigit(), f"Migration {name} not properly numbered"

    def test_migration_order(self):
        """Test that migrations are in correct order."""
        migrations_dir = Path(__file__).parent.parent.parent / "db" / "migrations"
        sql_files = sorted(migrations_dir.glob("*.sql"))
        names = [f.stem for f in sql_files]

        expected = [
            "0001_extensions",
            "0002_data_providers",
            "0003_exchanges",
            "0004_companies",
            "0005_company_identifiers",
            "0006_company_listings",
            "0007_filings",
            "0008_financial_facts",
            "0009_prices",
            "0010_dividends",
            "0011_splits",
            "0012_raw_documents",
            "0013_import_runs",
            "0014_indexes",
            "0015_sec_provider_seed",
            "0016_fix_duplicate_listings",
            "0017_fix_filings_nullable_period",
            "0018_add_namespace_frame_to_financial_facts",
            "0019_fix_financial_facts_dedup",
            "0020_extend_financial_facts_columns",
            "0021_import_runs_company_id",
            "0022_normalization_v0.2",
            "0023_equity_nci_alias",
            "0024_currency_0_3_0",
            "0025_point_in_time_0_4_0",
            "0026_company_last_synced_at",
            "0027_core_financials_0_5_0",
            "0028_filing_sections_0_6_0",
        ]
        assert names == expected

    def test_company_sync_timestamp_migration_is_idempotent(self):
        """The sync timestamp column is safe to add to existing databases."""
        migrations_dir = Path(__file__).parent.parent.parent / "db" / "migrations"
        migration = (migrations_dir / "0026_company_last_synced_at.sql").read_text(
            encoding="utf-8"
        )

        assert "ALTER TABLE companies" in migration
        assert "ADD COLUMN IF NOT EXISTS last_synced_at TIMESTAMPTZ" in migration


class TestMigrationRunner:
    """Test migration runner functions."""

    def test_find_project_root(self):
        """Test that find_project_root works."""
        from financial_database.db.migrations.runner import find_project_root

        root = find_project_root()
        # The project root can be either "financial-database" or "Financial-DataBase" depending on case
        assert root.name.lower() == "financial-database"
        assert (root / "pyproject.toml").exists()

    def test_get_migration_files(self):
        """Test getting migration files."""
        from financial_database.db.migrations.runner import get_migration_files

        files = get_migration_files()
        assert len(files) == 28
        assert all(isinstance(f, tuple) and len(f) == 2 for f in files)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
