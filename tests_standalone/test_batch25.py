# -*- coding: utf-8 -*-
"""v25 tests: GB 6944 precedence, rich GB/JT transport fields, exposure/tox/eco text."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))
from services import (exposure_controls, gb6944_precedence, jtt617_rules,
                      msds_sections, retrieval_data)


class Batch25Tests(unittest.TestCase):
    def test_gb6944_precedence(self):
        self.assertEqual(gb6944_precedence.resolve_precedence(
            "3", "II", "8", "II", state="liquid"), "3")
        self.assertEqual(gb6944_precedence.resolve_precedence(
            "3", "III", "8", "II", state="liquid"), "8")
        self.assertEqual(gb6944_precedence.resolve_precedence(
            "6.1", "II", "8", "II", route="oral", state="liquid"), "8")

    def test_transport_rich_fields(self):
        rows = retrieval_data.transport_for_un("1230")
        gb = [r for r in rows if r["mode"] == "GB12268"][0]
        jt = [r for r in rows if r["mode"] == "JTT617"][0]
        self.assertTrue(gb["packaging"])
        self.assertTrue(gb["limited_quantity"])
        self.assertTrue(gb["excepted_quantity"])
        self.assertTrue(jt["packaging"])
        self.assertTrue(jt["transport_category"])
        self.assertTrue(jtt617_rules.tunnel_restriction(jt["transport_category"]))

    def test_exposure_controls_hazard_driven(self):
        plain = exposure_controls.recommend_exposure_controls({"hazards": []})
        haz = exposure_controls.recommend_exposure_controls(
            {"hazards": [{"hazard_key": "flam_liq"},
                         {"hazard_key": "skin_corr"},
                         {"hazard_key": "acute"}]})
        self.assertNotEqual(plain["工程控制"], haz["工程控制"])
        self.assertIn("防爆", haz["工程控制"])
        self.assertIn("洗眼", haz["工程控制"])

    def test_tox_and_eco_detail(self):
        assessment = {
            "acute_toxicity": {"oral": {
                "ate": 123.45, "unit": "mg/kg",
                "classification": "Acute Tox. 4",
                "contributions": [{"component": "A", "mass_percent": 100,
                                   "ate": 123.45}]}},
            "ecotoxicity": {
                "acute": {"sums": {"1": 10.0, "2": 5.0}, "w2": 105.0,
                          "w3": 1050.0},
                "chronic": {"sums": {"1": 0.0, "2": 30.0}},
                "components": [{"name": "A", "acute_category": 1,
                                "chronic_category": 2,
                                "acute_endpoint_mg_l": 0.5}]},
            "hazards": [{"hazard_key": "aquatic_acute",
                         "name": "Aquatic Acute 1", "h_codes": ["H400"]}],
        }
        tox = msds_sections._tox_text(assessment)
        self.assertIn("经口", tox)
        self.assertIn("ATE_mix", tox)
        self.assertIn("C=100%", tox)
        rows = dict(msds_sections._section12_rows(assessment))
        self.assertIn("水生环境危害（急性加和）", rows)
        self.assertIn("Aquatic Acute 1", rows["水生环境分类结果"])
        self.assertNotIn("{", rows["生态毒性"])

    def test_section14_gb_jt_rows(self):
        rows = dict(msds_sections._section14_rows({"transport": {
            "un_number": "UN 1230", "shipping_name": "METHANOL",
            "hazard_class": "3", "packing_group": "II",
            "limited_quantity": "1 L", "excepted_quantity": "E2",
            "packing_method": "P001",
            "jtt617_packaging": "P001: test",
            "jtt617_hazard_id": "33",
            "jtt617_tunnel_restriction": "2(D/E)",
        }}))
        self.assertEqual(rows["有限数量"], "1 L")
        self.assertEqual(rows["例外数量"], "E2")
        self.assertEqual(rows["JT/T 617 包装说明"], "P001: test")
        self.assertEqual(rows["JT/T 617 危险性识别号"], "33")
        self.assertEqual(rows["JT/T 617 隧道限制"], "2(D/E)")


if __name__ == "__main__":
    unittest.main()
