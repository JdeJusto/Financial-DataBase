"""Repository for extracted filing documents and Item sections."""

from __future__ import annotations

from collections.abc import Iterable

import psycopg

from financial_database.providers.sec.filing_sections import ExtractedSection


class FilingSectionRepository:
    """Reads/writes ``filing_documents`` and ``filing_sections``."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self.conn = conn

    def upsert_document(
        self,
        *,
        accession_number: str,
        cik: str,
        form: str,
        filing_date: str,
        primary_document_url: str | None,
        raw_text: str | None,
        raw_html_hash: str | None,
        byte_size: int | None,
    ) -> None:
        """Insert or refresh one cached filing document."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO filing_documents (
                    accession_number, cik, form, filing_date,
                    primary_document_url, raw_text, raw_html_hash, byte_size
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (accession_number) DO UPDATE SET
                    cik = EXCLUDED.cik,
                    form = EXCLUDED.form,
                    filing_date = EXCLUDED.filing_date,
                    primary_document_url = EXCLUDED.primary_document_url,
                    raw_text = EXCLUDED.raw_text,
                    raw_html_hash = EXCLUDED.raw_html_hash,
                    byte_size = EXCLUDED.byte_size,
                    fetched_at = now()
                """,
                (
                    accession_number,
                    cik,
                    form,
                    filing_date,
                    primary_document_url,
                    raw_text,
                    raw_html_hash,
                    byte_size,
                ),
            )

    def replace_sections(
        self, accession_number: str, sections: Iterable[ExtractedSection]
    ) -> int:
        """Replace all sections of one accession; returns how many were written.

        A re-extraction must not leave stale rows behind (e.g. a 10-K/A that
        drops an Item), so the accession's rows are deleted first.
        """
        rows = list(sections)
        with self.conn.cursor() as cur:
            cur.execute(
                "DELETE FROM filing_sections WHERE accession_number = %s",
                (accession_number,),
            )
            for section in rows:
                cur.execute(
                    """
                    INSERT INTO filing_sections (
                        accession_number, section_key, section_label,
                        item_code, text_content, char_count, content_hash,
                        parser_name, parser_version
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (accession_number, section_key) DO UPDATE SET
                        section_label = EXCLUDED.section_label,
                        item_code = EXCLUDED.item_code,
                        text_content = EXCLUDED.text_content,
                        char_count = EXCLUDED.char_count,
                        content_hash = EXCLUDED.content_hash,
                        parser_name = EXCLUDED.parser_name,
                        parser_version = EXCLUDED.parser_version,
                        extracted_at = now()
                    """,
                    (
                        accession_number,
                        section.section_key,
                        section.section_label,
                        section.item_code,
                        section.text_content,
                        section.char_count,
                        section.content_hash,
                        section.parser_name,
                        section.parser_version,
                    ),
                )
        return len(rows)

    def get_sections(self, accession_number: str) -> list[dict]:
        """All sections for one filing, ordered by item."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT section_key, section_label, item_code, char_count,
                       content_hash, parser_name, parser_version, extracted_at
                FROM filing_sections
                WHERE accession_number = %s
                ORDER BY item_code NULLS LAST, section_key
                """,
                (accession_number,),
            )
            return [dict(row) for row in cur.fetchall()]

    def get_latest_section(self, ticker: str, section_key: str) -> dict | None:
        """Latest extracted section of a kind for a ticker's filings."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT fs.accession_number, fi.filing_date, fi.form,
                       fs.section_key, fs.section_label, fs.item_code,
                       fs.text_content, fs.char_count, fs.content_hash,
                       fs.parser_name, fs.parser_version, fs.extracted_at
                FROM filing_sections fs
                JOIN filings fi ON fi.accession_number = fs.accession_number
                JOIN company_listings cl ON cl.company_id = fi.company_id
                WHERE upper(cl.ticker) = upper(%s)
                  AND fs.section_key = %s
                  AND cl.is_active
                ORDER BY fi.filing_date DESC, fs.extracted_at DESC
                LIMIT 1
                """,
                (ticker, section_key),
            )
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def count_sections(self) -> dict[str, int]:
        """Rows per section key (diagnostics for the pilot)."""
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT section_key, count(*) FROM filing_sections "
                "GROUP BY section_key ORDER BY 2 DESC"
            )
            return {row["section_key"]: row["count"] for row in cur.fetchall()}
