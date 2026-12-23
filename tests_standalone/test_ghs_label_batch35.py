# -*- coding: utf-8 -*-
"""Batch 3.5 standalone tests: GHS label template + data assembly.
Run: python3 -m pytest tests_standalone/ -q (or plain python3)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))

from services import ghs_label  # noqa: E402

PRODUCT = {"name": "乙醇溶液", "cas_number": "64-17-5",
           "net_content": "25 kg", "qr_content": "https://example.com/p/1"}
COMPANY = {"name": "ACME", "address": "1 Road", "phone": "123",
           "emergency_phone": "400-000"}


def make_msds(state="published", **label_over):
    label = {"signal_word": "危险", "pictograms": ["GHS02", "GHS07"],
             "h_codes": ["H225", "H319"],
             "p_codes": ["P210", "P305+P351+P338"],
             "classification_texts": ["易燃液体 类别2"]}
    label.update(label_over)
    return {"state": state, "version": 3, "lang": "zh_CN",
            "classification": {"label": label,
                               "transport": {"un_number": "UN1170"}},
            "components": [{"name_zh": "乙醇", "name_en": "ethanol",
                            "cas": "64-17-5", "percent": 95}]}


def make_template(**over):
    template = {"layout": "standard", "lang": "zh_CN",
                "size_preset": "100x150", "elements": {}}
    template.update(over)
    return template


class TestTemplateValidation(unittest.TestCase):
    def test_valid_presets(self):
        for preset in ("100x150", "80x50", "50x30", "a4"):
            self.assertEqual(
                ghs_label.validate_template(make_template(
                    size_preset=preset)), [])
        self.assertEqual(ghs_label.resolve_size(
            make_template(size_preset="80x50")), (80, 50))
        self.assertEqual(ghs_label.resolve_size(make_template(
            size_preset="custom", width_mm=60, height_mm=40)), (60, 40))

    def test_invalid(self):
        self.assertTrue(ghs_label.validate_template(
            make_template(size_preset="custom")))
        self.assertTrue(ghs_label.validate_template(make_template(
            size_preset="custom", width_mm=10, height_mm=10)))
        self.assertTrue(ghs_label.validate_template(make_template(
            layout="small")))  # 100mm wide is not a small label
        self.assertTrue(ghs_label.validate_template(make_template(
            elements={"pictograms": False, "signal_word": False,
                      "h_statements": False})))
        self.assertTrue(ghs_label.validate_template(make_template(
            elements={"bogus": True})))
        self.assertTrue(ghs_label.validate_template(
            make_template(lang="fr_FR")))

    def test_msds_lang_mapping(self):
        self.assertEqual(ghs_label.msds_lang_for_template(
            make_template(lang="en_US")), "en_US")
        self.assertEqual(ghs_label.msds_lang_for_template(
            make_template(lang="bilingual")), "zh_CN")


class TestBuildLabelData(unittest.TestCase):
    def test_published_only_hard_rule(self):
        for state in ("draft", "review", "superseded", None):
            with self.assertRaises(ValueError):
                ghs_label.build_label_data(
                    PRODUCT, make_msds(state=state), make_template())
        with self.assertRaises(ValueError):
            ghs_label.build_label_data(PRODUCT, None, make_template())

    def test_standard_label_same_source_as_msds(self):
        data = ghs_label.build_label_data(
            PRODUCT, make_msds(), make_template(),
            lot={"name": "LOT001", "production_date": "2026-12-23"},
            company=COMPANY, copies=2)
        self.assertEqual(data["pictograms"], ["GHS02", "GHS07"])
        self.assertEqual(data["signal_word"], "危险")
        self.assertEqual(data["signal_word_en"], "Danger")
        self.assertEqual(data["msds_version"], 3)
        self.assertTrue(any(s.startswith("H225")
                            for s in data["h_statements"]))
        self.assertTrue(any(s.startswith("P305+P351+P338")
                            for s in data["p_statements"]))
        self.assertTrue(any(s.startswith("H225")
                            for s in data["h_statements_en"]))
        self.assertEqual(data["lot_number"], "LOT001")
        self.assertEqual(data["components"][0]["cas"], "64-17-5")
        self.assertEqual(data["supplier"]["name"], "ACME")
        self.assertEqual(data["transport"], {})  # standard layout
        self.assertEqual(len(ghs_label.expand_copies([data])), 2)

    def test_element_switches(self):
        data = ghs_label.build_label_data(
            PRODUCT, make_msds(),
            make_template(elements={"p_statements": False,
                                    "components": False,
                                    "lot_number": False,
                                    "qr_code": False}),
            lot={"name": "LOT001"}, company=COMPANY)
        self.assertEqual(data["p_statements"], [])
        self.assertEqual(data["components"], [])
        self.assertEqual(data["lot_number"], "")
        self.assertEqual(data["qr_content"], "")
        self.assertTrue(data["h_statements"])  # untouched switch stays

    def test_small_layout_truncates_and_flags(self):
        many_p = ["P2%02d" % i for i in range(10)]
        data = ghs_label.build_label_data(
            PRODUCT, make_msds(p_codes=many_p),
            make_template(layout="small", size_preset="50x30"),
            company=COMPANY)
        self.assertEqual(len(data["p_statements"]),
                         ghs_label.SMALL_MAX_P_LINES)
        self.assertTrue(data["statements_truncated"])

    def test_transport_layout_carries_un(self):
        data = ghs_label.build_label_data(
            PRODUCT, make_msds(), make_template(layout="transport"),
            company=COMPANY)
        self.assertEqual(data["transport"].get("un_number"), "UN1170")

    def test_unknown_code_marked_not_dropped(self):
        data = ghs_label.build_label_data(
            PRODUCT, make_msds(h_codes=["H999"]), make_template(),
            company=COMPANY)
        self.assertEqual(len(data["h_statements"]), 1)
        self.assertIn("H999", data["h_statements"][0])
        self.assertIn("待确认", data["h_statements"][0])


if __name__ == "__main__":
    unittest.main()
