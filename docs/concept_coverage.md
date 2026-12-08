# Concept coverage (v0.5.0)

Status: implemented in migration `0027_core_financials_0_5_0.sql` (v0.5.0).

## Mapping size

| Metric | Before | After |
|---|---:|---:|
| `concept_normalization` rows | 118 | 154 |
| Distinct canonical `field`s | 37 | 55 |
| `core_financials` columns | 20 | 63 |

The +36 rows are 41 proposed mappings minus 5 tags that were already mapped
(`ResearchAndDevelopmentExpense`, `SellingGeneralAndAdministrativeExpense`,
`GeneralAndAdministrativeExpense`, `DepreciationDepletionAndAmortization`,
`DepreciationAndAmortization`).

`core_financials` grew by 43 columns: 22 new canonical fields (21 with a
`*_usd` variant; `shares_issued` is a share count and is not FX-converted).
The previous 8 canonical fields and their values are unchanged: rebuilding the
view and comparing against the v0.4.3 definition produced 336,216 rows with
0 differing rows.

## New core_financials fields (companies with at least one value)

Measured on the full database after the rebuild. S&P 500 subset counts used
for prioritization are in the sprint report.

| Field | Source tag(s) | Companies |
|---|---|---:|
| advertising_expense | AdvertisingExpense, MarketingExpense, SellingAndMarketingExpense | 2,777 |
| research_development | ResearchAndDevelopmentExpense | 2,981 |
| sga | SellingGeneralAndAdministrativeExpense, GeneralAndAdministrativeExpense | 5,376 |
| depreciation_amortization | DepreciationDepletionAndAmortization, DepreciationAndAmortization | 5,195 |
| long_term_debt | LongTermDebtAndCapitalLeaseObligations | 732 |
| investing_cash_flow | NetCashProvidedByUsedInInvestingActivities | 5,551 |
| financing_cash_flow | NetCashProvidedByUsedInFinancingActivities | 5,756 |
| eps_diluted | EarningsPerShareDiluted | 5,272 |
| eps_basic | EarningsPerShareBasic | 5,331 |
| aoci | AccumulatedOtherComprehensiveIncomeLossNetOfTax | 4,177 |
| comprehensive_income | ComprehensiveIncomeNetOfTax | 4,264 |
| operating_lease_rou_asset | OperatingLeaseRightOfUseAsset | 4,659 |
| operating_lease_liability | OperatingLeaseLiability | 4,589 |
| income_taxes_paid | IncomeTaxesPaidNet | 4,101 |
| goodwill | Goodwill | 3,646 |
| deferred_tax_expense | DeferredIncomeTaxExpenseBenefit | 4,097 |
| deferred_tax_liabilities | DeferredTaxLiabilities | 3,572 |
| deferred_tax_assets | DeferredTaxAssetsNet | 4,059 |
| common_stock | CommonStockValue | 4,828 |
| shares_issued | CommonStockSharesIssued | 4,903 |
| interest_paid | InterestPaidNet | 4,550 |
| share_based_compensation | ShareBasedCompensation | 4,774 |

## Mapping strategy

- **Group A** (existing canonical field, INSERT only): 3 tags, e.g.
  `PaymentsForRepurchaseOfCommonStock` → `repurchase_of_stock`,
  `OtherLiabilitiesNoncurrent` → `long_term_liabilities`.
- **Group B** (new `core_financials` field): 22 canonical fields, attached
  with a `LEFT JOIN` on `(company_id, fiscal_year, period_end)` so the
  existing row set is never widened.
- **Group C** (informational): 15 tags stored with `field = 'informational'`.
  `concept_normalization.field` is `NOT NULL`, so a true `NULL` field would
  require a schema change; `'informational'` keeps them discoverable without
  affecting `core_financials`.

## Known gaps

- `OccupancyExpense` and `UtilitiesExpense`: 0 S&P 500 filers; no universal
  XBRL tag. Not mapped (a filing-text parser would be needed).
- `CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents`: kept
  separate from `cash` on purpose. It includes restricted cash (ICE reports
  84.5B there vs 0.8B of cash), so merging it would corrupt cash, net debt and
  enterprise value.
- REIT-specific (FFO) and bank-specific (NIM, provisions) metrics: pending
  v0.6.0.
- IFRS: no `ifrs-full` tag with >= 3 S&P 500 companies was unmapped, so none
  was added.
- Conceptual target: Valuein publishes ~150 concepts; FDB now has 55 mapped
  fields / 154 mapping rows. Reaching 180 rows is planned for v0.5.1 if the
  remaining tags prove useful.
