"""Unit tests for filing section extraction (hermetic: no network)."""

from __future__ import annotations

from financial_database.providers.sec.filing_sections import (
    SECTION_TARGETS_10K,
    ExtractedSection,
    extract_sections_from_document,
    section_targets,
    sha256_text,
)


class FakeDocument:
    """Duck-typed stand-in for edgar.documents.Document."""

    def __init__(self, sections: dict[str, str]):
        self._sections = sections

    def get_available_sec_sections(self) -> list[str]:
        return list(self._sections)

    def get_sec_section(self, anchor: str) -> str | None:
        return self._sections.get(anchor)


def _by_key(sections: list[ExtractedSection]) -> dict[str, ExtractedSection]:
    return {section.section_key: section for section in sections}


def test_extracts_known_10k_items():
    doc = FakeDocument(
        {
            "part_i_item_1": "Item 1. Business ...",
            "part_i_item_1a": "Item 1A. Risk Factors ...",
            "part_ii_item_7": "Item 7. MD&A ...",
            "part_ii_item_8": "Item 8. Financial Statements ...",
        }
    )

    sections = _by_key(extract_sections_from_document(doc, "10-K"))

    assert set(sections) == {"business", "risk_factors", "mda", "financial_statements"}
    assert sections["risk_factors"].item_code == "1A"
    assert sections["risk_factors"].char_count == len("Item 1A. Risk Factors ...")


def test_missing_item_is_absent_not_filled_with_adjacent_text():
    doc = FakeDocument({"part_i_item_1a": "Item 1A. Risk Factors ..."})

    sections = _by_key(extract_sections_from_document(doc, "10-K"))

    assert "mda" not in sections
    assert "business" not in sections


def test_empty_section_text_is_skipped():
    doc = FakeDocument({"part_i_item_1a": "   \n  "})

    assert extract_sections_from_document(doc, "10-K") == []


def test_unsupported_form_extracts_nothing():
    doc = FakeDocument({"part_i_item_1": "Item 1. Business ..."})

    assert extract_sections_from_document(doc, "8-K") == []


def test_20f_uses_its_own_item_numbering():
    doc = FakeDocument(
        {
            "part_i_item_3": "Item 3. Key Information ...",
            "part_i_item_4": "Item 4. Information on the Company ...",
            "part_i_item_5": "Item 5. Operating and Financial Review ...",
            "part_iii_item_18": "Item 18. Financial Statements ...",
        }
    )

    sections = _by_key(extract_sections_from_document(doc, "20-F"))

    assert sections["business"].item_code == "4"
    assert sections["risk_factors"].item_code == "3"
    assert sections["mda"].item_code == "5"
    assert sections["financial_statements"].item_code == "18"


def test_amended_20f_uses_the_20f_targets():
    assert section_targets("20-F/A") is section_targets("20-F")


def test_content_hash_is_deterministic_and_content_sensitive():
    doc = FakeDocument({"part_i_item_1a": "Item 1A. Risk Factors ..."})

    first = extract_sections_from_document(doc, "10-K")[0]
    second = extract_sections_from_document(doc, "10-K")[0]
    changed = FakeDocument({"part_i_item_1a": "Item 1A. Other text ..."})
    third = extract_sections_from_document(changed, "10-K")[0]

    assert first.content_hash == second.content_hash == sha256_text(first.text_content)
    assert first.content_hash != third.content_hash


def test_every_target_anchor_is_a_known_10k_key():
    for _label, _item, anchors in SECTION_TARGETS_10K.values():
        assert anchors
        assert all(anchor.startswith("part_") for anchor in anchors)
