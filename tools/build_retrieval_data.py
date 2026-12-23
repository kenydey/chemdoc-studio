# -*- coding: utf-8 -*-
"""Build slim bundled retrieval datasets from MSDS-Generator (origin/main).

Usage: python3 tools/build_retrieval_data.py /path/to/MSDS-Generator
Reads datasets via `git show origin/main:chemical_database/...` (read-only),
writes gz JSON into chemdoc_studio/data/. Source attribution is embedded
in each payload ("sources") and printed for the README.
"""
import gzip
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile

CAS_RE = re.compile(r"^\d{2,7}-\d{2}-\d$")
OUT = os.path.join(os.path.dirname(__file__), "..", "chemdoc_studio", "data")


def git_show(repo, path):
    return subprocess.check_output(
        ["git", "-C", repo, "show", "origin/main:" + path])


def load_json(repo, name):
    return json.loads(git_show(repo, "chemical_database/" + name)
                      .decode("utf-8"))


def write_gz(name, payload):
    path = os.path.join(OUT, name)
    raw = json.dumps(payload, ensure_ascii=False,
                     separators=(",", ":")).encode("utf-8")
    with gzip.open(path, "wb", compresslevel=9) as fh:
        fh.write(raw)
    print("%s rows=%d raw=%.1fKB gz=%.1fKB" % (
        name, len(payload["rows"]), len(raw) / 1024,
        os.path.getsize(path) / 1024))


def build_oel(repo):
    rows, seen = [], set()

    def add(cas, source, region, limit_type, value, name="", note=""):
        cas = (cas or "").strip()
        value = str(value or "").strip()
        if not CAS_RE.match(cas) or not value:
            return
        key = (cas, source, limit_type, value)
        if key in seen:
            return
        seen.add(key)
        rows.append([cas, source, region, limit_type, value,
                     name or "", note or ""])

    gbz = load_json(repo, "oel_gbz2_2019.json")
    for r in gbz["records"]:
        for field, typ in (("mac_mg_m3", "MAC"), ("pc_twa_mg_m3", "PC-TWA"),
                           ("pc_stel_mg_m3", "PC-STEL")):
            if r.get(field):
                add(r["cas_number"], "GBZ 2.1-2019", "中国", typ,
                    "%s mg/m³" % r[field], r.get("name_cn"),
                    r.get("critical_effect"))
    eh40 = load_json(repo, "oel_eh40.json")
    for r in eh40["records"]:
        if r.get("oel_8h_mg_m3") or r.get("oel_8h_ppm"):
            add(r["cas_number"], "EH40", "英国", "TWA-8h",
                "%s mg/m³ (%s ppm)" % (r.get("oel_8h_mg_m3") or "-",
                                       r.get("oel_8h_ppm") or "-"),
                r.get("name_cn") or r.get("name_en"))
        if r.get("oel_15m_mg_m3") or r.get("oel_15m_ppm"):
            add(r["cas_number"], "EH40", "英国", "STEL-15min",
                "%s mg/m³ (%s ppm)" % (r.get("oel_15m_mg_m3") or "-",
                                       r.get("oel_15m_ppm") or "-"),
                r.get("name_cn") or r.get("name_en"))
    # OSHA annotated PEL sqlite
    blob = git_show(repo, "chemical_database/oel_osha_annotated.sqlite3")
    with tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False) as fh:
        fh.write(blob)
        tmp = fh.name
    try:
        con = sqlite3.connect(tmp)
        for cas, source, typ, text, substance in con.execute(
                "select cas, source, limit_type, limit_text, substance "
                "from oel_limits"):
            add(cas, source or "OSHA PEL", "美国", typ or "TWA", text,
                substance)
        con.close()
    finally:
        os.unlink(tmp)
    for fname in ("oel_supplied_2026.json", "oel_crosswalk_2026.json"):
        data = load_json(repo, fname)
        for r in data["rows"]:
            add(r.get("CAS No."), r.get("标准来源"), r.get("区域") or "",
                r.get("类型") or "TWA", r.get("限值"), r.get("组分名称"),
                r.get("临界效应") or r.get("备注"))
    priority = load_json(repo, "oel_source_priority.json")
    write_gz("oel.json.gz", {
        "fields": ["cas", "source", "region", "limit_type", "value",
                   "name", "note"],
        "priority_by_region": priority.get("by_region") or {},
        "sources": [
            "GBZ 2.1-2019 (oel_gbz2_2019.json, %d records)"
            % len(gbz["records"]),
            "UK EH40 (oel_eh40.json, %d records)" % len(eh40["records"]),
            "OSHA Annotated PEL Z-1/Z-2/Z-3 (oel_osha_annotated.sqlite3)",
            "Supplied OEL comparison incl. ACGIH TLV/NIOSH REL "
            "(oel_supplied_2026.json; verify against current standards)",
            "OEL Crosswalk 2026 CC BY 4.0 doi:10.5281/zenodo.20446747",
        ],
        "rows": rows,
    })


def build_exposure(repo):
    rows = []  # cas, kind, route/population, value, source, name

    def add(cas, kind, detail, value, source, name=""):
        cas = (cas or "").strip()
        value = str(value or "").strip()
        if CAS_RE.match(cas) and value:
            rows.append([cas, kind, detail, value, source, name or ""])

    echa = load_json(repo, "dnel_echa_2026.json")
    for r in echa["rows"]:
        add(r.get("CAS"), "DNEL",
            "%s / %s / %s / %s" % (r.get("route"), r.get("population"),
                                   r.get("duration"), r.get("effect")),
            "%s %s" % (r.get("value"), r.get("unit") or ""),
            "ECHA CHEM REACH dossier", r.get("Chinese") or r.get("Name"))
    dguv = load_json(repo, "dnel_dguv_2026.json")
    for r in dguv["rows"]:
        for field, detail in (("DNEL inhalation local",
                               "inhalation / local"),
                              ("DNEL inhalation systemic",
                               "inhalation / systemic")):
            if r.get(field):
                add(r.get("CAS"), "DNEL", detail,
                    "%s mg/m³" % r[field], "DGUV DNEL list (2026-11)",
                    r.get("Name"))
    pnec = load_json(repo, "pnec_norman_2026.json")
    compartments = [
        ("freshwater_ug_l", "淡水", "µg/L"), ("marine_ug_l", "海水", "µg/L"),
        ("sediment_ug_kg_dw", "沉积物", "µg/kg dw"),
        ("biota_fish_ug_kg_ww", "生物（鱼）", "µg/kg ww"),
        ("marine_biota_fish_ug_kg_ww", "海洋生物（鱼）", "µg/kg ww"),
        ("biota_mollusc_ug_kg_ww", "生物（软体动物）", "µg/kg ww"),
        ("marine_biota_mollusc_ug_kg_ww", "海洋生物（软体动物）",
         "µg/kg ww"),
    ]
    for r in pnec["rows"]:
        for field, label, unit in compartments:
            if r.get(field):
                add(r.get("cas"), "PNEC", label,
                    "%s %s" % (r[field], unit),
                    "NORMAN Lowest PNEC", r.get("name"))
    write_gz("exposure.json.gz", {
        "fields": ["cas", "kind", "detail", "value", "source", "name"],
        "sources": [
            "ECHA CHEM DNEL (%d rows)" % len(echa["rows"]),
            "DGUV DNEL list Nov 2026 (%d rows, valid-CAS subset)"
            % len(dguv["rows"]),
            "NORMAN Lowest PNEC (%d substances)" % len(pnec["rows"]),
        ],
        "rows": rows,
    })


def build_transport(repo):
    rows = []  # mode, un, name_cn, name_en, class, sub_risk, pg, marine, notes

    def add(mode, un, cn, en, cls, sub, pg, marine, notes=""):
        un = str(un or "").strip().zfill(4)
        if un.isdigit():
            rows.append([mode, un, cn or "", en or "", str(cls or ""),
                         str(sub or ""), str(pg or ""),
                         bool(marine), notes or ""])

    gb = load_json(repo, "gb12268_2025.json")
    for r in gb["rows"]:
        add("GB12268", r.get("un"), r.get("name_cn"), r.get("name_en"),
            r.get("class"), r.get("sub_risk"), r.get("pg"),
            r.get("marine_pollutant"))
    adr = load_json(repo, "adr_table_a_2025.json")
    for r in adr["rows"]:
        add("ADR", r.get("un"), "", r.get("name_desc"),
            r.get("class_code") or r.get("class"), r.get("labels"),
            r.get("packing_group"), False,
            "hazard_id=%s" % r.get("hazard_id") if r.get("hazard_id")
            else "")
    imdg = load_json(repo, "imdg_dgl_2024.json")
    for r in imdg["rows"]:
        sub = str(r.get("subsidiary_risk") or "")
        marine = "P" in sub.replace("–", "-").split() or sub.endswith(" P")
        add("IMDG", r.get("un"), r.get("name_cn") or r.get("name_zh"),
            r.get("name_en"), r.get("class_div") or r.get("class"),
            sub, r.get("packing_group") or r.get("pg"), marine,
            "EmS %s" % r.get("ems") if r.get("ems") else "")
    jtt = load_json(repo, "jtt617_3_2018.json")
    for r in jtt["rows"]:
        add("JTT617", r.get("un"), r.get("name_cn"), r.get("name_en"),
            r.get("classification_code") or r.get("class"),
            r.get("marks"), r.get("pg"), False)
    write_gz("transport.json.gz", {
        "fields": ["mode", "un_number", "name_cn", "name_en", "hazard_class",
                   "sub_risk", "packing_group", "marine_pollutant",
                   "notes"],
        "sources": [
            "GB 12268-2025 危险货物品名表 (%d rows)" % len(gb["rows"]),
            "ADR 2025 Table A single-language (%d rows)" % len(adr["rows"]),
            "IMDG Code Amdt 42-24 DGL (%d rows)" % len(imdg["rows"]),
            "JT/T 617.3-2018 (%d rows)" % len(jtt["rows"]),
        ],
        "rows": rows,
    })
    m = load_json(repo, "adr_2025_aquatic_m_factors.json")
    path = os.path.join(OUT, "aquatic_m_factors.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(m, fh, ensure_ascii=False)
    print("aquatic_m_factors.json %d bytes" % os.path.getsize(path))


if __name__ == "__main__":
    repo = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
        "~/workspace/MSDS-Generator")
    build_oel(repo)
    build_exposure(repo)
    build_transport(repo)
