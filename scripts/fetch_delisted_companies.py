"""Seed delisted S&P 500 constituents and ingest their SEC fundamentals.

The map in ``data/delisted_cik_map.csv`` resolves historical tickers to CIKs
(Wayback snapshots of SEC's ``company_tickers.json`` for 2017+ removals, and
Wikipedia's removed-component names matched against SEC's CIK lookup for
earlier ones). For every row the script:

1. skips tickers that still have an active listing in FDB;
2. reuses the company when the CIK already exists (renamed companies);
3. otherwise creates it with the legal name from EDGAR submissions;
4. marks it delisted when it stopped filing (``delisted_at`` = last filing);
5. links the ``sp500_constituents`` rows to the company;
6. imports submissions + companyfacts through the normal SEC importer.

Idempotent: companies are keyed by CIK, identifiers and facts use the same
upserts as the daily sync, and existing active companies are never modified.

Usage:
    python -m scripts.fetch_delisted_companies --dry-run --limit 10
    python -m scripts.fetch_delisted_companies --limit 10
    python -m scripts.fetch_delisted_companies
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from financial_database.db.connection import get_connection
from financial_database.db.refresh import refresh_core_financials
from financial_database.providers.sec import SECClient, SECImporter
from financial_database.providers.sec.client import SECClientError, SECNotFoundError

DEFAULT_MAP = Path(__file__).resolve().parents[1] / "data" / "delisted_cik_map.csv"
DELISTED_AFTER = timedelta(days=400)
SEC_EDGAR = "SEC EDGAR"


@dataclass(frozen=True)
class MapRow:
    ticker: str
    cik: str
    source: str


@dataclass
class Outcome:
    ticker: str
    cik: str
    action: str
    reason: str = ""


def load_map(path: Path) -> list[MapRow]:
    """Read and validate the ticker -> CIK map (10-digit CIKs, upper tickers)."""
    rows: list[MapRow] = []
    seen: set[str] = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for raw in csv.DictReader(handle):
            ticker = (raw.get("ticker") or "").strip().upper()
            cik = (raw.get("cik") or "").strip().zfill(10)
            source = (raw.get("source") or "").strip()
            if not ticker or not cik.isdigit() or len(cik) != 10:
                raise ValueError(f"invalid map row: {raw!r}")
            if ticker in seen:
                raise ValueError(f"duplicate ticker in map: {ticker}")
            seen.add(ticker)
            rows.append(MapRow(ticker=ticker, cik=cik, source=source))
    return rows


def company_state(last_filing: date | None, today: date) -> tuple[bool, date | None]:
    """Return ``(is_active, delisted_at)`` from the last EDGAR filing date.

    A company that stopped filing more than ~13 months ago is treated as
    delisted, and the last filing date is the best available proxy for the
    delisting date (acquisition dates are not in EDGAR). Companies still
    filing stay active with ``delisted_at = NULL``.
    """
    if last_filing is None:
        return True, None
    if today - last_filing > DELISTED_AFTER:
        return False, last_filing
    return True, None


def _provider_id(cur) -> str:
    cur.execute("SELECT id FROM data_providers WHERE name = %s", (SEC_EDGAR,))
    row = cur.fetchone()
    if row is None:
        raise RuntimeError(f"data provider {SEC_EDGAR!r} is missing")
    return str(row["id"])


def _company_id_by_cik(cur, cik: str) -> str | None:
    cur.execute(
        """SELECT c.id, c.is_active
           FROM companies c
           JOIN company_identifiers ci ON ci.company_id = c.id
           WHERE ci.identifier_type = 'CIK' AND ci.identifier_value = %s
           LIMIT 1""",
        (cik,),
    )
    row = cur.fetchone()
    return str(row["id"]) if row else None


def _has_active_listing(cur, ticker: str) -> bool:
    cur.execute(
        "SELECT 1 FROM company_listings WHERE UPPER(ticker) = %s AND is_active LIMIT 1",
        (ticker,),
    )
    return cur.fetchone() is not None


def _company_has_active_listing(cur, company_id: str) -> bool:
    cur.execute(
        "SELECT 1 FROM company_listings WHERE company_id = %s AND is_active LIMIT 1",
        (company_id,),
    )
    return cur.fetchone() is not None


def _link_constituents(cur, ticker: str, company_id: str) -> int:
    cur.execute(
        """UPDATE sp500_constituents
           SET company_id = %s
           WHERE ticker = %s AND company_id IS DISTINCT FROM %s""",
        (company_id, ticker, company_id),
    )
    return cur.rowcount


def _insert_company(cur, name: str, is_active: bool, delisted_at: date | None) -> str:
    cur.execute(
        """INSERT INTO companies (legal_name, is_active, delisted_at)
           VALUES (%s, %s, %s)
           RETURNING id""",
        (name, is_active, delisted_at),
    )
    return str(cur.fetchone()["id"])


def _insert_identifier(
    cur, company_id: str, kind: str, value: str, provider: str
) -> None:
    cur.execute(
        """INSERT INTO company_identifiers
               (company_id, identifier_type, identifier_value, provider_id, is_primary)
           VALUES (%s, %s, %s, %s, false)
           ON CONFLICT (company_id, identifier_type, provider_id, identifier_value)
           DO NOTHING""",
        (company_id, kind, value, provider),
    )


OPERATING_FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A", "20-F", "20-F/A", "40-F"}


async def _last_filing(client: SECClient, cik: str) -> tuple[str, date | None]:
    """Legal name and last *operating* filing (10-K/10-Q/20-F), not 8-K shells."""
    submissions = await client.get_submissions(cik)
    dates = [
        date.fromisoformat(str(f.filing_date)[:10])
        for f in submissions.filings
        if f.filing_date and f.form in OPERATING_FORMS
    ]
    return submissions.entity_name, max(dates) if dates else None


async def seed(
    rows: list[MapRow],
    *,
    database_url: str | None = None,
    dry_run: bool = False,
    limit: int | None = None,
    no_facts: bool = False,
    no_filings: bool = False,
    refresh_core: bool = False,
) -> list[Outcome]:
    if database_url:
        os.environ["DATABASE_URL"] = database_url
    conn = get_connection()
    client = SECClient()
    importer = SECImporter(conn, client)
    outcomes: list[Outcome] = []
    today = datetime.now(tz=UTC).date()
    try:
        with conn.cursor() as cur:
            provider = _provider_id(cur)
        conn.commit()

        for index, row in enumerate(rows):
            if limit is not None and index >= limit:
                break
            with conn.cursor() as cur:
                if _has_active_listing(cur, row.ticker):
                    outcomes.append(
                        Outcome(row.ticker, row.cik, "skipped", "active listing")
                    )
                    continue
                company_id = _company_id_by_cik(cur, row.cik)
            conn.commit()

            try:
                name, last_filing = await _last_filing(client, row.cik)
            except (SECNotFoundError, SECClientError) as exc:
                outcomes.append(Outcome(row.ticker, row.cik, "failed", str(exc)[:120]))
                continue

            is_active, delisted_at = company_state(last_filing, today)
            if company_id:
                action = "linked"
                if not dry_run:
                    with conn.cursor() as cur:
                        already_active = _company_has_active_listing(cur, company_id)
                    if not already_active and delisted_at is not None:
                        with conn.cursor() as cur:
                            cur.execute(
                                """UPDATE companies
                                   SET is_active = false, delisted_at = %s, updated_at = now()
                                   WHERE id = %s AND delisted_at IS NULL""",
                                (delisted_at, company_id),
                            )
                        conn.commit()
            elif dry_run:
                action = "would-create"
            else:
                with conn.cursor() as cur:
                    company_id = _insert_company(cur, name, is_active, delisted_at)
                    _insert_identifier(cur, company_id, "CIK", row.cik, provider)
                    _insert_identifier(cur, company_id, "TICKER", row.ticker, provider)
                conn.commit()
                action = "created"

            with conn.cursor() as cur:
                _link_constituents(cur, row.ticker, company_id)
            conn.commit()

            if dry_run or (action == "linked" and _already_ingested(conn, company_id)):
                outcomes.append(Outcome(row.ticker, row.cik, action, name))
                continue

            if not dry_run:
                if not no_filings:
                    await importer.run_import_pipeline("sec_submissions", cik=row.cik)
                if not no_facts:
                    await importer.run_import_pipeline("sec_companyfacts", cik=row.cik)
            outcomes.append(Outcome(row.ticker, row.cik, action, name))
        if refresh_core and not dry_run:
            refresh_core_financials(conn)
    finally:
        conn.close()
        await client.close()
    return outcomes


def _already_ingested(conn, company_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT EXISTS (SELECT 1 FROM financial_facts WHERE company_id = %s)",
            (company_id,),
        )
        row = cur.fetchone()
    return bool(row and row["exists"])


def _report(outcomes: list[Outcome]) -> None:
    counts: dict[str, int] = {}
    for outcome in outcomes:
        counts[outcome.action] = counts.get(outcome.action, 0) + 1
        print(
            f"{outcome.action:>12}  {outcome.ticker:<6} {outcome.cik}  {outcome.reason}"
        )
    print("-" * 60)
    for action, count in sorted(counts.items()):
        print(f"{action:>12}: {count}")
    failed = [o for o in outcomes if o.action == "failed"]
    for outcome in failed[:20]:
        print(f"  FAILED {outcome.ticker} ({outcome.cik}): {outcome.reason}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map", type=Path, default=DEFAULT_MAP)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-facts", action="store_true")
    parser.add_argument("--no-filings", action="store_true")
    parser.add_argument(
        "--refresh-core", action="store_true", help="refresh core_financials at the end"
    )
    args = parser.parse_args(argv)

    rows = load_map(args.map)
    print(f"{len(rows)} tickers in the map")
    outcomes = asyncio.run(
        seed(
            rows,
            database_url=args.database_url,
            dry_run=args.dry_run,
            limit=args.limit,
            no_facts=args.no_facts,
            no_filings=args.no_filings,
            refresh_core=args.refresh_core,
        )
    )
    _report(outcomes)
    return 1 if any(o.action == "failed" for o in outcomes) else 0


if __name__ == "__main__":
    raise SystemExit(main())
