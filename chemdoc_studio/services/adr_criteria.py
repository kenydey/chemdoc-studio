# -*- coding: utf-8 -*-
"""ADR 2025 Part 2 类别阈值查询/基础判定函数。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "adr_2025_class_criteria.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def class_criteria(class_code: str) -> Dict[str, Any]:
    return dict((_load().get("classes") or {}).get(str(class_code), {}))


def thresholds(class_code: str) -> List[Dict[str, Any]]:
    return list(class_criteria(class_code).get("thresholds") or [])


def class3_pg(flash_point: Optional[float], boiling_point: Optional[float]) -> str:
    """按 ADR 2.2.3.1.3 判定 Class 3 PG；数据不足时返回空。"""
    if boiling_point is not None and boiling_point <= 35:
        return "I"
    if flash_point is None:
        return ""
    if flash_point < 23:
        return "II"
    if 23 <= flash_point <= 60:
        return "III"
    return ""


def class61_pg(
    oral: Optional[float] = None,
    dermal: Optional[float] = None,
    dust_mist: Optional[float] = None,
    vapor: Optional[float] = None,
    vapor_saturated_ppmv: Optional[float] = None,
) -> str:
    """按 ADR 2.2.61.1.7/2.2.61.1.8 返回最严重 PG。"""
    pgs: List[str] = []
    if oral is not None:
        pgs.append("I" if oral <= 5 else ("II" if oral <= 50 else ("III" if oral <= 300 else "")))
    if dermal is not None:
        pgs.append("I" if dermal <= 50 else ("II" if dermal <= 200 else ("III" if dermal <= 1000 else "")))
    if dust_mist is not None:
        pgs.append("I" if dust_mist <= 0.2 else ("II" if dust_mist <= 2 else ("III" if dust_mist <= 4 else "")))
    if vapor is not None:
        # 蒸气必须同时满足 V/LC50 比例；饱和蒸气压缺失时不能直接给 PG。
        pgs.append(vapor_pg(vapor, vapor_saturated_ppmv))
    valid = [p for p in pgs if p]
    return min(valid, key=lambda p: {"I": 0, "II": 1, "III": 2}[p]) if valid else ""


def mixture_ate(components: List[Dict[str, Any]], route: str) -> Optional[float]:
    """按 ADR 2.2.61.1.10 / GHS 加和公式计算混合物 ATE。

    components 每项包含 concentration（或 mass_percent）和 ate；
    route 仅用于调用方标记（oral/dermal/inhalation）。
    """
    denom = 0.0
    found = False
    for c in components or []:
        conc = c.get("concentration", c.get("mass_percent"))
        try:
            conc = float(str(conc).replace("%", ""))
        except (TypeError, ValueError):
            continue
        ate = c.get("ate")
        if ate is None:
            ate = c.get("ate_" + route)
        try:
            ate = float(ate)
        except (TypeError, ValueError):
            continue
        if conc <= 0 or ate <= 0:
            continue
        found = True
        denom += conc / ate
    if not found or denom <= 0:
        return None
    return 100.0 / denom


def vapor_pg(lc50_ppmv: Optional[float], saturated_vapor_ppmv: Optional[float]) -> str:
    """ADR 2.2.61.1.8 的蒸气 V/LC50 判据。"""
    if lc50_ppmv is None:
        return ""
    v = saturated_vapor_ppmv
    if lc50_ppmv <= 1000 and v is not None and v >= 10 * lc50_ppmv:
        return "I"
    if lc50_ppmv <= 3000 and v is not None and v >= lc50_ppmv:
        return "II"
    if lc50_ppmv <= 5000 and v is not None and v >= 0.2 * lc50_ppmv:
        return "III"
    return ""


def class8_mixture_trace(ingredients: List[Dict[str, Any]]) -> Dict[str, Any]:
    """ADR 2.2.8.1.6.3 逐步计算，返回步骤和每条成分贡献。"""
    steps = [("I", {"I"}, 5.0), ("II", {"I", "II"}, 5.0), ("III", {"I", "II", "III"}, 5.0)]
    trace = []
    for step, allowed, gcl in steps:
        total = 0.0
        contributions = []
        for item in ingredients or []:
            pg = str(item.get("pg") or "")
            if pg not in allowed:
                continue
            try:
                conc = float(str(item.get("concentration", 0)).replace("%", ""))
            except (TypeError, ValueError):
                continue
            if conc < 1:
                continue
            scl = item.get("scl") or {}
            limit = scl.get(step) if isinstance(scl, dict) else None
            if limit is None:
                limit = item.get(f"scl_{step}") or gcl
            try:
                limit = float(str(limit).replace("%", ""))
            except (TypeError, ValueError):
                limit = gcl
            if limit <= 0:
                limit = gcl
            term = conc / limit
            total += term
            contributions.append({"pg": pg, "concentration": conc, "limit": limit,
                                  "term": round(term, 6)})
        passed = total >= 1.0
        trace.append({"step": step, "set": sorted(allowed), "gcl": gcl,
                      "sum": round(total, 6), "threshold": 1.0,
                      "passed": passed, "contributions": contributions})
        if passed:
            return {"pg": step, "steps": trace, "status": "matched"}
    return {"pg": "", "steps": trace, "status": "not_applicable"}


def class8_mixture_pg(ingredients: List[Dict[str, Any]]) -> str:
    """ADR 2.2.8.1.6.3 的加权浓度计算（通用/特定浓度限值）。"""
    return str(class8_mixture_trace(ingredients).get("pg") or "")


def class8_bridging(method: str, tested_pg: str, **kwargs: Any) -> Dict[str, Any]:
    """ADR 2.2.8.1.6.2 的架桥原则高层校验。

    返回 supported/not_determinable；不满足条件时不会猜测 PG。
    """
    method = str(method or "").strip().lower()
    pg = str(tested_pg or "").strip().upper()
    if method in ("dilution", "稀释"):
        if (kwargs.get("diluent_not_class8") and kwargs.get("diluent_not_affect_pg")
                and kwargs.get("diluent_not_increase_corrosivity", True) is not False):
            return {"status": "supported", "pg": pg, "basis": "稀释：稀释剂不属 Class 8 且不影响 PG"}
    elif method in ("batching", "批次"):
        if (kwargs.get("same_manufacturer")
                and kwargs.get("no_significant_variation", True) is not False):
            return {"status": "supported", "pg": pg, "basis": "批次：同一制造商/控制条件"}
    elif method in ("concentration_pg1", "浓缩"):
        if (pg == "I" and kwargs.get("concentrated")
                and kwargs.get("only_pg1_concentrated", True) is not False):
            return {"status": "supported", "pg": "I", "basis": "PG I 浓缩后仍为 PG I"}
    elif method in ("interpolation", "内插"):
        if (kwargs.get("tested_pg_a") == kwargs.get("tested_pg_b")
                and kwargs.get("same_ingredients")
                and kwargs.get("same_active_ingredients", True) is not False
                and kwargs.get("intermediate_concentrations", True) is not False):
            return {"status": "supported", "pg": str(kwargs.get("tested_pg_a") or "").upper(),
                    "basis": "同一 PG 内插"}
    elif method in ("similar", "相似"):
        if (kwargs.get("same_ingredients") and kwargs.get("same_pg")
                and kwargs.get("b_concentration_same", True) is not False
                and kwargs.get("a_c_equivalent_hazard", True) is not False):
            return {"status": "supported", "pg": pg, "basis": "相似混合物架桥"}
    return {"status": "not_determinable", "pg": "", "basis": "架桥条件不完整或不满足"}


def aquatic_mixture_category(acute1_sum: Optional[float], chronic1_sum: Optional[float],
                             chronic2_sum: Optional[float], m_factor: Optional[float] = 1.0) -> str:
    """ADR 2.2.9.1.10.4 混合物水生环境加和阈值（百分比）。"""
    m = 1.0 if m_factor is None else float(m_factor)
    if acute1_sum is not None and float(acute1_sum) * m >= 25:
        return "Acute 1"
    if chronic1_sum is not None and float(chronic1_sum) * m >= 25:
        return "Chronic 1"
    if chronic1_sum is not None and chronic2_sum is not None:
        if float(chronic1_sum) * m * 10 + float(chronic2_sum) >= 25:
            return "Chronic 2"
    return ""


def class8_pg(exposure_minutes: Optional[float]) -> str:
    """按 ADR 2.2.8.1.5.3 的暴露时间阈值判定 PG。"""
    if exposure_minutes is None:
        return ""
    if exposure_minutes <= 3:
        return "I"
    if exposure_minutes <= 60:
        return "II"
    if exposure_minutes <= 240:
        return "III"
    return ""


def summary_text() -> str:
    data = _load()
    classes = data.get("classes") or {}
    return "\n".join([
        "ADR 2025 2.2 类别阈值",
        f"类别：{len(classes)}",
        f"阈值/条件：{sum(len(v.get('thresholds') or []) for v in classes.values())}",
    ])


__all__ = [
    "class_criteria", "thresholds", "class3_pg", "class61_pg",
    "class8_pg", "class8_mixture_pg", "class8_mixture_trace", "class8_bridging", "aquatic_mixture_category",
    "mixture_ate", "vapor_pg", "summary_text",
]
