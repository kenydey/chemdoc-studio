# -*- coding: utf-8 -*-
"""Cross-source OEL conflict detection (pure logic)."""
from __future__ import annotations

import re
from typing import Any, Dict, List

_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
_UNIT_RES = (
    (re.compile(r"mg\s*/\s*m[³3]", re.I), "mg/m3"),
    (re.compile(r"µg\s*/\s*m[³3]|ug\s*/\s*m[³3]", re.I), "ug/m3"),
    (re.compile(r"ppm", re.I), "ppm"),
    (re.compile(r"mg\s*/\s*m3", re.I), "mg/m3"),
    (re.compile(r"fib(?:er|re)?\s*/\s*(?:cm[³3]|ml)|根\s*/\s*(?:cm[³3]|mL)", re.I), "fiber"),
    (re.compile(r"%", re.I), "%"),
)


def limit_category(limit_type: Any) -> str:
    text = str(limit_type or "").strip().lower()
    if "stel" in text or "short" in text or "短时间" in text:
        return "STEL"
    if "ceil" in text or "最高" in text or text == "c" or text.startswith("c "):
        return "Ceiling"
    if "twa" in text or "8h" in text or "time weighted" in text or "时间加权" in text:
        return "TWA"
    if "pel" in text or "rel" in text or "tlv" in text:
        return "TWA"
    return text or "limit"


def parse_limit(value: Any) -> Dict[str, Any]:
    text = str(value or "").strip()
    nums = [float(x) for x in _NUM_RE.findall(text)]
    if not nums:
        return {}
    unit = ""
    for pattern, name in _UNIT_RES:
        if pattern.search(text):
            unit = name
            break
    if not unit:
        return {}
    return {"number": nums[0], "unit": unit}


def conflict_notes(cas: str, rows: List[Dict[str, Any]],
                   max_notes: int = 2) -> List[str]:
    """Return short notes where sources give different limits for same category/unit."""
    cas = str(cas or "").strip()
    if not cas:
        return []
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows or []:
        parsed = parse_limit(row.get("value"))
        if not parsed:
            continue
        cat = limit_category(row.get("limit_type"))
        source = str(row.get("source") or "").strip()
        if not source:
            continue
        key = "%s|%s" % (cat, parsed["unit"])
        grouped.setdefault(key, []).append({
            "source": source,
            "value": str(row.get("value") or "").strip(),
            "number": parsed["number"],
            "limit_type": str(row.get("limit_type") or "").strip(),
        })
    notes: List[str] = []
    for key, items in grouped.items():
        by_source: Dict[str, Dict[str, Any]] = {}
        for item in items:
            by_source.setdefault(item["source"], item)
        if len(by_source) < 2:
            continue
        values = [v["number"] for v in by_source.values()]
        lo, hi = min(values), max(values)
        if hi <= 0:
            continue
        if abs(hi - lo) / max(hi, 1e-12) < 0.01:
            continue
        cat, unit = key.split("|", 1)
        detail = "；".join(
            "%s %s" % (v["source"], v["value"])
            for v in list(by_source.values())[:6])
        notes.append("CAS %s %s/%s 多来源限值不一致：%s" % (
            cas, cat, unit, detail))
        if len(notes) >= max_notes:
            break
    return notes
