"""Unit tests for the delisted-constituent seeder."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from scripts.fetch_delisted_companies import (
    MapRow,
    company_state,
    load_map,
)

MAP_PATH = Path(__file__).resolve().parents[2] / "data" / "delisted_cik_map.csv"
ALLOWED_SOURCES = {
    "wayback-snapshot",
    "wikipedia-name+sec-cik-lookup",
}


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "map.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_map_normalizes_ticker_and_cik(tmp_path):
    path = _write(
        tmp_path,
        "ticker,cik,source\n"
        " aaba ,1011006,wayback-snapshot\n"
        "AET,0001122304,wikipedia-name+sec-cik-lookup\n",
    )

    rows = load_map(path)

    assert rows == [
        MapRow("AABA", "0001011006", "wayback-snapshot"),
        MapRow("AET", "0001122304", "wikipedia-name+sec-cik-lookup"),
    ]


def test_load_map_rejects_duplicate_tickers(tmp_path):
    path = _write(
        tmp_path,
        "ticker,cik,source\nAABA,1011006,x\nAABA,1011007,x\n",
    )

    with pytest.raises(ValueError, match="duplicate ticker"):
        load_map(path)


def test_load_map_rejects_invalid_cik(tmp_path):
    path = _write(tmp_path, "ticker,cik,source\nAABA,not-a-cik,x\n")

    with pytest.raises(ValueError, match="invalid map row"):
        load_map(path)


def test_company_state_marks_long_gap_as_delisted():
    is_active, delisted_at = company_state(date(2023, 1, 6), date(2026, 12, 9))

    assert is_active is False
    assert delisted_at == date(2023, 1, 6)


def test_company_state_keeps_recent_filer_active():
    is_active, delisted_at = company_state(date(2026, 2, 19), date(2026, 12, 9))

    assert is_active is True
    assert delisted_at is None


def test_company_state_without_filings_defaults_to_active():
    assert company_state(None, date(2026, 12, 9)) == (True, None)


def test_committed_map_is_complete_and_unique():
    rows = load_map(MAP_PATH)

    assert len(rows) >= 150
    assert len({row.ticker for row in rows}) == len(rows)
    assert all(len(row.cik) == 10 and row.cik.isdigit() for row in rows)
    assert {row.source for row in rows} <= ALLOWED_SOURCES
    assert {"AET", "AABA", "MON"} <= {row.ticker for row in rows}
