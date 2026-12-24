# -*- coding: utf-8 -*-
"""Section 3 composition builder, aligned with MSDS-Generator.

Rules (ported from MSDS-Generator):
- Only hazardous components are disclosed in section 3.
- Names are shown as "Chinese English".
- Percentages are shown as fuzzy ranges: +/-10%, rounded outwards to 5%.
- A substance/mixture type row is shown above the component table.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, Iterable, List, Optional, Set

LOW_TIER_H_CODES = {"H315", "H319", "H335", "H336"}
LOW_TIER_GHS_PATTERNS = (
    "STOT SE 3", "STOT-SE 3", "SKIN IRRIT. 2", "SKIN IRRIT 2",
    "EYE IRRIT. 2", "EYE IRRIT 2", "SKIN IRRITATION CATEGORY 2",
    "EYE IRRITATION CATEGORY 2", "皮肤刺激,类别 2",
    "严重眼损伤/眼刺激,类别 2", "特异性靶器官毒性-一次接触,类别 3",
)
HIGH_TIER_GHS_PATTERNS = (
    "ACUTE TOX", "SKIN CORR", "EYE DAM", "CARC", "MUTA", "REPR",
    "STOT RE", "STOT-RE", "STOT SE 1", "STOT SE 2", "STOT-SE 1",
    "STOT-SE 2", "FLAM", "OXID", "EXPLOS", "SELF-REACT", "SELF REACT",
    "PYROPHOR", "AQUATIC ACUTE 1", "AQUATIC CHRONIC 1", "急性毒性",
    "皮肤腐蚀", "严重眼损伤/眼刺激,类别 1", "致癌", "致突变",
    "生殖毒性", "易燃", "氧化", "爆炸", "遇水放出易燃",
)
KNOWN_HAZARDOUS_CAS = {
    "1310-73-2", "7664-93-9", "7647-01-0", "7697-37-2", "7664-38-2",
    "107-21-1",
}
GHS_CUTOFF_LIMITS = {
    "Acute Tox. 1": 0.1, "Acute Tox. 2": 0.1, "Acute Tox. 3": 1.0,
    "Acute Tox. 4": 1.0, "Skin Corr. 1": 1.0, "Skin Corr. 1A": 1.0,
    "Skin Corr. 1B": 1.0, "Skin Corr. 1C": 1.0, "Eye Dam. 1": 1.0,
    "Carc. 1": 0.1, "Carc. 1A": 0.1, "Carc. 1B": 0.1, "Carc. 2": 0.1,
    "Muta. 1": 0.1, "Muta. 1A": 0.1, "Muta. 1B": 0.1, "Muta. 2": 0.1,
    "Repr. 1": 0.1, "Repr. 1A": 0.1, "Repr. 1B": 0.1, "Repr. 2": 0.1,
    "Skin Sens. 1": 0.1, "Skin Sens. 1A": 0.1, "Skin Sens. 1B": 0.1,
    "STOT RE 1": 1.0, "STOT RE 2": 1.0, "STOT SE 3": 1.0,
    "Aquatic Acute 1": 0.1, "Aquatic Chronic 1": 0.1,
    "Aquatic Chronic 2": 0.1, "Aquatic Chronic 3": 1.0,
}
MANDATORY_DISCLOSURE = (
    "Carc. 1", "Carc. 1A", "Carc. 1B", "Muta. 1", "Muta. 1A",
    "Muta. 1B", "Repr. 1", "Repr. 1A", "Repr. 1B", "Acute Tox. 1",
    "Acute Tox. 2",
)


def concentration_to_range(value: Any) -> str:
    """Convert a percentage to a fuzzy range: +/-10%, rounded out to 5%."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        p = float(value)
    else:
        s = str(value or "").replace("%", "").strip()
        try:
            p = float(s)
        except (TypeError, ValueError):
            return str(value).strip() if str(value or "").strip() else "0% - 100%"
    lower_raw = p * 0.9
    upper_raw = p * 1.1
    lower = max(0, math.floor(lower_raw / 5) * 5)
    upper = min(100, math.ceil(upper_raw / 5) * 5)
    if lower > upper:
        lower, upper = upper, lower
    if lower == upper:
        return "%d%%" % int(lower)
    return "%d%% - %d%%" % (int(lower), int(upper))


def _as_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [x.strip() for x in re.split(r"[;；,\n]", value) if x.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(x).strip() for x in value if str(x or "").strip()]
    return []


def _extract_h_codes(ghs: Dict[str, Any]) -> List[str]:
    raw: Any = ghs.get("h_codes") or ghs.get("h_statements") or []
    if isinstance(raw, str):
        return [x.upper() for x in re.findall(r"\bH\d{2,3}[A-Za-z]*\b", raw)]
    out = []
    for item in raw or []:
        m = re.match(r"(H\d{2,3}[A-Za-z]*)", str(item or "").strip(), re.I)
        if m:
            out.append(m.group(1))
    return out


def _extract_classes(ghs: Dict[str, Any]) -> List[str]:
    raw = (ghs.get("ghs_classification")
           or ghs.get("ghs_cl...tion")
           or ghs.get("classifications")
           or ghs.get("hazard_category")
           or [])
    return _as_list(raw)


def _has_significant_h(h_codes: Iterable[str]) -> bool:
    return any(h not in LOW_TIER_H_CODES for h in h_codes)


def _is_low_tier_class(cls: str) -> bool:
    c = re.sub(r"\s*\([^)]*\)\s*$", "", str(cls or "").strip()).upper()
    if any(p in c for p in HIGH_TIER_GHS_PATTERNS):
        return False
    return any(p in c for p in LOW_TIER_GHS_PATTERNS)


def _has_high_tier_class(classes: Iterable[str]) -> bool:
    for cls in classes:
        c = str(cls or "").strip()
        if not c:
            continue
        cu = c.upper()
        if any(p in cu for p in HIGH_TIER_GHS_PATTERNS):
            return True
        if not _is_low_tier_class(c):
            return True
    return False


def _is_low_tier_only(classes: List[str], h_codes: List[str]) -> bool:
    if not classes and not h_codes:
        return False
    if _has_significant_h(h_codes):
        return False
    if _has_high_tier_class(classes):
        return False
    if any(not _is_low_tier_class(c) for c in classes if c):
        return False
    if any(h not in LOW_TIER_H_CODES for h in h_codes):
        return False
    return bool(classes or h_codes)


def _meets_cutoff(classes: List[str], percent: float) -> bool:
    if not percent or percent <= 0:
        return False
    for cls in classes:
        normalized = re.sub(r"\s*\([^)]*\)\s*$", "", str(cls or "").strip())
        if any(cat in normalized for cat in MANDATORY_DISCLOSURE):
            return True
        cutoff = GHS_CUTOFF_LIMITS.get(normalized)
        if cutoff is None:
            for key, val in GHS_CUTOFF_LIMITS.items():
                if key in normalized:
                    cutoff = val
                    break
        if cutoff is not None and percent >= cutoff:
            return True
    return False


def is_hazardous_component(component: Dict[str, Any]) -> bool:
    """Return whether a formula component must be disclosed in section 3."""
    ghs = component.get("ghs") or {}
    cas = str(component.get("cas") or "").strip()
    percent = component.get("percent") or 0.0
    try:
        percent = float(percent)
    except (TypeError, ValueError):
        percent = 0.0
    h_codes = _extract_h_codes(ghs)
    classes = _extract_classes(ghs)
    if cas in KNOWN_HAZARDOUS_CAS:
        return True
    if ghs.get("hazard_category"):
        return True
    if _has_significant_h(h_codes):
        return True
    if _has_high_tier_class(classes):
        return True
    if _is_low_tier_only(classes, h_codes):
        return False
    if _meets_cutoff(classes, percent):
        return True
    # Physical / health / environmental fallbacks from retrieved raw data.
    try:
        fp = ghs.get("flash_point")
        if fp is not None and float(fp) < 60:
            return True
    except (TypeError, ValueError):
        pass
    for key in ("ld50_oral", "ld50_dermal"):
        m = re.search(r"[\d.]+", str(ghs.get(key) or ""))
        if m:
            try:
                if float(m.group()) <= 2000:
                    return True
            except ValueError:
                pass
    m = re.search(r"[\d.]+", str(ghs.get("lc50_inhalation") or ""))
    if m:
        try:
            if float(m.group()) <= 20:
                return True
        except ValueError:
            pass
    for cls in classes:
        c = str(cls or "").upper()
        if "AQUATIC ACUTE 1" in c or "AQUATIC CHRONIC 1" in c:
            return True
    return False


def display_name(component: Dict[str, Any]) -> str:
    zh = str(component.get("name_zh") or "").strip()
    en = str(component.get("name_en") or "").strip()
    if zh and en and zh.lower() != en.lower():
        return "%s %s" % (zh, en)
    return zh or en or str(component.get("name") or "").strip()


def _component_row(comp: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "name": display_name(comp),
        "name_zh": str(comp.get("name_zh") or "").strip(),
        "name_en": str(comp.get("name_en") or "").strip(),
        "cas": str(comp.get("cas") or "").strip(),
        "concentration": concentration_to_range(comp.get("percent")),
    }


def build_composition_block(components: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Build the section 3 block: hazardous rows plus all-component rows."""
    comps = list(components or [])
    rows = []
    all_rows = []
    seen = set()
    for comp in comps:
        if not isinstance(comp, dict):
            continue
        cas = str(comp.get("cas") or "").strip()
        if not cas:
            continue
        row = _component_row(comp)
        if cas not in {r["cas"] for r in all_rows}:
            all_rows.append(row)
        if cas in seen:
            continue
        if is_hazardous_component(comp):
            seen.add(cas)
            rows.append(row)
    return {
        "type": "composition",
        "chemical_type": "混合物" if len(comps) > 1 else "物质",
        "rows": rows,
        "all_rows": all_rows,
    }


def build_section3_rows(components: List[Dict[str, Any]]):
    """Convenience wrapper returning only the hazardous component rows."""
    return build_composition_block(components)["rows"]
