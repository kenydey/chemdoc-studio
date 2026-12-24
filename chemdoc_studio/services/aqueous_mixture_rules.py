# -*- coding: utf-8 -*-
"""
水溶液混合物物理危害规则（GB 30000 / GHS）

当水（CAS 7732-18-5）为配方最大单一组分时，已溶解易燃/易爆/氧化性溶质的纯物质
物理危害 H 码不应直接并集继承到混合物：
- 易燃/易爆：H200–H205、H220–H228
- 氧化剂：H270–H272
若混合物有实测闪点 < 60°C，则保留易燃液体 H224/H225/H226（GB 30000.5）。
并列最大组分时保守不抑制。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Union

WATER_CAS = "7732-18-5"

EXPLOSIVE_H: Set[str] = {"H200", "H201", "H202", "H203", "H204", "H205"}
FLAMMABLE_H: Set[str] = {
    "H220", "H221", "H222", "H223", "H224", "H225", "H226", "H228",
}
OXIDIZER_H: Set[str] = {"H270", "H271", "H272"}
PHYSICAL_H_TO_SUPPRESS: Set[str] = EXPLOSIVE_H | FLAMMABLE_H | OXIDIZER_H

# 闪点例外仅保留易燃液体 H 码（气体/气溶胶/固体/氧化剂仍抑制）
FLAMMABLE_LIQUID_H: Set[str] = {"H224", "H225", "H226"}

PHYSICAL_GHS_PATTERNS = (
    "FLAM",
    "EXPLOS",
    "EXPLO",
    "OXID",
    "易燃",
    "爆炸",
    "氧化",
)

# 易燃/易爆/氧化剂相关防范说明（抑制后若无对应 H 则清除）
FLAMMABLE_P: Set[str] = {
    "P210",
    "P233",
    "P235",
    "P240",
    "P241",
    "P242",
    "P243",
    "P370+P378",
    "P403+P235",
}
OXIDIZER_P: Set[str] = {
    "P220",
    "P221",
    "P283",
    "P306+P360",
    "P371+P380+P375",
    "P370+P378",
}
PHYSICAL_P_TO_SUPPRESS: Set[str] = FLAMMABLE_P | OXIDIZER_P

FLASH_POINT_FLAMMABLE_THRESHOLD_C = 60.0


def _normalize_cas(cas: Optional[str]) -> str:
    return (cas or "").strip()


def _normalize_h(h: str) -> str:
    m = re.search(r"H\d+[A-Za-z]*", (h or "").strip(), re.I)
    return m.group(0).upper() if m else (h or "").strip().upper()


def _parse_percent(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace("%", "").replace("％", "")
    if not s:
        return 0.0
    try:
        return float(s)
    except ValueError:
        m = re.search(r"[-+]?\d*\.?\d+", s)
        if m:
            try:
                return float(m.group())
            except ValueError:
                pass
    return 0.0


def _component_percent(comp: Dict[str, Any]) -> float:
    if "mass_percent" in comp and comp.get("mass_percent") is not None:
        return _parse_percent(comp.get("mass_percent"))
    if "percent" in comp and comp.get("percent") is not None:
        return _parse_percent(comp.get("percent"))
    if "concentration" in comp and comp.get("concentration") is not None:
        return _parse_percent(comp.get("concentration"))
    return 0.0


def _is_water_component(comp: Dict[str, Any]) -> bool:
    cas = _normalize_cas(comp.get("cas") or comp.get("cas_number"))
    if cas == WATER_CAS:
        return True
    name_cn = str(comp.get("name_cn") or "").strip()
    name = str(comp.get("name") or comp.get("name_en") or "").strip().lower()
    water_names = {"水", "纯水", "去离子水", "蒸馏水", "超纯水"}
    if name_cn in water_names:
        return True
    if name in {"water", "deionized water", "distilled water"}:
        return True
    return False


def get_water_percent(components: List[Dict[str, Any]]) -> float:
    """合计配方中水（CAS 7732-18-5）的质量百分比。"""
    total = 0.0
    for comp in components or []:
        if _is_water_component(comp):
            total += _component_percent(comp)
    return total


def is_aqueous_mixture(components: List[Dict[str, Any]]) -> bool:
    """
    水为配方中唯一最大单一组分时视为水溶液环境。
    并列最大（如 50% 水 + 50% 酸）时保守返回 False，不抑制。
    """
    if not components:
        return False
    water_pct = get_water_percent(components)
    if water_pct <= 0:
        return False

    max_other = 0.0
    for comp in components:
        if _is_water_component(comp):
            continue
        max_other = max(max_other, _component_percent(comp))

    # 唯一最大：水含量严格大于其它任一组分
    return water_pct > max_other


def _parse_flash_point(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s or s in {"无可用数据", "N/A", "n/a", "-"}:
        return None
    # 支持 "23 °C" / "< 23" / "23-25"
    m = re.search(r"[-+]?\d+\.?\d*", s.replace(",", "."))
    if not m:
        return None
    try:
        return float(m.group())
    except ValueError:
        return None


def get_mixture_flash_point(
    components: List[Dict[str, Any]],
    mixture_flash_point: Optional[Any] = None,
) -> Optional[float]:
    """
    优先使用混合物级实测闪点；否则不从纯溶质闪点推断混合物闪点
    （避免用乙醇纯物质闪点误判水溶液）。
    仅当某组分标记 mixture_flash_point / is_mixture_fp 时采用。
    """
    fp = _parse_flash_point(mixture_flash_point)
    if fp is not None:
        return fp

    for comp in components or []:
        if comp.get("mixture_flash_point") is not None:
            fp = _parse_flash_point(comp.get("mixture_flash_point"))
            if fp is not None:
                return fp
        raw = comp.get("raw_data") or comp.get("raw") or {}
        if isinstance(raw, dict) and raw.get("mixture_flash_point") is not None:
            fp = _parse_flash_point(raw.get("mixture_flash_point"))
            if fp is not None:
                return fp
    return None


def should_suppress_physical_h(
    components: List[Dict[str, Any]],
    mixture_flash_point: Optional[Any] = None,
) -> bool:
    """
    水溶液且（无闪点数据 或 闪点 ≥ 60°C）时抑制易燃/易爆物理 H。
    闪点 < 60°C 时不抑制易燃液体相关判定（由 filter 保留 H224–H226）。
    """
    if not is_aqueous_mixture(components):
        return False
    fp = get_mixture_flash_point(components, mixture_flash_point)
    if fp is not None and fp < FLASH_POINT_FLAMMABLE_THRESHOLD_C:
        return False
    return True


def _h_codes_to_suppress(
    components: List[Dict[str, Any]],
    mixture_flash_point: Optional[Any] = None,
) -> Set[str]:
    """返回应抑制的物理 H 码集合；闪点 < 60°C 时不抑制（保留易燃分类）。"""
    if not should_suppress_physical_h(components, mixture_flash_point):
        return set()
    return set(PHYSICAL_H_TO_SUPPRESS)


def filter_physical_h_codes(
    h_codes: List[str],
    components: Optional[List[Dict[str, Any]]] = None,
    mixture_flash_point: Optional[Any] = None,
    force_suppress: Optional[bool] = None,
) -> List[str]:
    """过滤易燃/易爆物理 H 码，保留健康/环境等其它 H。"""
    if not h_codes:
        return []
    if force_suppress is False:
        return list(h_codes)
    to_drop = set()
    if components is not None:
        to_drop = _h_codes_to_suppress(components, mixture_flash_point)
    elif force_suppress:
        to_drop = set(PHYSICAL_H_TO_SUPPRESS)
    if not to_drop:
        return list(h_codes)

    out: List[str] = []
    for h in h_codes:
        hn = _normalize_h(h)
        # 整句或仅代码
        code_only = hn if hn in PHYSICAL_H_TO_SUPPRESS else None
        if not code_only:
            m = re.match(r"^(H\d+[A-Za-z]*)\b", (h or "").strip(), re.I)
            if m:
                code_only = m.group(1).upper()
        if code_only and code_only in to_drop:
            continue
        out.append(h)
    return out


def filter_physical_ghs_classes(
    classifications: Union[List[str], Dict[str, List[str]]],
    components: Optional[List[Dict[str, Any]]] = None,
    mixture_flash_point: Optional[Any] = None,
    force_suppress: Optional[bool] = None,
) -> Union[List[str], Dict[str, List[str]]]:
    """移除 Flam./Explos./Oxid. 等物理危害 GHS 分类。"""
    suppress = force_suppress
    if suppress is None and components is not None:
        suppress = bool(_h_codes_to_suppress(components, mixture_flash_point))
    if not suppress:
        return classifications

    def _keep(label: str) -> bool:
        u = (label or "").upper()
        label_s = label or ""
        # 英文：FLAM / EXPLOS / OXID；中文：易燃 / 爆炸 / 氧化（氧化剂）
        if any(p in u for p in ("FLAM", "EXPLOS", "EXPLO", "OXID")):
            return False
        if any(p in label_s for p in ("易燃", "爆炸", "氧化")):
            return False
        return True

    if isinstance(classifications, dict):
        result: Dict[str, List[str]] = {}
        for key, vals in classifications.items():
            if key == "physical":
                result[key] = [c for c in (vals or []) if _keep(c)]
            else:
                # 健康/环境列表中若误混入氧化剂分类字符串也过滤
                result[key] = [c for c in (vals or []) if _keep(c)]
        return result
    return [c for c in (classifications or []) if _keep(c)]


def filter_flammable_p_codes(
    p_codes: List[str],
    remaining_h: Optional[List[str]] = None,
) -> List[str]:
    """若剩余 H 中无易燃/易爆/氧化剂码，则清除对应物理危害 P 码。"""
    if not p_codes:
        return []
    remaining = {_normalize_h(h) for h in (remaining_h or [])}
    still_physical = bool(remaining & PHYSICAL_H_TO_SUPPRESS)
    if still_physical:
        return list(p_codes)

    out: List[str] = []
    for p in p_codes:
        pn = (p or "").strip().upper()
        pn_norm = re.sub(r"\s+", "", pn)
        if pn_norm in PHYSICAL_P_TO_SUPPRESS or pn in PHYSICAL_P_TO_SUPPRESS:
            continue
        if pn_norm in {"P210", "P233", "P240", "P241", "P242", "P243", "P235", "P220", "P221"}:
            continue
        out.append(p)
    return out


def apply_aqueous_suppression(
    mixture_result: Dict[str, Any],
    all_components: List[Dict[str, Any]],
    mixture_flash_point: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    统一后处理：过滤 classification / h_statements / p_statements。
    不重算 signal_word（由调用方在过滤后重算）。
    """
    if not mixture_result or not all_components:
        return mixture_result

    to_drop = _h_codes_to_suppress(all_components, mixture_flash_point)
    if not to_drop:
        return mixture_result

    result = dict(mixture_result)

    # classification
    classification = result.get("classification")
    if classification is not None:
        result["classification"] = filter_physical_ghs_classes(
            classification,
            components=all_components,
            mixture_flash_point=mixture_flash_point,
        )

    # h_statements: Dict[reg, list] 或 list
    h_statements = result.get("h_statements")
    filtered_h_flat: List[str] = []
    if isinstance(h_statements, dict):
        new_h: Dict[str, List[str]] = {}
        for reg, codes in h_statements.items():
            filtered = filter_physical_h_codes(
                list(codes or []),
                components=all_components,
                mixture_flash_point=mixture_flash_point,
            )
            new_h[reg] = filtered
            if reg == "GHS" or (not filtered_h_flat and filtered):
                filtered_h_flat = filtered
        result["h_statements"] = new_h
        if "GHS" in new_h:
            filtered_h_flat = new_h["GHS"]
    elif isinstance(h_statements, list):
        filtered_h_flat = filter_physical_h_codes(
            h_statements,
            components=all_components,
            mixture_flash_point=mixture_flash_point,
        )
        result["h_statements"] = filtered_h_flat

    # p_statements: Dict with core / by_hazard 或 list
    p_statements = result.get("p_statements")
    if isinstance(p_statements, dict):
        new_p = dict(p_statements)
        core = list(new_p.get("core") or [])
        new_p["core"] = filter_flammable_p_codes(core, filtered_h_flat)
        by_hazard = new_p.get("by_hazard")
        if isinstance(by_hazard, dict):
            bh = dict(by_hazard)
            if "flammability" in bh:
                if not (set(_normalize_h(h) for h in filtered_h_flat) & PHYSICAL_H_TO_SUPPRESS):
                    bh["flammability"] = []
            new_p["by_hazard"] = bh
        result["p_statements"] = new_p
    elif isinstance(p_statements, list):
        result["p_statements"] = filter_flammable_p_codes(p_statements, filtered_h_flat)

    result["_aqueous_physical_suppressed"] = True
    result["_suppressed_h_codes"] = sorted(to_drop)
    return result
