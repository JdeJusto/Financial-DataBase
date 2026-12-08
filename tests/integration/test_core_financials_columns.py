"""Integration checks for the v0.5.0 core_financials columns.

Requires a live PostgreSQL test database with all migrations applied.
"""

from sqlalchemy import text

NEW_FIELDS = (
    "advertising_expense",
    "research_development",
    "sga",
    "depreciation_amortization",
    "long_term_debt",
    "investing_cash_flow",
    "financing_cash_flow",
    "eps_diluted",
    "eps_basic",
    "aoci",
    "comprehensive_income",
    "operating_lease_rou_asset",
    "operating_lease_liability",
    "income_taxes_paid",
    "goodwill",
    "deferred_tax_expense",
    "deferred_tax_liabilities",
    "deferred_tax_assets",
    "common_stock",
    "shares_issued",
    "interest_paid",
    "share_based_compensation",
)


def test_core_financials_has_all_new_columns(db_session):
    result = db_session.execute(
        text(
            """
            SELECT attname FROM pg_attribute
            WHERE attrelid = 'core_financials'::regclass
              AND attnum > 0 AND NOT attisdropped
            """
        )
    )
    columns = {row[0] for row in result.fetchall()}

    for field in NEW_FIELDS:
        assert field in columns, field
        # Every monetary field also carries a USD-converted variant; a share
        # count is not FX-converted.
        if field != "shares_issued":
            assert f"{field}_usd" in columns, field


def test_concept_normalization_has_expense_line_mappings(db_session):
    result = db_session.execute(
        text(
            """
            SELECT field FROM concept_normalization
            WHERE concept IN ('AdvertisingExpense', 'MarketingExpense',
                              'SellingAndMarketingExpense')
            """
        )
    )
    fields = {row[0] for row in result.fetchall()}
    assert fields == {"advertising_expense"}
