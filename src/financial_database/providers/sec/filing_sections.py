"""Item-based section extraction from SEC filings (10-K/20-F).

Uses ``edgartools`` to fetch the primary document and split it into SEC
sections. A section the parser cannot locate is simply absent from the
result: adjacent text is never substituted for a missing Item.

The module is import-safe without edgartools installed (the import is lazy),
so the rest of Financial-DataBase keeps working when the ``filings`` extra is
not installed.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

PARSER_NAME = "edgartools"
PARSER_VERSION = "6.5.0"

#: section_key -> (label, item code, candidate anchors in priority order).
#: Anchors are the keys returned by ``edgar.documents.Document``
#: ``get_available_sec_sections()``.
SECTION_TARGETS_10K: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "business": ("Item 1 - Business", "1", ("part_i_item_1",)),
    "risk_factors": ("Item 1A - Risk Factors", "1A", ("part_i_item_1a",)),
    "properties": ("Item 2 - Properties", "2", ("part_i_item_2",)),
    "legal_proceedings": ("Item 3 - Legal Proceedings", "3", ("part_i_item_3",)),
    "mda": (
        "Item 7 - Management's Discussion and Analysis",
        "7",
        ("part_ii_item_7",),
    ),
    "market_risk": ("Item 7A - Market Risk", "7A", ("part_ii_item_7a",)),
    "financial_statements": (
        "Item 8 - Financial Statements",
        "8",
        ("part_ii_item_8",),
    ),
    "controls": ("Item 9A - Controls and Procedures", "9A", ("part_ii_item_9a",)),
}

#: 20-F uses a different item numbering (Item 3 key information incl. risk
#: factors, Item 4 information on the company, Item 5 operating/financial
#: review, Item 18 financial statements).
SECTION_TARGETS_20F: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "business": ("Item 4 - Information on the Company", "4", ("part_i_item_4",)),
    "risk_factors": ("Item 3 - Key Information", "3", ("part_i_item_3",)),
    "mda": ("Item 5 - Operating and Financial Review", "5", ("part_i_item_5",)),
    "financial_statements": (
        "Item 18 - Financial Statements",
        "18",
        ("part_iii_item_18",),
    ),
}

SUPPORTED_FORMS = frozenset({"10-K", "10-K/A", "20-F", "20-F/A"})


@dataclass(frozen=True)
class ExtractedSection:
    """One parsed Item section, ready to persist."""

    section_key: str
    section_label: str
    item_code: str | None
    text_content: str
    char_count: int
    content_hash: str
    parser_name: str = PARSER_NAME
    parser_version: str = PARSER_VERSION


def section_targets(
    form: str,
) -> dict[str, tuple[str, str, tuple[str, ...]]]:
    """Targets for a form (20-F family uses its own numbering)."""
    return (
        SECTION_TARGETS_20F if form.upper().startswith("20-F") else SECTION_TARGETS_10K
    )


def sha256_text(text: str) -> str:
    """Deterministic sha256 of the extracted text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def extract_sections_from_document(doc, form: str) -> list[ExtractedSection]:
    """Extract the target sections from an already-parsed edgar Document.

    ``doc`` needs ``get_available_sec_sections()`` and
    ``get_sec_section(anchor)`` (duck-typed so tests stay hermetic).
    Unsupported forms and missing Items yield no row for that section.
    """
    if form.upper() not in SUPPORTED_FORMS:
        return []
    available = set(doc.get_available_sec_sections())
    extracted: list[ExtractedSection] = []
    for section_key, (label, item_code, anchors) in section_targets(form).items():
        anchor = next(
            (candidate for candidate in anchors if candidate in available), None
        )
        if anchor is None:
            continue
        text = (doc.get_sec_section(anchor) or "").strip()
        if not text:
            continue
        extracted.append(
            ExtractedSection(
                section_key=section_key,
                section_label=label,
                item_code=item_code,
                text_content=text,
                char_count=len(text),
                content_hash=sha256_text(text),
            )
        )
    return extracted


def _edgar():
    """Import edgartools lazily (only when the ``filings`` extra is installed)."""
    try:
        import edgar
        from edgar.documents import parse_html
    except ImportError as exc:  # pragma: no cover - depends on the install
        raise RuntimeError(
            "edgartools is not installed: install the 'filings' extra "
            '(pip install -e ".[filings]")'
        ) from exc
    return edgar, parse_html


def fetch_filing_document(
    *,
    cik: str,
    company: str,
    form: str,
    filing_date: str,
    accession_number: str,
    identity: str | None = None,
) -> tuple[str, str]:
    """Fetch the primary document of a filing from EDGAR.

    Returns ``(html, url)``. Raises on network/EDGAR errors so the caller can
    decide whether to retry or skip.
    """
    edgar, _parse_html = _edgar()
    if identity:
        edgar.set_identity(identity)
    filing = edgar.Filing(
        cik=int(str(cik).lstrip("0") or 0),
        company=company,
        form=form,
        filing_date=filing_date,
        accession_no=accession_number,
    )
    attachment = filing.document
    return attachment.content, getattr(attachment, "url", None)


def extract_sections(
    *,
    cik: str,
    company: str,
    form: str,
    filing_date: str,
    accession_number: str,
    identity: str | None = None,
) -> tuple[str, str, list[ExtractedSection]]:
    """Fetch a filing and extract its sections.

    Returns ``(html, url, sections)``.
    """
    _edgar_mod, parse_html = _edgar()
    html, url = fetch_filing_document(
        cik=cik,
        company=company,
        form=form,
        filing_date=filing_date,
        accession_number=accession_number,
        identity=identity,
    )
    document = parse_html(html)
    return html, url, extract_sections_from_document(document, form)
