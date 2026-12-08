"""Integration tests for FilingSectionRepository (live PostgreSQL)."""

from __future__ import annotations

from financial_database.db.repositories.filing_section_repository import (
    FilingSectionRepository,
)
from financial_database.providers.sec.filing_sections import ExtractedSection


def _section(key: str, text: str, item: str = "1A") -> ExtractedSection:
    return ExtractedSection(
        section_key=key,
        section_label=f"Item {item} - {key}",
        item_code=item,
        text_content=text,
        char_count=len(text),
        content_hash=f"hash-{key}-{len(text)}",
    )


def _document(repo: FilingSectionRepository, accession: str) -> None:
    repo.upsert_document(
        accession_number=accession,
        cik="0000320193",
        form="10-K",
        filing_date="2026-10-30",
        primary_document_url="https://example.test/aapl.htm",
        raw_text="<html>cached</html>",
        raw_html_hash="abc123",
        byte_size=18,
    )


def test_upsert_and_read_sections(db_connection):
    repo = FilingSectionRepository(db_connection)
    accession = "test-0000-01"
    _document(repo, accession)

    written = repo.replace_sections(
        accession, [_section("risk_factors", "Item 1A. Risk ...")]
    )
    db_connection.commit()

    assert written == 1
    sections = repo.get_sections(accession)
    assert [s["section_key"] for s in sections] == ["risk_factors"]


def test_replace_sections_removes_stale_rows(db_connection):
    repo = FilingSectionRepository(db_connection)
    accession = "test-0000-02"
    _document(repo, accession)
    repo.replace_sections(
        accession,
        [_section("risk_factors", "old"), _section("mda", "old mda", item="7")],
    )

    repo.replace_sections(accession, [_section("risk_factors", "new")])
    db_connection.commit()

    assert [s["section_key"] for s in repo.get_sections(accession)] == ["risk_factors"]


def test_upsert_document_is_idempotent(db_connection):
    repo = FilingSectionRepository(db_connection)
    accession = "test-0000-03"
    _document(repo, accession)
    _document(repo, accession)
    db_connection.commit()

    with db_connection.cursor() as cur:
        cur.execute(
            "SELECT count(*) AS count FROM filing_documents WHERE accession_number = %s",
            (accession,),
        )
        assert cur.fetchone()["count"] == 1


def test_count_sections_reports_rows(db_connection):
    repo = FilingSectionRepository(db_connection)
    accession = "test-0000-04"
    _document(repo, accession)
    repo.replace_sections(accession, [_section("risk_factors", "x")])
    db_connection.commit()

    counts = repo.count_sections()

    assert counts.get("risk_factors", 0) >= 1
