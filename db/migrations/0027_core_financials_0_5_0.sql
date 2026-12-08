-- 0027_core_financials_0_5_0.sql
-- v0.5.0: expense lines + 22 canonical fields in core_financials.
--
-- Context: VI v0.35.0 carried EXPENSE_LINE_MAP (marketing, R&D, SG&A, G&A,
-- occupancy, utilities, D&A) in its own repository. This migration makes FDB
-- the single source of truth by adding the corresponding concept mappings and
-- materializing the lines in core_financials.
--
-- All new core_financials columns are nullable, so consumers that do not
-- reference them are unaffected (backwards compatible).
--
-- Known gaps (documented): OccupancyExpense / UtilitiesExpense have 0 S&P 500
-- filers, so they are intentionally NOT mapped. REIT (FFO) and bank (NIM)
-- specific fields are deferred to v0.6.0.

BEGIN;

-- ===========================================================================
-- 1. Concept mappings
-- ===========================================================================
INSERT INTO concept_normalization
  (namespace, concept, field, normalized_concept, combine, notes)
VALUES
  ('*', 'PaymentsForRepurchaseOfCommonStock', 'repurchase_of_stock', 'PaymentsForRepurchaseOfEquity', NULL, 'v0.5.0: existing field'),
  ('*', 'IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest', 'pretax_income', 'IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest', NULL, 'v0.5.0: existing field'),
  ('*', 'OtherLiabilitiesNoncurrent', 'long_term_liabilities', 'LongTermLiabilities', NULL, 'v0.5.0: existing field'),
  ('*', 'AdvertisingExpense', 'advertising_expense', 'AdvertisingExpense', NULL, 'v0.5.0: from VI expense lines'),
  ('*', 'MarketingExpense', 'advertising_expense', 'MarketingExpense', NULL, NULL),
  ('*', 'SellingAndMarketingExpense', 'advertising_expense', 'SellingAndMarketingExpense', NULL, NULL),
  ('*', 'ResearchAndDevelopmentExpense', 'research_development', 'ResearchAndDevelopmentExpense', NULL, NULL),
  ('*', 'SellingGeneralAndAdministrativeExpense', 'sga', 'SellingGeneralAndAdministrativeExpense', NULL, NULL),
  ('*', 'GeneralAndAdministrativeExpense', 'sga', 'GeneralAndAdministrativeExpense', NULL, NULL),
  ('*', 'DepreciationDepletionAndAmortization', 'depreciation_amortization', 'DepreciationDepletionAndAmortization', NULL, NULL),
  ('*', 'DepreciationAndAmortization', 'depreciation_amortization', 'DepreciationAndAmortization', NULL, NULL),
  ('*', 'LongTermDebtAndCapitalLeaseObligations', 'long_term_debt', 'LongTermDebtAndCapitalLeaseObligations', NULL, NULL),
  ('*', 'NetCashProvidedByUsedInInvestingActivities', 'investing_cash_flow', 'NetCashProvidedByUsedInInvestingActivities', NULL, NULL),
  ('*', 'NetCashProvidedByUsedInFinancingActivities', 'financing_cash_flow', 'NetCashProvidedByUsedInFinancingActivities', NULL, NULL),
  ('*', 'EarningsPerShareDiluted', 'eps_diluted', 'EarningsPerShareDiluted', NULL, NULL),
  ('*', 'EarningsPerShareBasic', 'eps_basic', 'EarningsPerShareBasic', NULL, NULL),
  ('*', 'AccumulatedOtherComprehensiveIncomeLossNetOfTax', 'aoci', 'AccumulatedOtherComprehensiveIncomeLossNetOfTax', NULL, NULL),
  ('*', 'ComprehensiveIncomeNetOfTax', 'comprehensive_income', 'ComprehensiveIncomeNetOfTax', NULL, NULL),
  ('*', 'OperatingLeaseRightOfUseAsset', 'operating_lease_rou_asset', 'OperatingLeaseRightOfUseAsset', NULL, NULL),
  ('*', 'OperatingLeaseLiability', 'operating_lease_liability', 'OperatingLeaseLiability', NULL, NULL),
  ('*', 'IncomeTaxesPaidNet', 'income_taxes_paid', 'IncomeTaxesPaidNet', NULL, NULL),
  ('*', 'Goodwill', 'goodwill', 'Goodwill', NULL, NULL),
  ('*', 'DeferredIncomeTaxExpenseBenefit', 'deferred_tax_expense', 'DeferredIncomeTaxExpenseBenefit', NULL, NULL),
  ('*', 'DeferredTaxLiabilities', 'deferred_tax_liabilities', 'DeferredTaxLiabilities', NULL, NULL),
  ('*', 'DeferredTaxAssetsNet', 'deferred_tax_assets', 'DeferredTaxAssetsNet', NULL, NULL),
  ('*', 'CommonStockValue', 'common_stock', 'CommonStockValue', NULL, NULL),
  ('*', 'CommonStockSharesIssued', 'shares_issued', 'CommonStockSharesIssued', NULL, NULL),
  ('*', 'InterestPaidNet', 'interest_paid', 'InterestPaidNet', NULL, NULL),
  ('*', 'ShareBasedCompensation', 'share_based_compensation', 'ShareBasedCompensation', NULL, NULL),
  ('*', 'CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents', 'informational', 'CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents', NULL, 'kept separate from cash: it includes restricted cash (ICE: 84.5B vs 0.8B)'),
  ('*', 'EffectiveIncomeTaxRateContinuingOperations', 'informational', 'EffectiveIncomeTaxRateContinuingOperations', NULL, NULL),
  ('*', 'AntidilutiveSecuritiesExcludedFromComputationOfEarningsPerShareAmount', 'informational', 'AntidilutiveSecuritiesExcludedFromComputationOfEarningsPerShareAmount', NULL, NULL),
  ('*', 'OperatingLeaseWeightedAverageDiscountRatePercent', 'informational', 'OperatingLeaseWeightedAverageDiscountRatePercent', NULL, NULL),
  ('*', 'NumberOfReportableSegments', 'informational', 'NumberOfReportableSegments', NULL, NULL),
  ('*', 'DeferredTaxAssetsValuationAllowance', 'informational', 'DeferredTaxAssetsValuationAllowance', NULL, NULL),
  ('*', 'IncomeTaxReconciliationIncomeTaxExpenseBenefitAtFederalStatutoryIncomeTaxRate', 'informational', 'IncomeTaxReconciliationIncomeTaxExpenseBenefitAtFederalStatutoryIncomeTaxRate', NULL, NULL),
  ('*', 'CurrentFederalTaxExpenseBenefit', 'informational', 'CurrentFederalTaxExpenseBenefit', NULL, NULL),
  ('*', 'DeferredFederalIncomeTaxExpenseBenefit', 'informational', 'DeferredFederalIncomeTaxExpenseBenefit', NULL, NULL),
  ('*', 'CurrentStateAndLocalTaxExpenseBenefit', 'informational', 'CurrentStateAndLocalTaxExpenseBenefit', NULL, NULL),
  ('*', 'UnrecognizedTaxBenefits', 'informational', 'UnrecognizedTaxBenefits', NULL, NULL),
  ('*', 'OtherComprehensiveIncomeLossNetOfTax', 'informational', 'OtherComprehensiveIncomeLossNetOfTax', NULL, NULL),
  ('*', 'IncreaseDecreaseInInventories', 'informational', 'IncreaseDecreaseInInventories', NULL, NULL),
  ('*', 'PaymentsForProceedsFromOtherInvestingActivities', 'informational', 'PaymentsForProceedsFromOtherInvestingActivities', NULL, NULL),
  ('*', 'ProceedsFromPaymentsForOtherFinancingActivities', 'informational', 'ProceedsFromPaymentsForOtherFinancingActivities', NULL, NULL)
ON CONFLICT (namespace, concept) DO NOTHING;

-- ===========================================================================
-- 2. core_financials with the new canonical fields
-- ===========================================================================
DROP MATERIALIZED VIEW IF EXISTS core_financials CASCADE;

CREATE MATERIALIZED VIEW core_financials AS
WITH revenue_parts AS (
  SELECT
    ff.company_id,
    ff.fiscal_year,
    ff.period_end,
    max(ff.value) FILTER (WHERE cn.combine IS NULL) AS total_rev,
    sum(ff.value) FILTER (WHERE cn.combine = 'sum') AS components_rev,
    max(ff.unit) FILTER (
      WHERE cn.combine IS NULL AND ff.unit IN (SELECT code FROM fx_currencies)
    ) AS currency
  FROM financial_facts ff
  JOIN concept_normalization cn
    ON cn.concept = ff.concept
   AND (cn.namespace = '*' OR cn.namespace = ff.namespace)
  WHERE cn.field = 'revenue' AND ff.fiscal_period = 'FY'
  GROUP BY 1, 2, 3
),
other_fields AS (
  SELECT
    ff.company_id,
    ff.fiscal_year,
    ff.period_end,
    max(ff.value) FILTER (WHERE cn.field = 'net_income') AS net_income,
    max(ff.value) FILTER (WHERE cn.field = 'operating_income') AS operating_income,
    max(ff.value) FILTER (WHERE cn.field = 'gross_profit') AS gross_profit,
    max(ff.value) FILTER (WHERE cn.field = 'total_assets') AS total_assets,
    max(ff.value) FILTER (WHERE cn.field = 'total_liabilities') AS total_liabilities,
    max(ff.value) FILTER (WHERE cn.field = 'stockholders_equity') AS stockholders_equity,
    max(ff.value) FILTER (WHERE cn.field = 'cash_and_equivalents') AS cash,
    max(ff.value) FILTER (WHERE cn.field = 'advertising_expense') AS advertising_expense,
    max(ff.value) FILTER (WHERE cn.field = 'research_development') AS research_development,
    max(ff.value) FILTER (WHERE cn.field = 'sga') AS sga,
    max(ff.value) FILTER (WHERE cn.field = 'depreciation_amortization') AS depreciation_amortization,
    max(ff.value) FILTER (WHERE cn.field = 'long_term_debt') AS long_term_debt,
    max(ff.value) FILTER (WHERE cn.field = 'investing_cash_flow') AS investing_cash_flow,
    max(ff.value) FILTER (WHERE cn.field = 'financing_cash_flow') AS financing_cash_flow,
    max(ff.value) FILTER (WHERE cn.field = 'eps_diluted') AS eps_diluted,
    max(ff.value) FILTER (WHERE cn.field = 'eps_basic') AS eps_basic,
    max(ff.value) FILTER (WHERE cn.field = 'aoci') AS aoci,
    max(ff.value) FILTER (WHERE cn.field = 'comprehensive_income') AS comprehensive_income,
    max(ff.value) FILTER (WHERE cn.field = 'operating_lease_rou_asset') AS operating_lease_rou_asset,
    max(ff.value) FILTER (WHERE cn.field = 'operating_lease_liability') AS operating_lease_liability,
    max(ff.value) FILTER (WHERE cn.field = 'income_taxes_paid') AS income_taxes_paid,
    max(ff.value) FILTER (WHERE cn.field = 'goodwill') AS goodwill,
    max(ff.value) FILTER (WHERE cn.field = 'deferred_tax_expense') AS deferred_tax_expense,
    max(ff.value) FILTER (WHERE cn.field = 'deferred_tax_liabilities') AS deferred_tax_liabilities,
    max(ff.value) FILTER (WHERE cn.field = 'deferred_tax_assets') AS deferred_tax_assets,
    max(ff.value) FILTER (WHERE cn.field = 'common_stock') AS common_stock,
    max(ff.value) FILTER (WHERE cn.field = 'shares_issued') AS shares_issued,
    max(ff.value) FILTER (WHERE cn.field = 'interest_paid') AS interest_paid,
    max(ff.value) FILTER (WHERE cn.field = 'share_based_compensation') AS share_based_compensation,
    max(ff.unit) FILTER (
      WHERE cn.field = 'total_assets' AND ff.unit IN (SELECT code FROM fx_currencies)
    ) AS currency
  FROM financial_facts ff
  JOIN concept_normalization cn
    ON cn.concept = ff.concept
   AND (cn.namespace = '*' OR cn.namespace = ff.namespace)
  WHERE cn.field IN ('net_income', 'operating_income', 'gross_profit', 'total_assets', 'total_liabilities', 'stockholders_equity', 'cash_and_equivalents')
    AND ff.fiscal_period = 'FY'
  GROUP BY 1, 2, 3
),
combined AS (
  SELECT
    COALESCE(r.company_id, o.company_id) AS company_id,
    COALESCE(r.fiscal_year, o.fiscal_year) AS fiscal_year,
    COALESCE(r.period_end, o.period_end) AS period_end,
    COALESCE(r.total_rev, r.components_rev) AS revenue,
    o.net_income,
    o.operating_income,
    o.gross_profit,
    o.total_assets,
    o.total_liabilities,
    o.stockholders_equity,
    o.cash,
    COALESCE(r.currency, o.currency) AS currency
  FROM revenue_parts r
  FULL OUTER JOIN other_fields o
    ON r.company_id = o.company_id
   AND r.fiscal_year = o.fiscal_year
   AND r.period_end = o.period_end
),
new_fields AS (
  SELECT
    ff.company_id,
    ff.fiscal_year,
    ff.period_end,
    max(ff.value) FILTER (WHERE cn.field = 'advertising_expense') AS advertising_expense,
    max(ff.value) FILTER (WHERE cn.field = 'research_development') AS research_development,
    max(ff.value) FILTER (WHERE cn.field = 'sga') AS sga,
    max(ff.value) FILTER (WHERE cn.field = 'depreciation_amortization') AS depreciation_amortization,
    max(ff.value) FILTER (WHERE cn.field = 'long_term_debt') AS long_term_debt,
    max(ff.value) FILTER (WHERE cn.field = 'investing_cash_flow') AS investing_cash_flow,
    max(ff.value) FILTER (WHERE cn.field = 'financing_cash_flow') AS financing_cash_flow,
    max(ff.value) FILTER (WHERE cn.field = 'eps_diluted') AS eps_diluted,
    max(ff.value) FILTER (WHERE cn.field = 'eps_basic') AS eps_basic,
    max(ff.value) FILTER (WHERE cn.field = 'aoci') AS aoci,
    max(ff.value) FILTER (WHERE cn.field = 'comprehensive_income') AS comprehensive_income,
    max(ff.value) FILTER (WHERE cn.field = 'operating_lease_rou_asset') AS operating_lease_rou_asset,
    max(ff.value) FILTER (WHERE cn.field = 'operating_lease_liability') AS operating_lease_liability,
    max(ff.value) FILTER (WHERE cn.field = 'income_taxes_paid') AS income_taxes_paid,
    max(ff.value) FILTER (WHERE cn.field = 'goodwill') AS goodwill,
    max(ff.value) FILTER (WHERE cn.field = 'deferred_tax_expense') AS deferred_tax_expense,
    max(ff.value) FILTER (WHERE cn.field = 'deferred_tax_liabilities') AS deferred_tax_liabilities,
    max(ff.value) FILTER (WHERE cn.field = 'deferred_tax_assets') AS deferred_tax_assets,
    max(ff.value) FILTER (WHERE cn.field = 'common_stock') AS common_stock,
    max(ff.value) FILTER (WHERE cn.field = 'shares_issued') AS shares_issued,
    max(ff.value) FILTER (WHERE cn.field = 'interest_paid') AS interest_paid,
    max(ff.value) FILTER (WHERE cn.field = 'share_based_compensation') AS share_based_compensation
  FROM financial_facts ff
  JOIN concept_normalization cn
    ON cn.concept = ff.concept
   AND (cn.namespace = '*' OR cn.namespace = ff.namespace)
  WHERE cn.field IN ('advertising_expense', 'research_development', 'sga', 'depreciation_amortization', 'long_term_debt', 'investing_cash_flow', 'financing_cash_flow', 'eps_diluted', 'eps_basic', 'aoci', 'comprehensive_income', 'operating_lease_rou_asset', 'operating_lease_liability', 'income_taxes_paid', 'goodwill', 'deferred_tax_expense', 'deferred_tax_liabilities', 'deferred_tax_assets', 'common_stock', 'shares_issued', 'interest_paid', 'share_based_compensation')
    AND ff.fiscal_period = 'FY'
  GROUP BY 1, 2, 3
)
SELECT
  c.company_id,
  c.fiscal_year,
  c.period_end,
  c.revenue,
  CASE
    WHEN c.currency = 'USD' THEN c.revenue
    WHEN fx.usd_per_unit IS NOT NULL THEN c.revenue * fx.usd_per_unit
    ELSE NULL
  END AS revenue_usd,
  c.net_income,
  CASE
    WHEN c.currency = 'USD' THEN c.net_income
    WHEN fx.usd_per_unit IS NOT NULL THEN c.net_income * fx.usd_per_unit
    ELSE NULL
  END AS net_income_usd,
  c.operating_income,
  CASE
    WHEN c.currency = 'USD' THEN c.operating_income
    WHEN fx.usd_per_unit IS NOT NULL THEN c.operating_income * fx.usd_per_unit
    ELSE NULL
  END AS operating_income_usd,
  c.gross_profit,
  CASE
    WHEN c.currency = 'USD' THEN c.gross_profit
    WHEN fx.usd_per_unit IS NOT NULL THEN c.gross_profit * fx.usd_per_unit
    ELSE NULL
  END AS gross_profit_usd,
  c.total_assets,
  CASE
    WHEN c.currency = 'USD' THEN c.total_assets
    WHEN fx.usd_per_unit IS NOT NULL THEN c.total_assets * fx.usd_per_unit
    ELSE NULL
  END AS total_assets_usd,
  c.total_liabilities,
  CASE
    WHEN c.currency = 'USD' THEN c.total_liabilities
    WHEN fx.usd_per_unit IS NOT NULL THEN c.total_liabilities * fx.usd_per_unit
    ELSE NULL
  END AS total_liabilities_usd,
  c.stockholders_equity,
  CASE
    WHEN c.currency = 'USD' THEN c.stockholders_equity
    WHEN fx.usd_per_unit IS NOT NULL THEN c.stockholders_equity * fx.usd_per_unit
    ELSE NULL
  END AS stockholders_equity_usd,
  c.cash,
  CASE
    WHEN c.currency = 'USD' THEN c.cash
    WHEN fx.usd_per_unit IS NOT NULL THEN c.cash * fx.usd_per_unit
    ELSE NULL
  END AS cash_usd,
  n.advertising_expense,
  CASE
    WHEN c.currency = 'USD' THEN n.advertising_expense
    WHEN fx.usd_per_unit IS NOT NULL THEN n.advertising_expense * fx.usd_per_unit
    ELSE NULL
  END AS advertising_expense_usd,
  n.research_development,
  CASE
    WHEN c.currency = 'USD' THEN n.research_development
    WHEN fx.usd_per_unit IS NOT NULL THEN n.research_development * fx.usd_per_unit
    ELSE NULL
  END AS research_development_usd,
  n.sga,
  CASE
    WHEN c.currency = 'USD' THEN n.sga
    WHEN fx.usd_per_unit IS NOT NULL THEN n.sga * fx.usd_per_unit
    ELSE NULL
  END AS sga_usd,
  n.depreciation_amortization,
  CASE
    WHEN c.currency = 'USD' THEN n.depreciation_amortization
    WHEN fx.usd_per_unit IS NOT NULL THEN n.depreciation_amortization * fx.usd_per_unit
    ELSE NULL
  END AS depreciation_amortization_usd,
  n.long_term_debt,
  CASE
    WHEN c.currency = 'USD' THEN n.long_term_debt
    WHEN fx.usd_per_unit IS NOT NULL THEN n.long_term_debt * fx.usd_per_unit
    ELSE NULL
  END AS long_term_debt_usd,
  n.investing_cash_flow,
  CASE
    WHEN c.currency = 'USD' THEN n.investing_cash_flow
    WHEN fx.usd_per_unit IS NOT NULL THEN n.investing_cash_flow * fx.usd_per_unit
    ELSE NULL
  END AS investing_cash_flow_usd,
  n.financing_cash_flow,
  CASE
    WHEN c.currency = 'USD' THEN n.financing_cash_flow
    WHEN fx.usd_per_unit IS NOT NULL THEN n.financing_cash_flow * fx.usd_per_unit
    ELSE NULL
  END AS financing_cash_flow_usd,
  n.eps_diluted,
  CASE
    WHEN c.currency = 'USD' THEN n.eps_diluted
    WHEN fx.usd_per_unit IS NOT NULL THEN n.eps_diluted * fx.usd_per_unit
    ELSE NULL
  END AS eps_diluted_usd,
  n.eps_basic,
  CASE
    WHEN c.currency = 'USD' THEN n.eps_basic
    WHEN fx.usd_per_unit IS NOT NULL THEN n.eps_basic * fx.usd_per_unit
    ELSE NULL
  END AS eps_basic_usd,
  n.aoci,
  CASE
    WHEN c.currency = 'USD' THEN n.aoci
    WHEN fx.usd_per_unit IS NOT NULL THEN n.aoci * fx.usd_per_unit
    ELSE NULL
  END AS aoci_usd,
  n.comprehensive_income,
  CASE
    WHEN c.currency = 'USD' THEN n.comprehensive_income
    WHEN fx.usd_per_unit IS NOT NULL THEN n.comprehensive_income * fx.usd_per_unit
    ELSE NULL
  END AS comprehensive_income_usd,
  n.operating_lease_rou_asset,
  CASE
    WHEN c.currency = 'USD' THEN n.operating_lease_rou_asset
    WHEN fx.usd_per_unit IS NOT NULL THEN n.operating_lease_rou_asset * fx.usd_per_unit
    ELSE NULL
  END AS operating_lease_rou_asset_usd,
  n.operating_lease_liability,
  CASE
    WHEN c.currency = 'USD' THEN n.operating_lease_liability
    WHEN fx.usd_per_unit IS NOT NULL THEN n.operating_lease_liability * fx.usd_per_unit
    ELSE NULL
  END AS operating_lease_liability_usd,
  n.income_taxes_paid,
  CASE
    WHEN c.currency = 'USD' THEN n.income_taxes_paid
    WHEN fx.usd_per_unit IS NOT NULL THEN n.income_taxes_paid * fx.usd_per_unit
    ELSE NULL
  END AS income_taxes_paid_usd,
  n.goodwill,
  CASE
    WHEN c.currency = 'USD' THEN n.goodwill
    WHEN fx.usd_per_unit IS NOT NULL THEN n.goodwill * fx.usd_per_unit
    ELSE NULL
  END AS goodwill_usd,
  n.deferred_tax_expense,
  CASE
    WHEN c.currency = 'USD' THEN n.deferred_tax_expense
    WHEN fx.usd_per_unit IS NOT NULL THEN n.deferred_tax_expense * fx.usd_per_unit
    ELSE NULL
  END AS deferred_tax_expense_usd,
  n.deferred_tax_liabilities,
  CASE
    WHEN c.currency = 'USD' THEN n.deferred_tax_liabilities
    WHEN fx.usd_per_unit IS NOT NULL THEN n.deferred_tax_liabilities * fx.usd_per_unit
    ELSE NULL
  END AS deferred_tax_liabilities_usd,
  n.deferred_tax_assets,
  CASE
    WHEN c.currency = 'USD' THEN n.deferred_tax_assets
    WHEN fx.usd_per_unit IS NOT NULL THEN n.deferred_tax_assets * fx.usd_per_unit
    ELSE NULL
  END AS deferred_tax_assets_usd,
  n.common_stock,
  CASE
    WHEN c.currency = 'USD' THEN n.common_stock
    WHEN fx.usd_per_unit IS NOT NULL THEN n.common_stock * fx.usd_per_unit
    ELSE NULL
  END AS common_stock_usd,
  n.shares_issued,
  n.interest_paid,
  CASE
    WHEN c.currency = 'USD' THEN n.interest_paid
    WHEN fx.usd_per_unit IS NOT NULL THEN n.interest_paid * fx.usd_per_unit
    ELSE NULL
  END AS interest_paid_usd,
  n.share_based_compensation,
  CASE
    WHEN c.currency = 'USD' THEN n.share_based_compensation
    WHEN fx.usd_per_unit IS NOT NULL THEN n.share_based_compensation * fx.usd_per_unit
    ELSE NULL
  END AS share_based_compensation_usd,
  c.currency
FROM combined c
LEFT JOIN new_fields n
  ON n.company_id = c.company_id
 AND n.fiscal_year = c.fiscal_year
 AND n.period_end = c.period_end
LEFT JOIN LATERAL (
  SELECT r.usd_per_unit
  FROM fx_rates r
  WHERE r.currency = c.currency
    AND r.rate_date <= c.period_end
  ORDER BY r.rate_date DESC
  LIMIT 1
) fx ON true;

CREATE UNIQUE INDEX IF NOT EXISTS idx_core_financials_company_period
  ON core_financials (company_id, fiscal_year, period_end);
CREATE INDEX IF NOT EXISTS idx_core_financials_company_year
  ON core_financials (company_id, fiscal_year);
CREATE INDEX IF NOT EXISTS idx_core_financials_currency
  ON core_financials (currency)
  WHERE currency IS NOT NULL AND currency <> 'USD';

CREATE OR REPLACE VIEW balance_effective AS
SELECT company_id, fiscal_year, period_end,
  total_assets,
  COALESCE(total_liabilities, total_assets - stockholders_equity) AS liabilities_effective,
  (total_liabilities IS NULL AND total_assets IS NOT NULL
   AND stockholders_equity IS NOT NULL) AS liabilities_derived,
  stockholders_equity, cash
FROM core_financials;

COMMIT;
