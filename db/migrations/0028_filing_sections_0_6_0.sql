-- 0028_filing_sections_0_6_0.sql
-- v0.6.0: extracted filing text and Item-based sections.
--
-- Adds two tables; it never touches financial_facts or core_financials.
--   filing_documents: cached primary document (text + HTML hash) per accession.
--   filing_sections:  one row per (accession, section_key), with a sha256 of
--                     the text so a re-filed document (10-K/A) is detectable.
--
-- A section that the parser cannot locate is simply absent (never filled with
-- adjacent text).

BEGIN;

CREATE TABLE IF NOT EXISTS filing_documents (
  accession_number text PRIMARY KEY,
  cik text NOT NULL,
  form text NOT NULL,
  filing_date date NOT NULL,
  primary_document_url text,
  raw_text text,
  raw_html_hash text,
  fetched_at timestamptz DEFAULT now(),
  byte_size bigint
);

CREATE INDEX IF NOT EXISTS idx_filing_documents_filing_date
  ON filing_documents (filing_date);
CREATE INDEX IF NOT EXISTS idx_filing_documents_cik
  ON filing_documents (cik);

CREATE TABLE IF NOT EXISTS filing_sections (
  id bigserial PRIMARY KEY,
  accession_number text NOT NULL
    REFERENCES filing_documents(accession_number) ON DELETE CASCADE,
  section_key text NOT NULL,
  section_label text NOT NULL,
  item_code text,
  text_content text NOT NULL,
  char_count integer NOT NULL,
  content_hash text NOT NULL,
  parser_name text NOT NULL,
  parser_version text,
  extracted_at timestamptz DEFAULT now(),
  UNIQUE (accession_number, section_key)
);

CREATE INDEX IF NOT EXISTS idx_filing_sections_section_key
  ON filing_sections (section_key);
CREATE INDEX IF NOT EXISTS idx_filing_sections_accession
  ON filing_sections (accession_number);

COMMENT ON TABLE filing_documents IS
  'Cached primary filing document (text + HTML hash) so sections are never downloaded twice.';
COMMENT ON TABLE filing_sections IS
  'Item-based sections extracted from a filing. Absent means not found, never adjacent text.';

COMMIT;
