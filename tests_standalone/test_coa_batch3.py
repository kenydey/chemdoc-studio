# -*- coding: utf-8 -*-
"""Batch 3 standalone tests: COA verdict logic + bilingual MSDS data.
Run: python3 -m pytest tests_standalone/ -q (or plain python3)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))

from services import coa, hp_statements, msds_sections  # noqa: E402


class TestCoaVerdict(unittest.TestCase):
    def test_range(self):
        self.assertEqual(coa.judge_line("5.0-7.0", "6.2"), "pass")
        self.assertEqual(coa.judge_line("5.0 ~ 7.0", "7.0"), "pass")
        self.assertEqual(coa.judge_line("5.0-7.0", "7.1"), "fail")

    def test_bounds(self):
        self.assertEqual(coa.judge_line("≤10", "10"), "pass")
        self.assertEqual(coa.judge_line(">=95%", "94.9"), "fail")
        self.assertEqual(coa.judge_line("95% min", "96"), "pass")
        self.assertEqual(coa.judge_line("0.5 max", "0.6"), "fail")
        self.assertEqual(coa.judge_line("不大于 3", "2"), "pass")

    def test_text_spec_pending_then_manual(self):
        self.assertEqual(coa.judge_line("无色透明液体", "无色透明"), "pending")
        self.assertEqual(
            coa.judge_line("无色透明液体", "无色透明", "pass"), "pass")
        self.assertEqual(coa.judge_line("5-7", ""), "pending")
        self.assertEqual(coa.judge_line("", "6"), "pending")

    def test_overall_and_publishable(self):
        self.assertEqual(coa.overall_verdict(["pass", "pass"]), "pass")
        self.assertEqual(coa.overall_verdict(["pass", "fail"]), "fail")
        self.assertEqual(coa.overall_verdict(["pass", "pending"]), "pending")
        self.assertEqual(coa.overall_verdict([]), "pending")
        self.assertTrue(coa.publishable(["pass", "fail"]))
        self.assertFalse(coa.publishable(["pending"]))
        self.assertFalse(coa.publishable([]))


class TestBilingual(unittest.TestCase):
    def _sections(self, lang):
        return msds_sections.build_sections(
            {"name": "Blend", "company_name": "ACME"},
            [{"name_zh": "乙醇", "name_en": "ethanol", "cas": "64-17-5",
              "percent": 100, "function": "solvent"}],
            {"label": {"signal_word": "危险", "h_codes": ["H225"],
                       "p_codes": ["P210", "P305+P351+P338"],
                       "classifications": ["Flam. Liq. 2"],
                       "classification_texts": ["易燃液体 类别2"],
                       "pictograms": ["GHS02"]}},
            lang=lang)

    def test_english_sections(self):
        secs = self._sections("en_US")
        self.assertEqual(len(secs), 16)
        self.assertEqual(secs[0]["title"], "Identification")
        self.assertEqual(secs[15]["title"], "Other Information")
        sec2 = dict(secs[1]["rows"])
        self.assertEqual(sec2["Signal Word"], "Danger")
        self.assertIn("Highly flammable", sec2["Hazard Statements"])
        self.assertIn("IF IN EYES", sec2["Precautionary Statements"])
        self.assertEqual(sec2["GHS Hazard Classes"], "Flam. Liq. 2")
        self.assertEqual(secs[2]["rows"][1][0], "ethanol")
        # no fixed Chinese label survives in row labels
        for sec in secs:
            for row in sec["rows"]:
                self.assertFalse(
                    any("\u4e00" <= c <= "\u9fff" for c in row[0]),
                    (sec["number"], row))

    def test_chinese_unchanged(self):
        secs = self._sections("zh_CN")
        self.assertEqual(secs[0]["title"], "化学品及企业标识")
        self.assertIn("高度易燃", dict(secs[1]["rows"])["危险性说明"])

    def test_english_hp_unknown_marked(self):
        lines = hp_statements.expand_codes(["H999"], lang="en_US")
        self.assertIn("to be confirmed", lines[0])


if __name__ == "__main__":
    unittest.main()
