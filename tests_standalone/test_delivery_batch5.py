# -*- coding: utf-8 -*-
"""Batch 5 delivery-package pure-logic tests."""
import io
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))
from services import delivery  # noqa: E402

PRODUCTS = [
    {"name": "Cleaner/A", "docs": {
        "msds": [{"id": 1, "state": "published", "version": 2,
                  "sort_key": "2"},
                 {"id": 2, "state": "draft", "version": 3,
                  "sort_key": "3"}],
        "coa": [{"id": 5, "state": "published", "sort_key": "2026-12-01"}],
        "tds": []}},
    {"name": "NoDocs", "docs": {"msds": [], "coa": [], "tds": []}},
]


def test_plan_selects_published_and_reports_missing():
    entries, missing = delivery.plan_package(
        PRODUCTS, {"msds", "coa", "tds", "label"})
    names = [e["filename"] for e in entries]
    assert "Cleaner_A/Cleaner_A_MSDS_v2.pdf" in names
    assert "Cleaner_A/Cleaner_A_GHS_Label.pdf" in names
    assert any("Cleaner/A: TDS" in m for m in missing)
    assert any("NoDocs: MSDS" in m for m in missing)
    assert any("NoDocs: GHS label" in m for m in missing)


def test_manifest_and_zip():
    entries, missing = delivery.plan_package(PRODUCTS, {"msds"})
    text = delivery.manifest_text(entries, missing)
    assert "Missing" in text and "NoDocs" in text
    blob = delivery.build_zip({"a/b.pdf": b"%PDF", "MANIFEST.txt": b"x"})
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        assert sorted(zf.namelist()) == ["MANIFEST.txt", "a/b.pdf"]
