# -*- coding: utf-8 -*-
"""Batch 2 standalone tests: classification engine (golden cases adapted
from MSDS-Generator tests/test_classification_engine.py @ fef7fe1),
16-section builder, workflow state machine, H/P expansion.
Run: python3 -m pytest tests_standalone/ -q  (or plain python3)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio", "services"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))

from classification import assess_mixture  # noqa: E402
from services import hp_statements, msds_sections, msds_workflow  # noqa: E402


def _component(name="X", cas="1-1-1", pct=100.0, classifications=None,
               h_codes=None):
    return ({"chinese_name": name, "cas_number": cas,
             "concentration": str(pct)},
            {"raw": {"ghs_classification": list(classifications or []),
                     "h_codes": list(h_codes or [])}})


def _assess(*items, props=None):
    return assess_mixture([x[0] for x in items], [x[1] for x in items],
                          mixture_properties=props)


# -- classification golden cases (adapted from source repo) ----------------
def test_acute_category4_is_ghs07_not_ghs06():
    a = _assess(_component(classifications=["Acute Tox. 4"],
                           h_codes=["H302"]))
    assert a.label.signal_word == "警告"
    assert a.label.pictograms == ["GHS07"]
    assert "H302" in a.label.h_codes


def test_aspiration_and_stot_mapping():
    assert _assess(_component(classifications=["Asp. Tox. 1"],
                              h_codes=["H304"])).label.pictograms == ["GHS08"]
    assert _assess(_component(classifications=["STOT SE 3"],
                              h_codes=["H335"])).label.pictograms == ["GHS07"]


def test_signal_words():
    cases = {"Acute Tox. 4": "警告", "Eye Dam. 1": "危险",
             "Flam. Liq. 2": "危险", "Carc. 1": "危险",
             "Skin Sens. 1A": "警告"}
    for cls, expected in cases.items():
        props = {"flash_point_c": 10, "boiling_point_c": 50} \
            if cls == "Flam. Liq. 2" else None
        h = ["H302"] if cls == "Acute Tox. 4" else []
        a = _assess(_component(classifications=[cls], h_codes=h), props=props)
        assert a.label.signal_word == expected, cls


def test_pictogram_precedence():
    a = _assess(_component(classifications=["Skin Corr. 1", "Skin Sens. 1"],
                           h_codes=["H314", "H317"]))
    assert a.label.pictograms == ["GHS05", "GHS07"]
    assert "H314" in a.label.h_codes and "H318" not in a.label.h_codes
    a = _assess(_component(classifications=["Acute Tox. 3", "Skin Sens. 1"],
                           h_codes=["H301", "H317"]))
    assert a.label.pictograms == ["GHS06"]


def test_ethanol_golden():
    a = _assess(_component(name="乙醇", cas="64-17-5",
                           classifications=["Flam. Liq. 2", "Eye Irrit. 2"],
                           h_codes=["H225", "H319"]),
                props={"flash_point_c": 13, "boiling_point_c": 78})
    assert a.input_valid and a.label.signal_word == "危险"
    assert set(a.label.pictograms) == {"GHS02", "GHS07"}
    assert set(a.label.h_codes) == {"H225", "H319"}


def test_missing_percent_is_invalid_not_equal_weighted():
    a = assess_mixture([{"chinese_name": "乙醇", "cas_number": "64-17-5"}],
                       [{"raw": {}}])
    assert a.input_valid is False and a.warnings


# -- H/P expansion ----------------------------------------------------------
def test_hp_expansion():
    lines = hp_statements.expand_codes(["H225", "P305+P351+P338", "H999"])
    assert lines[0].startswith("H225 ") and "易燃" in lines[0]
    assert lines[1].startswith("P305+P351+P338 ") and "；" in lines[1]
    assert "待确认" in lines[2]  # unknown code visible, not dropped


# -- 16 sections ------------------------------------------------------------
def test_build_sections_16_and_honest_gaps():
    a = _assess(_component(name="乙醇", cas="64-17-5",
                           classifications=["Flam. Liq. 2"],
                           h_codes=["H225"]),
                props={"flash_point_c": 13, "boiling_point_c": 78})
    sections = msds_sections.build_sections(
        {"name": "乙醇溶剂", "company_name": "示例公司"},
        [{"name_zh": "乙醇", "cas": "64-17-5", "percent": 100.0,
          "function": "溶剂"}],
        a.to_dict())
    assert len(sections) == 16
    assert [s["number"] for s in sections] == list(range(1, 17))
    sec2 = dict(sections[1]["rows"])
    assert sec2["信号词"] == "危险" and "H225" in sec2["危险性说明"]
    sec3 = sections[2]["rows"]
    assert sec3[1][:3] == ["乙醇", "64-17-5", "100"]
    sec8 = dict(sections[7]["rows"])
    assert "待确认" in sec8["职业接触限值"]  # OEL gap explicit pre-2.5
    sec14 = dict(sections[13]["rows"])
    assert "待确认" in sec14["运输注意事项"]


# -- workflow ---------------------------------------------------------------
def test_workflow_transitions():
    assert msds_workflow.next_state("draft", "submit_review") == "review"
    assert msds_workflow.next_state("review", "publish") == "published"
    assert msds_workflow.next_state("review", "reject") == "draft"
    assert msds_workflow.next_state("published", "supersede") == "superseded"
    assert msds_workflow.next_state("draft", "publish") is None
    assert msds_workflow.next_state("published", "submit_review") is None
    assert msds_workflow.next_state("superseded", "publish") is None
    assert msds_workflow.is_locked("published")
    assert not msds_workflow.is_locked("draft")


def test_version_and_fingerprint():
    assert msds_workflow.next_version([]) == 1
    assert msds_workflow.next_version([1, 2]) == 3
    fp1 = msds_workflow.document_fingerprint(
        [{"number": 1, "rows": [["a", "b"]]}], {"x": 1}, "formula1")
    fp2 = msds_workflow.document_fingerprint(
        [{"rows": [["a", "b"]], "number": 1}], {"x": 1}, "formula1")
    fp3 = msds_workflow.document_fingerprint(
        [{"number": 1, "rows": [["a", "c"]]}], {"x": 1}, "formula1")
    assert fp1 == fp2 and fp1 != fp3


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
