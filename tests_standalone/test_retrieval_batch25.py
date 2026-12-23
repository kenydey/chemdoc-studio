# -*- coding: utf-8 -*-
"""Standalone tests for batch 2.5 auto-retrieval (no Odoo needed).

Run: python3 -m pytest tests_standalone/test_retrieval_batch25.py
 or: python3 tests_standalone/test_retrieval_batch25.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))

from services import (enrichment, external_sources, msds_sections,  # noqa: E402
                      pubchem, retrieval_data)


def test_datasets_loaded_with_sources():
    for name, minimum in (("oel.json.gz", 2000),
                          ("exposure.json.gz", 10000),
                          ("transport.json.gz", 10000)):
        payload = retrieval_data.load_dataset(name)
        assert len(payload["rows"]) >= minimum, name
        assert payload["sources"], name


def test_oel_ethanol_gbz_first():
    rows = retrieval_data.oel_for_cas("64-17-5")  # ethanol
    assert rows, "ethanol OEL expected"
    assert rows[0]["source"].startswith("GBZ"), rows[0]
    assert any("1000" in r["value"] for r in rows)  # PC-TWA 1000 mg/m3


def test_oel_benzene_multi_source():
    rows = retrieval_data.oel_for_cas("71-43-2")
    sources = {r["source"] for r in rows}
    assert len(sources) >= 3, sources


def test_exposure_benzene_dnel_and_pnec():
    rows = retrieval_data.exposure_for_cas("71-43-2")
    kinds = {r["kind"] for r in rows}
    assert "DNEL" in kinds, rows[:3]


def test_transport_un1203_all_modes():
    rows = retrieval_data.transport_for_un("1203")  # gasoline
    modes = {r["mode"] for r in rows}
    assert {"GB12268", "ADR", "IMDG", "JTT617"} <= modes, modes
    gb = [r for r in rows if r["mode"] == "GB12268"][0]
    assert gb["hazard_class"].startswith("3")
    assert gb["packing_group"] == "II"


def test_m_factors():
    assert retrieval_data.m_factor_acute(0.5) == 1
    assert retrieval_data.m_factor_acute(0.05) == 10
    assert retrieval_data.m_factor_acute(0.0005) == 1000
    assert retrieval_data.m_factor_acute(5) is None
    assert retrieval_data.m_factor_chronic(0.005) == 1
    assert retrieval_data.m_factor_chronic(0.05, True) == 1
    assert retrieval_data.m_factor_chronic(0.5) is None


def test_enrichment_fills_sections_and_pending():
    components = [
        {"name_zh": "乙醇", "name_en": "Ethanol", "cas": "64-17-5",
         "percent": 90.0,
         "ghs": {"un_number": "1170", "ld50_oral": 7060,
                 "source": "pubchem"}},
        {"name_zh": "未知物", "name_en": "", "cas": "999-99-9",
         "percent": 10.0, "ghs": {}},
    ]
    assessment = {"label": {"classifications": ["Flam. Liq. 2"],
                            "signal_word": "危险",
                            "pictograms": ["GHS02"],
                            "h_codes": ["H225"], "p_codes": ["P210"],
                            "classification_texts": ["易燃液体 类别2"]},
                  "hazards": [], "warnings": [], "unresolved": []}
    enriched = enrichment.enrich_components(components, assessment)
    assert enriched["oel_rows"], "OEL lines expected"
    assert "GBZ" in enriched["oel_rows"][0]["text"]
    assert enriched["transport"]["un_number"] == "UN1170"
    assert any("999-99-9" in p for p in enriched["pending_items"])
    merged = dict(assessment)
    merged.update(enriched)
    sections = msds_sections.build_sections(
        {"name": "测试产品", "company_name": "测试公司"}, components, merged)
    assert len(sections) == 16
    sec8 = "\n".join(r[1] for r in sections[7]["rows"])
    assert "GBZ" in sec8 and "批 2.5" not in sec8
    sec11 = "\n".join(r[1] for r in sections[10]["rows"])
    assert "7060" in sec11
    sec14 = "\n".join(r[1] for r in sections[13]["rows"])
    assert "UN1170" in sec14


def test_transport_conflict_is_pending_not_invented():
    components = [
        {"name_zh": "甲", "cas": "64-17-5", "percent": 50,
         "ghs": {"un_number": "1170"}},
        {"name_zh": "乙", "cas": "67-64-1", "percent": 50,
         "ghs": {"un_number": "1090"}},
    ]
    enriched = enrichment.enrich_components(
        components, {"label": {"classifications": ["Flam. Liq. 2"]}})
    assert "un_number" not in enriched["transport"]
    assert any("运输" in p for p in enriched["pending_items"])


def test_chain_degradation_order_and_skips():
    configs = [
        {"name": "epa_ctx", "enabled": True, "priority": 20,
         "needs_key": True, "has_key": False},
        {"name": "pubchem", "enabled": True, "priority": 10},
        {"name": "echa", "enabled": False, "priority": 30},
        {"name": "chemicals", "enabled": True, "priority": 40},
    ]

    def boom(cas):
        raise RuntimeError("network down")

    fetchers = {
        "pubchem": boom,
        "epa_ctx": lambda cas: {"h_codes": ["H225"]},
        "echa": lambda cas: {"h_codes": ["H226"]},
        "chemicals": lambda cas: {"flash_point_c": 13.0,
                                  "source": "chemicals"},
    }
    merged, attempts = external_sources.run_chain("64-17-5", configs,
                                                  fetchers)
    assert merged == {"flash_point_c": 13.0, "source": "chemicals"}
    statuses = {a["source"]: a["status"] for a in attempts}
    assert statuses == {"pubchem": "error", "epa_ctx": "no_key",
                        "echa": "disabled", "chemicals": "ok"}


def test_pubchem_ghs_parser():
    fixture = {"Record": {"Section": [{"Information": [
        {"Value": {"StringWithMarkup": [
            {"String": "Danger! H225 Highly flammable liquid and vapour"},
            {"String": "P210 Keep away from heat"},
            {"String": "GHS02"}]}}]}]}}
    parsed = pubchem.parse_ghs_section(fixture)
    assert parsed["h_codes"] == ["H225"]
    assert parsed["p_codes"] == ["P210"]
    assert parsed["pictograms"] == ["GHS02"]
    assert parsed["signal_word"] == "危险"
    assert pubchem.parse_ghs_section({}) == {}


def test_echa_and_epa_parsers():
    parsed = external_sources.parse_echa_clp_text(
        "Signal word: Warning H226 P210+P233")
    assert parsed["h_codes"] == ["H226"]
    assert parsed["signal_word"] == "警告"
    endpoints = external_sources.parse_epa_toxval([
        {"exposureRoute": "oral", "toxvalType": "LD50",
         "toxvalNumeric": 7060},
        {"exposureRoute": "oral", "toxvalType": "LD50",
         "toxvalNumeric": 6200},
        {"exposureRoute": "inhalation", "toxvalType": "LC50",
         "toxvalNumeric": 124.7},
        {"exposureRoute": "oral", "toxvalType": "NOAEL",
         "toxvalNumeric": 100},
    ])
    assert endpoints == {"ld50_oral": 6200.0, "lc50_inhalation": 124.7}


def test_chemicals_degrades_without_library():
    result = external_sources.chemicals_fetch_by_cas("64-17-5")
    assert isinstance(result, dict)  # {} when library absent, never raises
    probe = external_sources.chemicals_probe()
    assert probe["status"] in ("ok", "error")


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except AssertionError as exc:
                failures += 1
                print("FAIL", name, exc)
    sys.exit(1 if failures else 0)
