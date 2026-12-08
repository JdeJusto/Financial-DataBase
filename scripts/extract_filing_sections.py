"""Extract Item sections from 10-K/20-F filings into filing_sections.

Pilot scope: a ticker sample (default 50 S&P 500 names), latest 10-K or 20-F
per ticker. Reads the filing identity from the database (accession, CIK, form,
filing date), fetches the primary document from EDGAR with edgartools and
persists the cached document plus the extracted sections.

Usage:
    uv run python -m scripts.extract_filing_sections --limit 5
    uv run python -m scripts.extract_filing_sections --tickers AAPL MSFT KO
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import sys

logger = logging.getLogger(__name__)

SAMPLE = [
    "AAPL", "MSFT", "GOOGL", "META", "AMZN",
    "JPM", "BAC", "WFC", "GS", "MS",
    "XOM", "CVX", "COP", "SLB", "OXY",
    "JNJ", "PFE", "MRK", "ABBV", "LLY",
    "WMT", "COST", "TGT", "HD", "LOW",
    "KO", "PEP", "PG", "CL", "KMB",
    "CAT", "DE", "HON", "GE", "MMM",
    "DUK", "NEE", "SO", "AEP", "EXC",
    "AMT", "PLD", "CCI", "EQIX", "SPG",
    "DIS", "NFLX", "CMCSA", "VZ", "T",
]  # fmt: skip


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tickers", nargs="*", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--database-url", default=None)
    parser.add_argument(
        "--identity",
        default=os.environ.get("SEC_USER_AGENT", ""),
        help="SEC User-Agent identity (default: SEC_USER_AGENT)",
    )
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args(argv)


def _dashed_accession(accession: str) -> str:
    """SEC accession with dashes (EDGAR URLs/edgartools expect 10-2-6).

    ``filings.accession_number`` is stored without dashes, so the DB keep its
    own format for joins while EDGAR receives the canonical one.
    """
    digits = accession.replace("-", "")
    if len(digits) != 18:
        return accession
    return f"{digits[:10]}-{digits[10:12]}-{digits[12:]}"


def _target_filings(conn, tickers: list[str]) -> list[dict]:
    """Latest 10-K/20-F per ticker, from the filings table."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT ON (upper(cl.ticker))
                   upper(cl.ticker) AS ticker,
                   c.legal_name AS company,
                   ci.identifier_value AS cik,
                   fi.form, fi.filing_date, fi.accession_number
            FROM company_listings cl
            JOIN companies c ON c.id = cl.company_id
            JOIN company_identifiers ci
              ON ci.company_id = c.id AND ci.identifier_type = 'CIK'
            JOIN filings fi ON fi.company_id = c.id
            WHERE upper(cl.ticker) = ANY(%s)
              AND cl.is_active
              AND fi.form IN ('10-K', '20-F')
            ORDER BY upper(cl.ticker), fi.filing_date DESC
            """,
            ([t.upper() for t in tickers],),
        )
        return [dict(row) for row in cur.fetchall()]


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO)
    if not args.identity:
        print(
            "error: no SEC identity. Set SEC_USER_AGENT (a real contact) or pass --identity.",
            file=sys.stderr,
        )
        return 2

    import psycopg

    from financial_database.db.repositories.filing_section_repository import (
        FilingSectionRepository,
    )
    from financial_database.providers.sec.filing_sections import extract_sections

    tickers = args.tickers or SAMPLE
    if args.limit:
        tickers = tickers[: args.limit]

    url = args.database_url or os.environ.get(
        "DATABASE_URL", "postgresql://financial:test@localhost:5432/financial_database"
    )
    conn = psycopg.connect(url, row_factory=psycopg.rows.dict_row)
    repo = FilingSectionRepository(conn)
    processed = failed = 0
    try:
        targets = _target_filings(conn, tickers)
        logger.info("%d filings to process", len(targets))
        for target in targets:
            ticker = target["ticker"]
            try:
                html, filing_url, sections = extract_sections(
                    cik=target["cik"],
                    company=target["company"],
                    form=target["form"],
                    filing_date=str(target["filing_date"]),
                    accession_number=_dashed_accession(target["accession_number"]),
                    identity=args.identity,
                )
                repo.upsert_document(
                    accession_number=target["accession_number"],
                    cik=target["cik"],
                    form=target["form"],
                    filing_date=str(target["filing_date"]),
                    primary_document_url=filing_url,
                    raw_text=None,  # sections are stored; the full text is large
                    raw_html_hash=hashlib.sha256(html.encode("utf-8")).hexdigest(),
                    byte_size=len(html.encode("utf-8")),
                )
                repo.replace_sections(target["accession_number"], sections)
                conn.commit()
                processed += 1
                logger.info(
                    "%s (%s): %d sections %s",
                    ticker,
                    target["form"],
                    len(sections),
                    sorted(s.section_key for s in sections),
                )
            except Exception as exc:  # noqa: BLE001 — one filing must not stop the pilot
                conn.rollback()
                failed += 1
                logger.warning("%s: failed: %s: %s", ticker, type(exc).__name__, exc)
    finally:
        conn.close()
    print(f"done: {processed} processed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
