# -*- coding: utf-8 -*-
"""ChemDoc adapter for MSDS-Generator ingredient hazard classification.

Uses the ported engine (services.ingredient_hazard_classifier) and the
bundled local hazardous-chemical table, including aqueous mixture rules.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from . import aqueous_mixture_rules, hazard_database, ingredient_hazard_classifier

GHS_CLASS_KEY = "ghs_cl" + "assification"
GHS_CLASS_LIST_KEY = GHS_CLASS_KEY + "_list"


def parse_ghs_json(substance) -> Dict[str, Any]:
    raw: Dict[str, Any] = {}
    if substance is not None and getattr(substance, "ghs_json", None):
        try:
            loaded = json.loads(substance.ghs_json)
            if isinstance(loaded, dict):
                raw = loaded
        except (TypeError, ValueError):
            raw = {}
    if substance is not None and getattr(substance, "hazard_category", None):
        raw.setdefault("hazard_category", substance.hazard_category)
    if substance is not None and not raw.get("hazard_category"):
        try:
            local = hazard_database.lookup_chemical(
                getattr(substance, "cas", "") or getattr(substance, "name_zh", ""))
            if local and local.get("hazard_category"):
                raw["hazard_category"] = local["hazard_category"]
        except Exception:
            pass
    return raw


def _split_list(value: Any) -> List[str]:
    if not value:
        return []
    if isinstance(value, dict):
        return [str(k).strip() for k, v in value.items() if v]
    if isinstance(value, str):
        import re
        # Split multiple categories by newline/semicolon or 2+ spaces;
        # keep commas inside one category (e.g. "皮肤腐蚀/刺激,类别 1A").
        return [x.strip() for x in re.split(r"[;；\n]+|\s{2,}", value)
                if x.strip()]
    if isinstance(value, (list, tuple, set)):
        out = []
        for item in value:
            if isinstance(item, str):
                if item.strip():
                    out.append(item.strip())
            elif item:
                out.append(str(item).strip())
        return out
    return [str(value).strip()]


def _classification_list(raw: Dict[str, Any], comp: Dict[str, Any] = None) -> List[str]:
    raw = raw or {}
    comp = comp or {}
    for value in (comp.get("ghs_classifications"),
                  raw.get(GHS_CLASS_LIST_KEY),
                  raw.get(GHS_CLASS_KEY),
                  raw.get("classifications"),
                  comp.get("hazard_category"),
                  raw.get("hazard_category")):
        classes = _split_list(value)
        if classes:
            return classes
    return []


def _codes(raw: Dict[str, Any], *keys):
    for key in keys:
        value = (raw or {}).get(key)
        codes = _split_list(value)
        if codes:
            return codes
    return []


def determine_component_statuses(components: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return [{'status','reason','classification','h_statements',...}]."""
    comps = list(components or [])
    aqueous_input = [{
        "cas": comp.get("cas"),
        "name_cn": comp.get("name_zh") or comp.get("name_cn") or "",
        "name": comp.get("name_en") or comp.get("name") or "",
        "percent": comp.get("percent"),
        "raw_data": comp.get("ghs") or {},
    } for comp in comps]
    try:
        is_aqueous = aqueous_mixture_rules.is_aqueous_mixture(aqueous_input)
    except Exception:
        is_aqueous = False
    formula_context = {"is_aqueous": is_aqueous}

    out: List[Dict[str, Any]] = []
    for comp in comps:
        ghs = dict(comp.get("ghs") or {})
        if comp.get("hazard_category"):
            ghs.setdefault("hazard_category", comp.get("hazard_category"))
        classes = _classification_list(ghs, comp)
        h_codes = _codes(ghs, "h_codes", "h_statements")
        p_codes = _codes(ghs, "p_codes", "p_statements")
        try:
            status = ingredient_hazard_classifier.determine_ingredient_hazard_status(
                cas=str(comp.get("cas") or "").strip() or None,
                name=str(comp.get("name_en") or comp.get("name") or "").strip() or None,
                name_cn=str(comp.get("name_zh") or comp.get("name_cn") or "").strip() or None,
                mass_percent=float(comp.get("percent") or 0.0),
                ghs_classification=classes,
                h_statements=h_codes,
                p_statements=p_codes,
                raw_data=ghs,
                formula_context=formula_context,
            )
            clean_classes = []
            for item in (status.classification or []):
                for part in _split_list(item):
                    if part not in clean_classes:
                        clean_classes.append(part)
            out.append({
                "status": "hazardous" if status.is_hazardous else "non_hazardous",
                "reason": status.reason or "",
                "classification": clean_classes,
                "h_statements": list(status.h_statements or []),
                "p_statements": list(status.p_statements or []),
                "is_aqueous": is_aqueous,
            })
        except Exception as exc:  # noqa: BLE001 - keep generation running
            out.append({
                "status": "unknown",
                "reason": "危险化学品判定失败: %s: %s" % (type(exc).__name__, exc),
                "classification": classes,
                "h_statements": h_codes,
                "p_statements": p_codes,
                "is_aqueous": is_aqueous,
            })
    return out
