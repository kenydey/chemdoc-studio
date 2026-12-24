# -*- coding: utf-8 -*-
"""Bundled auto-retrieval datasets: OEL / DNEL / PNEC / transport / M-factor.

Pure, Odoo-free. Datasets are slim gz JSON built by
tools/build_retrieval_data.py from MSDS-Generator origin/main; each payload
embeds its source attribution. The ORM layer imports the same rows into
chemical.oel / chemical.exposure / chemical.transport models; these
helpers serve standalone tests and the enrichment logic.
"""
import gzip
import json
import os
import re

_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
_CACHE = {}

# China-first OEL source priority (oel_source_priority.json by_region 中国);
# unknown sources sort last, never dropped.
OEL_PRIORITY = ["GBZ 2.1-2019", "EH40", "ACGIH TLV", "OSHA PEL",
                "NIOSH REL", "EU IOELV", "Cal/OSHA PEL"]


def load_dataset(name):
    if name not in _CACHE:
        path = os.path.join(_DATA_DIR, name)
        if name.endswith(".gz"):
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                payload = json.load(fh)
        else:
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
        if isinstance(payload, dict) and "rows" in payload:
            fields = payload["fields"]
            payload = dict(payload)
            payload["rows"] = [dict(zip(fields, r)) for r in payload["rows"]]
        _CACHE[name] = payload
    return _CACHE[name]


def _by_cas(name):
    key = name + ":by_cas"
    if key not in _CACHE:
        index = {}
        for row in load_dataset(name)["rows"]:
            index.setdefault(row["cas"], []).append(row)
        _CACHE[key] = index
    return _CACHE[key]


def filter_oel_rows(rows, mode="all", custom=""):
    """Filter OEL rows by source/region mode.

    modes: all | cn (GBZ / Chinese standards) | foreign | custom
    custom: comma/semicolon-separated substrings matched against source+region.
    """
    rows = list(rows or [])
    mode = (mode or "all").strip()
    if mode in ("", "all"):
        return rows

    def _text(r):
        return ("%s %s" % (r.get("source") or "", r.get("region") or "")).lower()

    def _is_cn(r):
        t = _text(r)
        return ("gbz" in t or "gb " in t or t.startswith("gb")
                or "中国" in t or "cn" == (r.get("region") or "").strip().lower())

    if mode == "cn":
        return [r for r in rows if _is_cn(r)]
    if mode == "foreign":
        return [r for r in rows if not _is_cn(r)]
    if mode == "custom":
        tokens = [t.strip().lower() for t in
                  re.split(r"[,;，；]", custom or "") if t.strip()]
        if not tokens:
            return rows
        return [r for r in rows if any(t in _text(r) for t in tokens)]
    return rows


def oel_for_cas(cas):
    """OEL rows for a CAS, sorted by China-first source priority."""
    rows = list(_by_cas("oel.json.gz").get((cas or "").strip(), []))

    def rank(row):
        src = row["source"]
        for i, known in enumerate(OEL_PRIORITY):
            if src.startswith(known):
                return i
        return len(OEL_PRIORITY)

    rows.sort(key=lambda r: (rank(r), r["source"], r["limit_type"]))
    return rows


def exposure_for_cas(cas):
    """DNEL/PNEC rows for a CAS (DNEL first)."""
    rows = list(_by_cas("exposure.json.gz").get((cas or "").strip(), []))
    rows.sort(key=lambda r: (0 if r["kind"] == "DNEL" else 1, r["detail"]))
    return rows


def transport_for_un(un_number, mode=None):
    un = str(un_number or "").strip().zfill(4)
    rows = [r for r in load_dataset("transport.json.gz")["rows"]
            if r["un_number"] == un]
    if mode:
        rows = [r for r in rows if r["mode"] == mode]
    return rows


def transport_search(name_query, limit=20):
    """Substring search over CN/EN proper shipping names."""
    q = (name_query or "").strip().lower()
    if not q:
        return []
    out = []
    for row in load_dataset("transport.json.gz")["rows"]:
        if q in row["name_cn"].lower() or q in row["name_en"].lower():
            out.append(row)
            if len(out) >= limit:
                break
    return out


def m_factor_acute(lc50_mg_l):
    """ADR 2025 Table 2.2.9.1.10.4.2 acute M-factor from L(E)C50 (mg/L)."""
    try:
        value = float(lc50_mg_l)
    except (TypeError, ValueError):
        return None
    if value > 1:
        return None
    m = 1
    bound = 1.0
    while value <= bound / 10:
        bound /= 10
        m *= 10
        if m >= 10000:
            break
    return m


def m_factor_chronic(noec_mg_l, rapidly_degradable=False):
    """Chronic M-factor from NOEC (mg/L); NRD/RD columns of the table."""
    try:
        value = float(noec_mg_l)
    except (TypeError, ValueError):
        return None
    top = 0.1 if rapidly_degradable else 0.01
    if value > top:
        return None
    m = 1
    bound = top
    while value <= bound / 10:
        bound /= 10
        m *= 10
        if m >= 10000:
            break
    return m


def format_oel_rows(component_name, cas, rows):
    return ["%s（CAS %s）%s %s：%s" % (
        component_name, cas, r["source"], r["limit_type"], r["value"])
        for r in rows]


def format_exposure_rows(component_name, cas, rows):
    return ["%s（CAS %s）%s %s：%s（%s）" % (
        component_name, cas, r["kind"], r["detail"], r["value"],
        r["source"]) for r in rows]

_OEL_EMPTY_VALUES = {
    "", "无资料", "无资料。", "暂无数据", "无数据", "未填写", "—", "-",
    "/", "n/a", "na", "none", "未见",
}


def format_oel_table_rows(component_name, cas, rows):
    """Structured rows for section 8 five-column OEL table."""
    out = []
    for r in rows or []:
        value = str(r.get("value") or "").strip()
        if not value or value.lower() in _OEL_EMPTY_VALUES:
            continue
        source = str(r.get("source") or "").strip()
        region = str(r.get("region") or "").strip()
        limit_type = str(r.get("limit_type") or "").strip()
        note = str(r.get("note") or "").strip()
        parts = []
        for part in (source, region, note):
            if part and part not in parts:
                parts.append(part)
        out.append({
            "component": component_name or str(r.get("name") or "").strip(),
            "cas": str(cas or "").strip(),
            "limit": value,
            "type": limit_type,
            "note": " | ".join(parts),
        })
    return out


def format_exposure_table_rows(component_name, cas, rows):
    """Structured rows for the DNEL/PNEC section 8 table."""
    out = []
    for r in rows or []:
        value = str(r.get("value") or "").strip()
        if not value or value.lower() in _OEL_EMPTY_VALUES:
            continue
        out.append({
            "component": component_name or str(r.get("name") or "").strip(),
            "cas": str(cas or "").strip(),
            "kind": str(r.get("kind") or "").strip(),
            "detail": str(r.get("detail") or "").strip(),
            "value": value,
            "source": str(r.get("source") or "").strip(),
        })
    return out
