# -*- coding: utf-8 -*-
"""Section 3 composition builder, aligned with MSDS-Generator.

- Hazardous component filtering uses services.hazard_classification
  (the ported MSDS-Generator ingredient_hazard_classifier engine).
- Names are shown as "Chinese English".
- Percentages use fuzzy ranges: +/-10%, rounded outwards to 5%.
- A substance/mixture type row is shown above the component table.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List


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


def display_name(component: Dict[str, Any]) -> str:
    zh = str(component.get("name_zh") or "").strip()
    en = str(component.get("name_en") or "").strip()
    if zh and en and zh.lower() != en.lower():
        return "%s %s" % (zh, en)
    return zh or en or str(component.get("name") or "").strip()


def is_hazardous_component(component: Dict[str, Any]) -> bool:
    status = component.get("hazard_status")
    if status in ("hazardous", "non_hazardous"):
        return status == "hazardous"
    from . import hazard_classification
    result = hazard_classification.determine_component_statuses([component])
    return result[0]["status"] == "hazardous"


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
    comps = [c for c in (components or []) if isinstance(c, dict)]
    statuses = None
    if any(not c.get("hazard_status") for c in comps):
        from . import hazard_classification
        statuses = hazard_classification.determine_component_statuses(comps)
    status_by_id = {}
    if statuses is not None:
        for comp, result in zip(comps, statuses):
            status_by_id[id(comp)] = result["status"]

    rows = []
    all_rows = []
    seen = set()
    for comp in comps:
        cas = str(comp.get("cas") or "").strip()
        if not cas:
            continue
        row = _component_row(comp)
        if cas not in {r["cas"] for r in all_rows}:
            all_rows.append(row)
        if cas in seen:
            continue
        status = comp.get("hazard_status") or status_by_id.get(id(comp))
        if status == "hazardous":
            seen.add(cas)
            rows.append(row)
    return {
        "type": "composition",
        "chemical_type": "混合物" if len(comps) > 1 else "物质",
        "rows": rows,
        "all_rows": all_rows,
    }


def build_section3_rows(components: List[Dict[str, Any]]):
    return build_composition_block(components)["rows"]
