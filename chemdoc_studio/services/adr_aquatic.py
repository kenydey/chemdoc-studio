# -*- coding: utf-8 -*-
"""ADR 2025 Class 9 水生环境 M 因子与混合物分类辅助。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = BASE_DIR / "data" / "adr_2025_aquatic_m_factors.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _decade_factor(value: float, upper: float, base_m: int) -> int:
    """表内区间之外的 10 倍区间继续推算。"""
    m = base_m
    upper_bound = upper
    lower_bound = upper / 10.0
    while value <= lower_bound and lower_bound > 0:
        m *= 10
        upper_bound = lower_bound
        lower_bound /= 10.0
    return m


def m_factor_acute(lc50: Optional[float]) -> Optional[int]:
    if lc50 is None or lc50 <= 0:
        return None
    # 表内上限小于等于 1；大于 1 不需要 M 因子（按 1 处理）。
    if lc50 > 1.0:
        return 1
    base_upper = 1.0
    base_m = 1
    for row in _load().get("acute") or []:
        if row["min_exclusive"] < lc50 <= row["max_inclusive"]:
            return int(row["m"])
        # 找到最接近的基准区间用于继续推算。
        base_upper = float(row["max_inclusive"])
        base_m = int(row["m"])
    return _decade_factor(lc50, base_upper, base_m)


def m_factor_chronic(noec: Optional[float], rapidly_degradable: bool = False) -> Optional[int]:
    if noec is None or noec <= 0:
        return None
    if (rapidly_degradable and noec > 0.01) or (not rapidly_degradable and noec > 0.1):
        return 1
    if rapidly_degradable:
        # 0.01<NOEC<=0.1 档 ADR 表为 "-"；不适用 M 因子，按 1 进入求和。
        if noec > 0.01:
            return 1
        base_m = 1
        base_upper = 0.01
    else:
        base_m = 1
        base_upper = 0.1
    for row in _load().get("chronic") or []:
        if row["min_exclusive"] < noec <= row["max_inclusive"]:
            return int(row["m_rd"] if rapidly_degradable else row["m_nrd"])
        base_upper = float(row["max_inclusive"])
        base_m = int(row["m_rd"] if rapidly_degradable else row["m_nrd"])
    return _decade_factor(noec, base_upper, base_m)


def mixture_category(acute_sum: Optional[float], chronic1_sum: Optional[float],
                     chronic2_sum: Optional[float], m_factor: Optional[float] = 1.0) -> str:
    m = 1.0 if m_factor is None else float(m_factor)
    if acute_sum is not None and float(acute_sum) * m >= 25:
        return "Acute 1"
    if chronic1_sum is not None and float(chronic1_sum) * m >= 25:
        return "Chronic 1"
    if chronic1_sum is not None and chronic2_sum is not None:
        if float(chronic1_sum) * m * 10 + float(chronic2_sum) >= 25:
            return "Chronic 2"
    return ""


def _min_endpoint(primary: Optional[float], endpoints: Optional[Dict[str, Any]]) -> Optional[float]:
    values = []
    if primary is not None:
        values.append(float(primary))
    for value in (endpoints or {}).values():
        try:
            if value is not None and float(value) > 0:
                values.append(float(value))
        except (TypeError, ValueError):
            continue
    return min(values) if values else None


def classify_tested_mixture(
    lc50: Optional[float] = None,
    noec: Optional[float] = None,
    rapidly_degradable: Optional[bool] = None,
    bcf: Optional[float] = None,
    log_kow: Optional[float] = None,
    ecx: Optional[float] = None,
    acute_endpoints: Optional[Dict[str, Any]] = None,
    chronic_endpoints: Optional[Dict[str, Any]] = None,
    water_solubility_mg_l: Optional[float] = None,
) -> Dict[str, Any]:
    """ADR 2.2.9.1.10.4.3 / Table 2.2.9.1.10.3.1 测试混合物直接分类。

    acute_endpoints/chronic_endpoints 支持 fish/crustacea/algae 多个终点，
    自动取最低有效值；water_solubility 以上不按急性/慢性分类。
    """
    lc50 = _min_endpoint(lc50, acute_endpoints)
    noec = _min_endpoint(noec, chronic_endpoints)
    if water_solubility_mg_l is not None and lc50 is not None and lc50 > water_solubility_mg_l:
        lc50 = None
    acute = "Acute 1" if lc50 is not None and lc50 <= 1.0 else ""
    chronic = ""
    chronic_value = noec if noec is not None else ecx
    if chronic_value is not None:
        if rapidly_degradable is True:
            if chronic_value <= 0.01:
                chronic = "Chronic 1"
            elif chronic_value <= 0.1:
                chronic = "Chronic 2"
        else:
            if chronic_value <= 0.1:
                chronic = "Chronic 1"
            elif chronic_value <= 1.0:
                chronic = "Chronic 2"
    elif lc50 is not None:
        if (rapidly_degradable is not True or (bcf is not None and bcf >= 500)
                or (log_kow is not None and log_kow >= 4)):
            if lc50 <= 1.0:
                chronic = "Chronic 1"
            elif lc50 <= 10.0:
                chronic = "Chronic 2"
    category = acute or chronic
    return {
        "acute": acute,
        "chronic": chronic,
        "category": category,
        "tier": "tested-mixture",
        "basis": "ADR 2.2.9.1.10.4.3",
    }


def additivity_acute(ingredients: List[Dict[str, Any]]) -> Optional[float]:
    """L(E)C50m = ΣCi / Σ(Ci / L(E)C50i)，Ci 为质量百分比。"""
    total = 0.0
    denom = 0.0
    for item in ingredients or []:
        if not isinstance(item, dict):
            continue
        try:
            conc = float(item.get("concentration", 0))
            lc50 = float(item.get("lc50"))
        except (TypeError, ValueError):
            continue
        if conc > 0 and lc50 > 0:
            total += conc
            denom += conc / lc50
    return total / denom if total > 0 and denom > 0 else None


def additivity_chronic(ingredients: List[Dict[str, Any]]) -> Optional[float]:
    """EqNOECm = ΣCi / [Σ(Ci/NOECi) + Σ(Cj/(0.1 NOECj))]。"""
    total = 0.0
    denom = 0.0
    for item in ingredients or []:
        if not isinstance(item, dict):
            continue
        try:
            conc = float(item.get("concentration", 0))
            noec = float(item.get("noec"))
        except (TypeError, ValueError):
            continue
        if conc <= 0 or noec <= 0:
            continue
        total += conc
        if item.get("rapidly_degradable") is True:
            denom += conc / noec
        else:
            denom += conc / (0.1 * noec)
    return total / denom if total > 0 and denom > 0 else None


def aquatic_bridging(method: str, tested_category: str, **kwargs: Any) -> Dict[str, Any]:
    """ADR 2.2.9.1.10.4.4 架桥原则的高层校验。"""
    method = str(method or "").strip().lower()
    cat = str(tested_category or "").strip()
    if method in ("dilution", "稀释"):
        if (kwargs.get("diluent_equivalent_or_less_hazardous")
                and kwargs.get("diluent_not_affect_hazard")
                and kwargs.get("diluent_not_increase_hazard", True) is not False):
            return {"status": "supported", "category": cat, "basis": "稀释架桥"}
    elif method in ("batching", "批次"):
        if (kwargs.get("same_manufacturer")
                and kwargs.get("no_significant_variation", True) is not False):
            return {"status": "supported", "category": cat, "basis": "批次架桥"}
    elif method in ("concentration", "浓缩"):
        if (cat in ("Acute 1", "Chronic 1") and kwargs.get("concentrated")
                and kwargs.get("only_severe_ingredients_concentrated", True) is not False):
            return {"status": "supported", "category": cat, "basis": "最高类别浓缩架桥"}
    elif method in ("interpolation", "内插"):
        if (kwargs.get("tested_category_a") == kwargs.get("tested_category_b")
                and kwargs.get("same_ingredients")
                and kwargs.get("same_active_ingredients", True) is not False
                and kwargs.get("intermediate_concentrations", True) is not False):
            return {"status": "supported", "category": str(kwargs.get("tested_category_a") or ""),
                    "basis": "同一类别内插架桥"}
    elif method in ("similar", "相似"):
        if (kwargs.get("same_ingredients") and kwargs.get("same_category")
                and kwargs.get("b_concentration_same", True) is not False
                and kwargs.get("a_c_equivalent_hazard", True) is not False):
            return {"status": "supported", "category": cat, "basis": "相似混合物架桥"}
    return {"status": "not_determinable", "category": "", "basis": "架桥条件不完整"}


CATEGORY_RANK = {"": 0, "Chronic 2": 1, "Chronic 1": 2, "Acute 1": 3}


def more_conservative_category(*categories: str) -> str:
    valid = [str(c or "") for c in categories if str(c or "") in CATEGORY_RANK]
    return max(valid, key=lambda c: CATEGORY_RANK[c]) if valid else ""


def mixture_from_ingredients(ingredients: List[Dict[str, Any]]) -> Dict[str, Any]:
    """按 ADR 2.2.9.1.10.4 的方法自动汇总 Class 9 水生环境混合物。

    支持：
    - 已分类成分的 summation / M 因子；
    - 未分类但有 LC50/NOEC 的成分，先计算 additivity 公式；
    - 缺少数据的相关成分保留 warnings，不伪造分类。
    """
    acute1_sum = 0.0
    chronic1_sum = 0.0
    chronic2_sum = 0.0
    used: List[Dict[str, Any]] = []
    warnings: List[str] = []
    unknown: List[str] = []
    unclassified_acute: List[Dict[str, Any]] = []
    unclassified_chronic: List[Dict[str, Any]] = []
    for item in ingredients or []:
        if not isinstance(item, dict):
            continue
        try:
            conc = float(str(item.get("concentration", 0)).replace("%", ""))
        except (TypeError, ValueError):
            continue
        if conc <= 0:
            continue
        ac = str(item.get("acute_category") or "")
        cc = str(item.get("chronic_category") or "")
        lc50 = item.get("lc50")
        noec = item.get("noec")
        rd = bool(item.get("rapidly_degradable"))
        explicit_m = item.get("m_factor")
        if (ac == "Acute 1" or cc == "Chronic 1") and conc < 0.1:
            continue
        if ac != "Acute 1" and cc not in ("Chronic 1", "Chronic 2") and conc < 1:
            continue
        if ac == "Acute 1":
            m = int(explicit_m) if explicit_m not in (None, "") else (
                m_factor_acute(float(lc50)) if lc50 is not None else 1
            )
            acute1_sum += conc * (m or 1)
            used.append({"acute_category": ac, "concentration": conc, "m": m or 1})
        elif lc50 is not None:
            unclassified_acute.append(item)
        if cc == "Chronic 1":
            m = int(explicit_m) if explicit_m not in (None, "") else (
                m_factor_chronic(float(noec), rd) if noec is not None else 1
            )
            chronic1_sum += conc * (m or 1)
            used.append({"chronic_category": cc, "concentration": conc, "m": m or 1})
        elif cc == "Chronic 2":
            chronic2_sum += conc
            used.append({"chronic_category": cc, "concentration": conc, "m": 1})
        elif noec is not None:
            unclassified_chronic.append(item)
        if ac != "Acute 1" and cc not in ("Chronic 1", "Chronic 2") and lc50 is None and noec is None:
            unknown.append(str(item.get("name") or ""))
    # 未分类但有急/慢性端点的成分：先按 additivity 公式得到该部分的毒性。
    extra = {}
    if unclassified_acute:
        lc50m = additivity_acute(unclassified_acute)
        part_conc = sum(float(str(x.get("concentration", 0)).replace("%", "")) for x in unclassified_acute)
        if lc50m is not None:
            part_cat = classify_tested_mixture(lc50=lc50m)
            extra["acute_lc50m"] = lc50m
            extra["acute_part_category"] = part_cat["acute"]
            if part_cat["acute"] == "Acute 1":
                m = m_factor_acute(lc50m) or 1
                acute1_sum += part_conc * m
    if unclassified_chronic:
        eq_noec = additivity_chronic(unclassified_chronic)
        part_conc = sum(float(str(x.get("concentration", 0)).replace("%", "")) for x in unclassified_chronic)
        if eq_noec is not None:
            all_rd = all(bool(x.get("rapidly_degradable")) for x in unclassified_chronic)
            part_cat = classify_tested_mixture(noec=eq_noec, rapidly_degradable=all_rd)
            extra["chronic_eq_noecm"] = eq_noec
            extra["chronic_part_category"] = part_cat["chronic"]
            if part_cat["chronic"] == "Chronic 1":
                m = m_factor_chronic(eq_noec, all_rd) or 1
                chronic1_sum += part_conc * m
            elif part_cat["chronic"] == "Chronic 2":
                chronic2_sum += part_conc
    if unknown:
        warnings.append(f"缺少可用急/慢性水生数据的相关成分：{', '.join(x for x in unknown if x)}")
    category = mixture_category(acute1_sum, chronic1_sum, chronic2_sum, 1.0)
    return {
        "acute1_sum": acute1_sum,
        "chronic1_sum": chronic1_sum,
        "chronic2_sum": chronic2_sum,
        "category": category,
        "ingredients": used,
        "warnings": warnings,
        "tier": "summation+additivity" if (unclassified_acute or unclassified_chronic) else "summation",
        **extra,
    }


def summary_text() -> str:
    return "\n".join([
        "ADR 2025 Class 9 M 因子表",
        f"急性区间：{len(_load().get('acute') or [])}",
        f"慢性区间：{len(_load().get('chronic') or [])}",
    ])


__all__ = ["m_factor_acute", "m_factor_chronic", "mixture_category", "more_conservative_category", "mixture_from_ingredients", "classify_tested_mixture", "additivity_acute", "additivity_chronic", "aquatic_bridging", "summary_text"]
