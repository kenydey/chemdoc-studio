# -*- coding: utf-8 -*-
"""Local hazardous-chemical table (ported from MSDS-Generator).

Bundled data: data/hazard_chemical_info.json.gz (2857 entries).
Same lookup behaviour as MSDS-Generator ChemicalDatabase:
CAS exact first, then exact name/alias, then substring match.
"""
from __future__ import annotations

import gzip
import json
import os
import re
from typing import Any, Dict, List, Optional

_DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "data",
                          "hazard_chemical_info.json.gz")
_CACHE = {"loaded": False, "chemicals": [], "by_cas": {}}


def _load():
    if _CACHE["loaded"]:
        return _CACHE
    chemicals: List[Dict[str, Any]] = []
    try:
        with gzip.open(_DATA_PATH, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            chemicals = data.get("chemicals") or []
        elif isinstance(data, list):
            chemicals = data
    except Exception:
        chemicals = []
    by_cas = {}
    for chem in chemicals:
        cas = str(chem.get("cas_number") or "").strip()
        if cas:
            by_cas[cas] = chem
    _CACHE.update({"loaded": True, "chemicals": chemicals, "by_cas": by_cas})
    return _CACHE


def lookup_chemical(identifier: str) -> Optional[Dict[str, Any]]:
    identifier = str(identifier or "").strip()
    if not identifier:
        return None
    data = _load()
    if re.match(r"^\d{2,7}-\d{2}-\d$", identifier):
        found = data["by_cas"].get(identifier)
        if found is not None:
            return found
    name = identifier.lower()
    exact, substring = [], []
    for chem in data["chemicals"]:
        chinese = str(chem.get("chinese_name") or "").strip().lower()
        english = str(chem.get("english_name") or "").strip().lower()
        alias_str = str(chem.get("alias") or "").strip().lower()
        aliases = [a.strip() for a in alias_str.replace("；", ";")
                   .replace("，", ",").split(";") if a.strip()]
        if chinese == name or english == name or any(a == name for a in aliases):
            exact.append(chem)
            continue
        if name in chinese or name in english or name in alias_str:
            substring.append(chem)
    return (exact or substring or [None])[0]


class ChemicalDatabase:
    """Compatibility wrapper used by ingredient_hazard_classifier."""

    def __init__(self, db_folder: Optional[str] = None):
        self.chemicals = _load()["chemicals"]

    def lookup_chemical(self, identifier: str) -> Optional[Dict[str, Any]]:
        return lookup_chemical(identifier)

    def search_by_name(self, name: str) -> List[Dict[str, Any]]:
        found = lookup_chemical(name)
        return [found] if found else []
