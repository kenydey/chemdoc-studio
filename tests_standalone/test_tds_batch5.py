# -*- coding: utf-8 -*-
"""Batch 5 TDS pure-logic tests."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))
from services import tds  # noqa: E402


def test_spec_prefill_from_coa_template():
    rows = tds.spec_lines_from_coa_template([
        {"item_name": "pH", "spec_range": "5.0-7.0", "unit": "",
         "method": "GB/T 9724"},
        {"item_name": " ", "spec_range": "x"}])
    assert len(rows) == 1 and rows[0]["item_name"] == "pH"


def test_publish_gate():
    errors, warnings = tds.validate_tds({}, [])
    assert len(errors) == 2 and warnings
    errors, warnings = tds.validate_tds(
        {"description": "d", "application": "a", "usage": "u",
         "storage": "s", "packaging": "p"},
        [{"item_name": "pH", "spec_range": ""}])
    assert errors and not warnings
    errors, _ = tds.validate_tds(
        {"description": "d"},
        [{"item_name": "pH", "spec_range": "5-7"}])
    assert not errors


def test_fingerprint_changes_with_content():
    a = tds.tds_fingerprint({"description": "d"}, [], "zh_CN")
    b = tds.tds_fingerprint({"description": "e"}, [], "zh_CN")
    assert a != b and len(a) == 64
