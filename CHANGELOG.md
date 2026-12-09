# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.7.0] - 2026-12-09

### Added
- **Delisted S&P 500 constituents**: 179 historical tickers resolved to 173
  CIKs, 138 companies created and 41 renamed issuers linked. 125 companies are
  flagged `delisted_at` and 123 have at least 10 facts, imported through the
  normal SEC submissions + companyfacts pipeline.
- **`data/delisted_cik_map.csv`**: auditable ticker -> CIK map. 127 rows come
  from archived SEC `company_tickers.json` snapshots (2017-2026); 52 come from
  Wikipedia's removed-component names matched against SEC's CIK lookup.
- **`scripts/fetch_delisted_companies.py`**: idempotent seeder with
  `--dry-run`, `--limit` and `--refresh-core`; respects the 10 req/s SEC limit.
- **`docs/delisted_companies.md`**: coverage, method, gaps and limitations.

### Changed
- **`load_sp500_historical.py`**: resolves tickers through `TICKER`
  identifiers when there is no listing, and preserves an existing
  `company_id` when reloading the membership CSV.
- **`core_financials`**: now covers 122 delisted companies. The materialized
  view had no `is_active` filter; it was refreshed after the ingest.

### Notes
- **Prices are still missing** for delisted issuers. Backtests can evaluate
  their fundamentals but cannot compute returns without a paid price source.
- XBRL starts in 2009: only 231 of the 499 inactive tickers left the index
  after that date, which makes the 300-company target unattainable.
- Two CIKs (`CVC`/CSC Holdings, `MIL`/Millipore) have no companyfacts payload
  and remain linked with zero facts.

## [0.6.0] - 2026-12-09

### Added
- **Filing section extraction** (`filing_documents` + `filing_sections`
  tables, migration `0028`): every extracted section carries a sha256 of its
  text (so a re-filed 10-K/A is detectable), the parser name/version and the
  Item code. A section the parser cannot locate is absent, never filled with
  adjacent text.
- **`filing_sections` service** (`providers/sec/filing_sections.py`): fetches
  the primary document from EDGAR with `edgartools`, parses it with
  `edgar.documents.parse_html` and extracts Business (1), Risk Factors (1A),
  Properties (2), Legal Proceedings (3), MD&A (7), Market Risk (7A),
  Financial Statements (8) and Controls (9A) for 10-K; Items 3/4/5/18 for 20-F.
- **`FilingSectionRepository`**: upsert document, replace sections per
  accession, read sections and the latest section for a ticker.
- **Pilot script** (`scripts/extract_filing_sections.py`) and validation
  (`docs/filing_sections_validation.md`): 50-ticker S&P 500 sample, 49 filings
  ingested, 20 filings / 120 sections verified, **accuracy 74.2 %**
  (89 PASS, 23 cross-reference stubs, 8 heading-prefix mismatches).
- Optional `filings` extra (`edgartools>=6.5`); the service imports it lazily.

### Notes
- `financial_facts` and `core_financials` are untouched.
- Uses open-source `edgartools` only (no paid SEC API).

## [0.5.0] - 2026-12-08

### Added
- **Tag mapping expansion**: `concept_normalization` grows from 118 to 154
  rows (55 canonical fields). Group A adds existing-field tags (e.g.
  `PaymentsForRepurchaseOfCommonStock` -> `repurchase_of_stock`); Group B adds
  22 new canonical fields in `core_financials`; Group C keeps 15 informational
  tags under `field = 'informational'`.
- **`core_financials` extended** from 20 to 63 columns (all new ones
  nullable): `advertising_expense`, `research_development`, `sga`,
  `depreciation_amortization`, `long_term_debt`, `investing_cash_flow`,
  `financing_cash_flow`, `eps_basic`, `eps_diluted`, `aoci`,
  `comprehensive_income`, `operating_lease_rou_asset`,
  `operating_lease_liability`, `income_taxes_paid`, `goodwill`,
  `deferred_tax_expense`, `deferred_tax_liabilities`, `deferred_tax_assets`,
  `common_stock`, `shares_issued`, `interest_paid`,
  `share_based_compensation` (+ their `*_usd` variants, except the share
  count).
- `docs/concept_coverage.md` documenting coverage and gaps.

### Notes
- Backwards compatible: the previous 8 canonical fields keep identical values
  (336,216 rows, 0 differing rows against the v0.4.3 definition).
- The new fields are attached with a `LEFT JOIN`, so `core_financials` never
  gains rows from them.
- Field-level coverage in a 15-company sample rose from 26.9 to 43.5 resolved
  fields per company (+61%).
- Known gaps: `OccupancyExpense`/`UtilitiesExpense` (0 S&P 500 filers),
  REIT/bank-specific fields (v0.6.0), and the restricted-cash tag kept out of
  `cash` on purpose.

## [0.4.3] - 2026-12-08

### Fixed
- **Bulk ingestion checkpoint**: `create_bulk_ingester` now forwards
  `checkpoint_dir` and `batch_size` to `SECBulkIngester` (a custom
  `--checkpoint-file` directory was previously ignored).
- **Historical submissions**: `get_submissions` now also fetches the older
  filing files listed under `filings.files`, de-duplicated by accession, so
  the full filing history is available (not just `filings.recent`).
- **Bulk-ingest CLI**: the inert `--download` and `--api-mode` options are
  hidden/deprecated (ingestion is API-based), the docstring no longer claims
  ZIP processing, and `--data-dir` is documented as the raw-data directory.

## [0.4.2] - 2026-12-08

### Fixed
- **SEC ingestion reliability**:
  - `run_import_pipeline` records `partial` (with errors) instead of `success`
    when per-company/per-batch errors accumulated.
  - `sync_company` no longer stamps `companies.last_synced_at` when a sync
    accumulated stage errors, so a failed sync stays stale and is retried.
  - Incomplete CompanyFacts records without a numeric `val` are skipped instead
    of becoming zero-valued financial facts (`client.py` and `bulk_ingest.py`).
- **CLI**: `--limit 0` (or negative) is rejected with a clear error in
  `sec sync-all` and `sec update-incremental`.
- **Operations**: `scripts/migrate.sh` redacts the password before echoing the
  connection URL; `financial-db status` is now read-only (never creates the
  `schema_migrations` table).
- **Documentation**: runbook no longer claims infinite network retries.

## [0.4.1] - 2026-12-07

### Fixed
- **Price ingestion**:
  - `fetch_latest_data` now selects the bar with the maximum date instead of
    `data[0]` (yfinance `history()` is ascending, so the oldest bar was being
    persisted as the latest).
  - `history(..., auto_adjust=False)` is explicit; `Adj Close` is extracted as
    a separate `adjusted_close` field instead of copying `close`.
  - The importer counts `ON CONFLICT DO NOTHING` as a skipped duplicate rather
    than an insert, and the repository preserves a zero `volume` instead of
    writing `NULL`.

### Changed
- **Dependencies**: upgraded the lock (aiohttp, pandas, psycopg, click, ijson,
  httpx, ...), pinned ruff to 0.17.6 via `required-version`, and set the
  pytest-asyncio fixture loop scope explicitly.
- **Documentation**: `README.md` now requires PostgreSQL 15+ (migration `0019`
  uses `UNIQUE NULLS NOT DISTINCT`).

## [0.4.0] - 2026-11-13

### Added
- `sp500_constituents`: historical S&P 500 membership as half-open
  intervals `[start_date, end_date)`, loaded by
  `scripts/load_sp500_historical.py` from fja05680/sp500. 1,262 intervals
  for 1,209 tickers (1996-01-02 -> 2026-08-18); 752 intervals resolved to a
  `company_id`, 510 belong to delisted/non-SEC constituents.
- `companies.delisted_at` (column + partial index) for survivorship
  reporting.
- Point-in-time index `idx_financial_facts_pit` on
  `(company_id, fiscal_year, filing_date DESC, period_end)`.
- Unit tests for the membership parser, interval queries and sanity ranges.

### Changed
- `financial_facts.filing_date` is documented as the point-in-time key. It
  already existed, is `NOT NULL` and covers 76,250,812/76,250,812 rows
  (2009-04-15 -> 2026-11-10), so no backfill was needed. A fact is known at
  `as_of` iff `filing_date <= as_of`; restatements keep later dates and a
  `DISTINCT ON (concept) ... ORDER BY filing_date DESC` read ignores future
  versions.
- `docs/database.md`: point-in-time read pattern and the new table.

### Notes
- Source staleness: the fja05680 snapshot was last updated 2026-08-18. Its
  current-membership list has 496/503 tickers in common with Wikipedia
  (98.6%), so index changes after that date are missing. Backtests ending in
  2024 are unaffected.
- Delisted price coverage: Yahoo no longer serves delisted symbols (verified
  with LEHMQ, ENRNQ, WCOM, TWTR, ATVI, FRC, SIVB), so historical backtests
  keep a documented survivorship bias.
- This unblocks the VI research-grade backtest (v0.34.0).

## [0.3.0] - 2026-11-12

### Fixed
- **ADR currency bug**: non-USD filings now keep their real reporting
  currency. `financial_facts.unit` already carried EUR for SAN, GBP for BTI
  and USD for TTE/AZN/SHEL; the normalization layer previously hardcoded
  `currency="USD"`, so VI mixed EUR/GBP fundamentals with USD ADR prices.
  The values are not modified; USD values are derived separately.
- **CodeQL workflow permissions**: `ci.yml` and `release-tag.yml` now declare
  `permissions: contents: read`, closing the four `actions/missing-workflow-
  permissions` alerts.

### Added
- `financial_facts.currency` (per fact, backfilled from `unit` for non-USD
  ISO currencies; 1,919,437 facts / 1,859 companies).
- `fx_currencies` (66 fiat codes) and `fx_rates` (365,030 daily observations,
  63 currencies) with ECB reference rates and a Yahoo fallback.
- `core_financials.currency` and per-field USD columns:
  `revenue_usd`, `net_income_usd`, `operating_income_usd`,
  `gross_profit_usd`, `total_assets_usd`, `total_liabilities_usd`,
  `stockholders_equity_usd`, `cash_usd`. Original columns are unchanged.
- `scripts/load_fx_rates.py`: ECB EUR base + Yahoo fallback (`NIS→ILS`,
  `STD→STN`, `VEF→VES`), source recorded per row.
- `scripts/detect_reporting_currency.py`: distribution report and batched
  currency backfill.
- `docs/currency_normalization.md`: model, FX formula, refresh steps,
  verification and limitations.
- Migration `0024_currency_0_3_0.sql`.

### Measured
- SAN FY2024: EUR revenue/net income/total assets; USD conversion at the
  latest ECB rate on/before 2024-12-31 (**1.0389 USD/EUR**).
- BTI FY2024: GBP; **1.2529 USD/GBP** at 2024-12-31 (other period ends use
  their own prior rate).
- AAPL, TTE, AZN, SHEL: **USD**, `*_usd` identical to the original values.
- 63 of 66 supported currencies have rates; UYI and CLF (indexed units) and
  pre-1999 period ends remain NULL by design.

### Notes
- **VI must switch to `core_financials.*_usd`** in its own session; this
  release is additive and does not break the current VI reader. A
  `[MIXED-CURRENCY]` warning is tracked there.
- USD facts keep `financial_facts.currency = NULL` (implicit USD) to avoid a
  63.7M-row rewrite; `core_financials.currency` is populated from `unit`.
- FX is a daily ECB reference rate, not trade-time; missing rates are never
  replaced with 1.0.

## [0.2.1] - 2026-11-04

### Fixed
- `StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest`
  (us-gaap and ifrs-full) now maps to `stockholders_equity`. This tag is
  used by 37 large caps (JNJ, CAT, T, VZ, CSX, ADM, PG, ...) that were
  previously returning NULL equity in `core_financials`, causing their
  effective year to be missed in VI's analytical paths.

### Documentation
- Non-controlling interest semantics: `stockholders_equity` includes NCI
  when only the NCI tag exists. Fix scheduled for v0.3.0
  (`stockholders_equity_parent`).
- 3 non-recoverable tickers documented (AAMI, BRUN, SKT): reasons and
  non-derivation rationale. AAMI still resolves an older effective year
  (FY2023) from previously reported equity; BRUN and SKT remain data gaps.

### Coverage
- VI tickers without effective year: **108 → 71** (out of 2,528).
- 37 of the 40 affected tickers recover equity at their latest FY.

### Notes
- No changes to `financial_facts` (76,186,195 rows unchanged).
- `core_financials`: **333,027 → 336,196 rows** (new equity periods);
  refresh measured at **19.8 s** concurrently.

## [0.2.0] - 2026-11-04

### Added
- `concept_normalization` (116 rows): IFRS and US-GAAP raw tags mapped to
  canonical fields, keyed by `(namespace, concept)`. The `*` namespace is a
  concept-only wildcard so one row covers both US-GAAP and IFRS facts with
  the same tag.
- `financial_facts_normalized` view: raw facts joined with their normalized
  field (18,056,658 mapped facts, no storage).
- `core_financials` materialized view: 8 canonical fields (revenue,
  net_income, operating_income, gross_profit, total_assets,
  total_liabilities, stockholders_equity, cash), one row per
  `(company_id, fiscal_year, period_end)`. **333,027 rows / 48 MB**;
  refresh measured at **19.7 s** with `REFRESH MATERIALIZED VIEW
  CONCURRENTLY`.
- `balance_effective` view: `liabilities_effective = COALESCE(
  total_liabilities, total_assets - stockholders_equity)` plus
  `liabilities_derived`.
- `data_quality_issues` table and `scripts/check_quality.py`: negative
  revenue, unbalanced balance, absurd margins, zero revenue and future
  dates. Current scan: 16 negative, 2,674 unbalanced, 16 absurd margins,
  366 zero-revenue warnings, 0 future dates (3,072 rows).
- `bank_revenue` canonical field: bank net-interest / interest-income tags
  are exposed separately and are **not** included in
  `core_financials.revenue` (non-bank comparable revenue). SAN has 57
  `bank_revenue` facts. TD reports a generic `Revenue` tag, so it remains in
  the non-bank bucket until a company-level bank classifier exists (FDB-3).
- Post-ingest refresh: `sec sync-all` calls
  `REFRESH MATERIALIZED VIEW CONCURRENTLY core_financials` once at the end
  of the batch.

### Coverage (VI universe, measured 2026-11-04)
- 8/8 canonical fields: **724 → 857** companies.
- Equity missing: **127 → 128** (one-ticker difference; under review).
- Operating income missing: **556 → 555**.
- Revenue (non-bank) missing: **262 → 243**.
- Liabilities missing: **343 → 22** (derived liabilities included).
- `financial_facts` unchanged: **76,186,195 rows / 65 GB**.

### Notes
- IFRS validation: 18 tickers; equity 18/18 <5 % (all 0.00 %); non-bank
  revenue 14/14 <5 %. SAN/TD differ only by bank revenue definition
  (`docs/ifrs_validation_2026-11-04.md`).
- The design's 5.19M-row `core_financials` was the row-per-fact variant;
  the shipped MV is the wide aggregate (333k rows). The row-per-fact layer
  is `financial_facts_normalized`.
- `financial_facts` is never altered by migration 0022.

### Pending
- **FDB-3**: company-level bank classifier for generic `Revenue` tags (TD,
  others); define the bank-revenue comparator (net interest vs gross).
- **VI-1**: consume `core_financials` / `balance_effective` in
  `financial_data_repository`; VI keeps its own mapping until then.
- Cron refresh deployment.

## [0.1.0] - 2026-09-30

First public release. The package previously declared an unreleased `0.3.0`
in code; with no tags and no consumers, the first public version starts at
`0.1.0` (the unreleased number is not part of the public history).

### Added

- SEC EDGAR ingestion pipeline: company universe (tickers, CIKs, SIC),
  submissions (filings), CompanyFacts (XBRL financial facts), bulk
  ingestion from SEC bulk datasets, and incremental updates with
  checkpoints.
- PostgreSQL schema with 21 ordered migrations (`db/migrations/0001` to
  `0021`), idempotent ingestion with SHA-256 checksums and provenance
  (`import_runs`, raw documents), and `maintenance close-dangling-runs`
  bookkeeping for interrupted runs.
- CLI (`financial-db` / `financial-database`): `migrate`, `status`,
  `sec` (`universe`, `submissions`, `companyfacts`, `sync`, `sync-all`,
  `bulk-ingest`, `update-incremental`, `seed-provider`,
  `seed-exchanges`), `prices update`, `update-all` and `maintenance`.
- Yahoo Finance price ingestion for active listings (split-aware).
- Sector and industry population via Yahoo Finance (resumable).
- Reusable SQL analysis scripts: `scripts/integrity_audit.sql`,
  `scripts/check_ticker_health.sql`, `scripts/verify_history.sql`,
  `scripts/tune_postgres.sql` and `scripts/analysis/` (company overview,
  company comparison, financial series, advanced ratios).
- Documentation: README, `docs/architecture.md`, `docs/database.md`,
  `docs/data-sources.md`, `docs/price_ingestion.md`,
  `docs/analysis_scripts.md` and the operational runbooks.
- Semantic release process: `scripts/release.sh` (with a `first` mode
  used for this initial release), release-consistency tests and the
  tag-verification workflow.

### Known limitations

- OTC companies are excluded from sector population by design.
- Some companies lack XBRL revenue tags (structural, not a bug).
- Integration tests require a live PostgreSQL instance; the release gate
  runs the unit suite, and the integration suite is run manually.
