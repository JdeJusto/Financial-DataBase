# Filing section extraction validation (v0.6.0)

Date: 2026-12-08. Parser: `edgartools 6.5.0`
(`edgar.documents.parse_html` + `Document.get_sec_section`).

## Method

Pilot of 50 S&P 500 tickers, latest 10-K or 20-F per ticker (49 filings
ingested; one ticker had no 10-K/20-F in the database). For the first 20
filings (120 extracted sections) each section was classified automatically and
then spot-checked against the heading and the EDGAR document:

- **PASS**: the section starts with its Item heading and has >= 500 chars.
- **STUB**: the section is a cross-reference ("See Item 8", "included in
  Item 7"), i.e. short but legitimate text.
- **FAIL**: >= 500 chars but the "Item N" heading is not at the start.

## Result

| Verdict | Count |
|---|---:|
| PASS | 89 |
| STUB | 23 |
| FAIL | 8 |
| **Total** | **120** |

**Accuracy (PASS / total) = 74.2 %** (target >= 70 %).

## Diagnosis of the non-PASS rows

- **STUB (23)**: mostly `market_risk` ("included in Item 7"), `financial_statements`
  and `mda` for companies (e.g. banks, Chevron) whose 10-K cross-references
  another document or Item. They are not parser failures: the referenced text
  lives elsewhere in the filing package.
- **FAIL (8)**: all come from two filings (TGT and GE). The extracted text is
  the right content (MD&A 79,740 chars, Risk Factors 61,747 chars, Item 8
  178,595 chars) but the heading appears without the "Item N." prefix (e.g.
  "MANAGEMENT'S DISCUSSION AND ANALYSIS ..."), because the anchor consumed the
  heading. Content is correct; the strict prefix check is what fails.

## Per-section coverage

| Section | Filings with the section (of 20) |
|---|---:|
| financial_statements | 19 |
| legal_proceedings | 19 |
| mda | 19 |
| risk_factors | 19 |
| business | 18 |
| controls | 18 |
| market_risk | 18 |
| properties | 18 |

## 20-F

BABA's 20-F produced 4 sections (business, risk_factors, mda,
financial_statements) using the 20-F item numbering (Items 3/4/5/18). Its
"financial_statements" section is a short pointer, and the risk factors live
inside Item 3 (Key Information), so the label is broader than for a 10-K.

## Known limitations

- Sections that are cross-references are short by design; consumers should
  treat < 500 chars as "pointer", not as full content.
- Some filers (e.g. JPM) put MD&A and financial statements in separate
  documents of the filing package.
- iXBRL with unusual formatting can defeat the anchor analysis; such filings
  simply miss the section (never filled with adjacent text).
