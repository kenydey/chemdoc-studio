# -*- coding: utf-8 -*-
"""Batch 5 SDS consistency validation tests."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))
from services import consistency  # noqa: E402

SECTIONS = [{"number": i} for i in range(1, 17)]


def _assessment(**label):
    base = {"signal_word": "危险", "pictograms": ["GHS02", "GHS07"],
            "h_codes": ["H225", "H319"], "p_codes": ["P210"]}
    base.update(label)
    return {"input_valid": True, "label": base,
            "hazards": [{"hazard_class": "Flam. Liq. 2"}],
            "transport": {"un": "1170"}, "unresolved": []}


def test_consistent_passes():
    errors, warnings = consistency.check_consistency(
        _assessment(), SECTIONS, known_hp={"H225", "H319", "P210"})
    assert errors == [] and warnings == []


def test_missing_pictogram_and_signal_mismatch_block():
    errors, _ = consistency.check_consistency(
        _assessment(pictograms=["GHS07"], signal_word="警告"), SECTIONS)
    assert any("GHS02" in e for e in errors)
    assert any("危险" in e for e in errors)


def test_incomplete_sections_and_unknown_statement():
    errors, warnings = consistency.check_consistency(
        _assessment(), SECTIONS[:15], known_hp={"H225"})
    assert any("missing: 16" in e for e in errors)
    assert any("H319" in w for w in warnings)


def test_no_hazard_no_error():
    errors, _ = consistency.check_consistency(
        {"input_valid": True, "label": {}, "hazards": []}, SECTIONS)
    assert errors == []
