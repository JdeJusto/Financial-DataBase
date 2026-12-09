"""Integration checks for seeded delisted S&P 500 constituents.

Read-only: the assertions only run when the delisted seed is present, so a
fresh CI database skips them instead of failing.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text


def _delisted_count(db_session) -> int:
    return int(
        db_session.execute(
            text("SELECT count(*) FROM companies WHERE delisted_at IS NOT NULL")
        ).scalar()
        or 0
    )


@pytest.fixture()
def seeded(db_session):
    if _delisted_count(db_session) == 0:
        pytest.skip("delisted constituents not seeded in this database")


def test_delisted_companies_are_linked_and_have_facts(db_session, seeded):
    rows = db_session.execute(
        text(
            """
            SELECT c.id, c.legal_name, c.delisted_at,
                   (SELECT count(*) FROM financial_facts f
                    WHERE f.company_id = c.id) AS facts,
                   (SELECT count(*) FROM company_identifiers ci
                    WHERE ci.company_id = c.id
                      AND ci.identifier_type = 'CIK') AS ciks
            FROM companies c
            WHERE c.delisted_at IS NOT NULL
              AND EXISTS (SELECT 1 FROM sp500_constituents s
                          WHERE s.company_id = c.id)
            """
        )
    ).fetchall()

    assert rows, "seeded delisted companies must be linked to the index history"
    without_facts = [row.legal_name for row in rows if row.facts == 0]
    without_cik = [row.legal_name for row in rows if row.ciks == 0]
    assert not without_cik, f"delisted companies without a CIK: {without_cik[:5]}"
    assert len(without_facts) <= len(rows) * 0.1, (
        f"too many delisted companies without facts: {without_facts[:5]}"
    )


def test_historical_universe_includes_a_delisted_ticker(db_session, seeded):
    row = db_session.execute(
        text(
            """
            SELECT s.ticker, s.start_date
            FROM sp500_constituents s
            JOIN companies c ON c.id = s.company_id
            WHERE c.delisted_at IS NOT NULL
              AND EXISTS (SELECT 1 FROM financial_facts f
                          WHERE f.company_id = c.id)
            ORDER BY s.start_date
            LIMIT 1
            """
        )
    ).fetchone()

    assert row is not None

    members = db_session.execute(
        text(
            """
            SELECT ticker FROM sp500_constituents
            WHERE start_date <= :as_of
              AND (end_date IS NULL OR end_date > :as_of)
            """
        ),
        {"as_of": row.start_date},
    ).fetchall()
    tickers = {r.ticker.upper() for r in members}
    assert row.ticker.upper() in tickers

    resolved = db_session.execute(
        text(
            """
            SELECT count(*) FROM companies c
            JOIN company_identifiers ci ON ci.company_id = c.id
            WHERE ci.identifier_type = 'TICKER'
              AND UPPER(ci.identifier_value) = :ticker
            """
        ),
        {"ticker": row.ticker.upper()},
    ).scalar()
    assert resolved and resolved >= 1
