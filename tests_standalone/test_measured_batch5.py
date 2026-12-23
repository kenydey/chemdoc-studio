# -*- coding: utf-8 -*-
"""Batch 5 measured-data tests: mapping + engine override effect."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio", "services"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))
from classification import assess_mixture  # noqa: E402
from services import measured_data  # noqa: E402


def test_mapping_skips_empty():
    props = measured_data.mixture_properties({
        "measured_flash_point_c": 13.0, "measured_ph": None,
        "measured_appearance": "无色液体", "unknown": 1})
    assert props == {"flash_point_c": 13.0, "appearance": "无色液体"}


def test_validation():
    assert measured_data.validate_measured({"measured_ph": 15})
    assert not measured_data.validate_measured({"measured_ph": 7.0})


def test_measured_flash_point_drives_flam_liq_category():
    ingredient = [{"chinese_name": "溶剂", "cas_number": "64-17-5",
                   "concentration": "100"}]
    per = [{"raw": {"h_codes": []}}]
    props = measured_data.mixture_properties({
        "measured_flash_point_c": 40.0,
        "measured_boiling_point_c": 78.0})
    a = assess_mixture(ingredient, per, mixture_properties=props)
    classes = [h.hazard_class for h in a.hazards]
    assert "Flam. Liq. 3" in classes
    assert "H226" in a.label.h_codes
