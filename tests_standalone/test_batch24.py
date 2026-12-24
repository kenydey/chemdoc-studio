# -*- coding: utf-8 -*-
"""Batch 2 (v24) pure logic tests: imports, TDS sections, layout, OEL conflicts."""
import io
import os
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))
from services import (delivery, formula_import, ghs_label_scene,  # noqa: E402
                      legacy_doc_import, oel_conflicts)


class Batch24Tests(unittest.TestCase):
    def test_formula_csv(self):
        rows = formula_import.parse_csv_bytes(
            "CAS,中文名,英文名,百分比,作用\n7732-18-5,水,Water,100,溶剂\n"
            .encode("utf-8"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["percent"], 100.0)
        self.assertFalse(rows[0]["errors"])

    def test_tds_and_msds_parse(self):
        tds = legacy_doc_import.parse_tds_text(
            "1. 产品简介\n测试简介\n2. 产品应用\n测试应用\n3. 所需化学品\nA\tB\nX\t1")
        self.assertEqual(len(tds["sections"]), 9)
        self.assertEqual(tds["sections"][0]["content"], "测试简介")
        self.assertTrue(tds["sections"][2]["table_json"])
        msds = legacy_doc_import.parse_msds_text(
            "1. 化学品及企业标识\n产品名称：测试\n2. 危险性概述\n信号词：危险\n"
            "3. 成分/组成信息\n水：100%")
        self.assertEqual(len(msds["sections"]), 16)
        self.assertTrue(msds["sections"][0]["rows"])

    def test_docx_extract(self):
        xml = ('<?xml version="1.0"?><w:document '
               'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
               '<w:body><w:p><w:r><w:t>1. 产品简介</w:t></w:r></w:p>'
               '<w:p><w:r><w:t>测试内容</w:t></w:r></w:p></w:body></w:document>')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("word/document.xml", xml)
        text = legacy_doc_import.extract_file("a.docx", buf.getvalue())
        self.assertIn("测试内容", text)

    def test_auto_layout_and_fixed_pictogram(self):
        scene = {
            "canvas": {"width_mm": 100, "height_mm": 150},
            "items": [
                {"id": "b", "type": "border", "x_mm": 0, "y_mm": 0,
                 "width_mm": 100, "height_mm": 150, "visible": True, "z": 0},
                {"id": "n", "type": "text", "role": "product_name",
                 "x_mm": 80, "y_mm": 80, "width_mm": 10, "height_mm": 5,
                 "font_size_pt": 12, "visible": True, "z": 5},
                {"id": "h", "type": "text", "role": "h_statement",
                 "x_mm": 0, "y_mm": 0, "width_mm": 10, "height_mm": 2,
                 "font_size_pt": 8, "visible": True, "z": 6},
                {"id": "p", "type": "pictogram", "role": "pictograms",
                 "pictogram_code": "GHS07", "x_mm": 1, "y_mm": 1,
                 "width_mm": 20, "height_mm": 20, "visible": True, "z": 7},
            ],
        }
        roles = {"product_name": "产品名称", "h_statement": "H302 吞咽有害",
                 "pictograms": ["GHS02", "GHS05"]}
        laid = ghs_label_scene.auto_layout(scene, roles)
        for it in laid["items"]:
            self.assertLessEqual(it["x_mm"] + it["width_mm"], 100.01)
            self.assertLessEqual(it["y_mm"] + it["height_mm"], 150.01)
        resolved = ghs_label_scene.resolve_items(laid, roles)
        p = [x for x in resolved if x["type"] == "pictogram"][0]
        self.assertEqual(p["pictograms"], ["GHS07"])
        self.assertLess(
            [x for x in laid["items"] if x["id"] == "n"][0]["y_mm"], 40)

    def test_oel_conflicts(self):
        rows = [
            {"source": "OSHA PEL", "limit_type": "TWA", "value": "10 ppm"},
            {"source": "ACGIH TLV", "limit_type": "TWA", "value": "25 ppm"},
            {"source": "GBZ 2.1-2019", "limit_type": "PC-TWA",
             "value": "6 mg/m³"},
        ]
        notes = oel_conflicts.conflict_notes("71-43-2", rows)
        self.assertTrue(any("OSHA PEL" in n and "ACGIH TLV" in n for n in notes))
        self.assertEqual(oel_conflicts.conflict_notes(
            "71-43-2", [rows[0]]), [])

    def test_delivery_all_versions(self):
        products = [{"name": "P", "docs": {
            "msds": [
                {"id": 1, "state": "published", "version": 1,
                 "sort_key": "1|2026-01-01", "date": "2026-01-01"},
                {"id": 2, "state": "published", "version": 2,
                 "sort_key": "2|2026-02-01", "date": "2026-02-01"},
            ], "tds": [], "coa": []}}]
        entries, missing = delivery.plan_package(products, {"msds"},
                                                 latest_only=False)
        self.assertEqual(len(entries), 2)
        self.assertFalse(missing)
        entries, _ = delivery.plan_package(products, {"msds"}, latest_only=True)
        self.assertEqual(len(entries), 1)
        self.assertIn("_v2", entries[0]["filename"])


if __name__ == "__main__":
    unittest.main()
