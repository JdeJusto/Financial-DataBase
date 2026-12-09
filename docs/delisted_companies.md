# Delisted S&P 500 companies in FDB

## Coverage (v0.7.0)

| Metric | Count |
|---|---:|
| Unique tickers in `sp500_constituents` (1996-2026) | 1,209 |
| Tickers without an active listing | 499 |
| Of those, removed after June 2009 (XBRL era) | 231 |
| Historical tickers resolved to a CIK and ingested | 179 |
| Unique companies behind those tickers | 173 |
| Companies created | 138 |
| Existing companies linked (renamed issuers) | 41 |
| Companies flagged `delisted_at` | 125 |
| Delisted with ≥ 10 facts | 123 |
| Delisted without companyfacts | 2 |
| `sp500_constituents` rows linked to a company | 938 |
| Delisted companies present in `core_financials` | 122 |

The two gaps are `CVC` (CSC Holdings LLC) and `MIL` (Millipore Corp):
EDGAR has no `companyfacts` payload for those CIKs, so they are created and
linked but have no facts.

## Why 179 and not 500-700

`sp500_constituents` has 499 tickers that no longer have an active listing,
but XBRL only starts in June 2009. Only **231** of those left the index after
that date; the rest (Lehman, Enron, WorldCom, ...) have no machine-readable
financial statements and would add a company row with zero facts.

From those 231, 179 could be resolved to a CIK with confidence:

- **127** from archived snapshots of SEC `company_tickers.json`
  (Wayback Machine, 2017-2026). The ticker was active in the snapshot nearest
  to its index removal, which also disambiguates reused tickers.
- **52** from Wikipedia's *Historical components of the S&P 500* removed
  company names, matched against SEC's `cik-lookup-data.txt` with an exact
  normalized company name and a 10-K/10-Q after June 2009.

The remaining tickers were skipped on purpose: pre-2009 delistings (no XBRL),
ambiguous names, or tickers reused by a different company after delisting.

## Method

`scripts/fetch_delisted_companies.py` reads `data/delisted_cik_map.csv` and,
for each ticker:

1. skips it when an active listing already exists (ticker reuse is never
   linked to the wrong company);
2. reuses the company when its CIK is already in FDB (renamed issuers such as
   `ABC` → Cencora or `ANTM` → Elevance are linked, never duplicated);
3. otherwise creates the company with the legal name from EDGAR submissions;
4. flags it delisted when its last 10-K/10-Q/20-F is more than ~13 months old,
   using that filing date as `delisted_at` (acquisition dates are not in EDGAR);
5. links every `sp500_constituents` interval to the company;
6. imports submissions and companyfacts through the normal SEC importer.

No listing is created because the historical exchange is unknown, and
inventing it would violate the project's data rules. Instead the old ticker is
stored as a `TICKER` identifier, which is what Value Investing uses to resolve
a ticker to a CIK. `scripts/load_sp500_historical.py` now falls back to those
identifiers and preserves an existing `company_id` when a ticker has no
listing, so reloading the membership CSV cannot wipe these links.

## Limitations

- **No prices.** Delisted issuers have fundamentals but no price data. A
  backtest can evaluate their signals but cannot compute returns without a
  paid source (EODHD, Polygon, ...). Yahoo stops serving most delisted symbols.
- **XBRL only since 2009.** Earlier constituents have no usable data.
- **`delisted_at` is a proxy.** It is the last operating filing, not the
  acquisition date. Companies that still file (removed from the index but
  still public) keep `delisted_at = NULL`.
- **Ticker reuse.** 2017+ mappings are date-aware; pre-2017 ones rely on an
  exact name match, so a reused ticker could in theory be misassigned.
- **No exchange.** Listings are not created for delisted companies.

## Reproduce

```bash
export SEC_USER_AGENT="FinancialDataBase/1.0 you@example.com"
uv run python -m scripts.fetch_delisted_companies --dry-run --limit 10
uv run python -m scripts.fetch_delisted_companies --refresh-core
```

The second run is idempotent: companies are keyed by CIK and facts use the
same upserts as the daily sync.
