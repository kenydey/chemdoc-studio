# -*- coding: utf-8 -*-
"""运输分类规则函数（Class 3/8/6.1 及 2/4/5 试验候选）。

规则以“数据不足时不伪造结论”为原则；当前函数输出保留旧版运输服务
兼容的元组/字典结构，由 engine 转换为 TransportCandidate。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..classification.models import MixtureAssessment
from ..transport_data_fetcher import _safe_float, parse_temperature_to_c


def component_fp_bp(per_ingredient_data: Optional[Sequence[Dict[str, Any]]]) -> Tuple[Optional[float], Optional[float]]:
    fps: List[float] = []
    bps: List[float] = []
    for item in per_ingredient_data or []:
        raw = (item or {}).get("raw") or {}
        fp = parse_temperature_to_c(raw.get("flash_point") if raw.get("flash_point") is not None else raw.get("flash_point_c"))
        bp = parse_temperature_to_c(raw.get("boiling_point") if raw.get("boiling_point") is not None else raw.get("boiling_point_c"))
        if fp is not None:
            fps.append(fp)
        if bp is not None:
            bps.append(bp)
    return (min(fps) if fps else None, min(bps) if bps else None)


def pg_rank(pg: str) -> int:
    return {"I": 1, "II": 2, "III": 3}.get((pg or "").upper(), 9)


def _hazard(assessment: MixtureAssessment, key: str):
    return [h for h in assessment.hazards if h.hazard_key == key]


def _acute_categories(assessment: MixtureAssessment) -> Dict[str, Any]:
    return assessment.acute_toxicity or {}


def class3_candidate(
    assessment: MixtureAssessment,
    per_data: Optional[Sequence[Dict[str, Any]]],
    mixture_properties: Optional[Dict[str, Any]],
) -> Tuple[Optional[str], Optional[float], Optional[float], bool]:
    props = mixture_properties if isinstance(mixture_properties, dict) else {}
    fp = props.get("flash_point_c", props.get("flash_point"))
    bp = props.get("initial_boiling_point_c", props.get("boiling_point_c", props.get("boiling_point")))
    fp = _safe_float(fp) if fp is not None else None
    bp = _safe_float(bp) if bp is not None else None
    estimated = False
    if fp is None:
        fp, _ = component_fp_bp(per_data)
        estimated = fp is not None
    if bp is None:
        _, bp = component_fp_bp(per_data)
        estimated = estimated or bp is not None
    if fp is None:
        return None, fp, bp, False
    if fp < 23:
        if bp is not None:
            return ("I" if bp <= 35 else "II"), fp, bp, estimated
        # 初始沸点缺失时无法区分 I/II；按 II 暂定，并强制保留估计标记。
        return "II", fp, bp, True
    if fp <= 60:
        return "III", fp, bp, estimated
    return None, fp, bp, estimated


def class8_candidate(assessment: MixtureAssessment) -> Tuple[Optional[str], bool]:
    skin = _hazard(assessment, "skin_corr")
    if not skin:
        return None, False
    cat = str(skin[0].category or "").upper()
    if cat == "1A":
        return "I", False
    if cat == "1B":
        return "II", False
    if cat == "1C":
        return "III", False
    # H314 但无 1A/1B/1C 子类：按 II 作为保守/暂定值，需按实际暴露时间核对。
    return "II", True


def _transport_pg_from_ate(ate: Any, route: str, form: str = "", unit: str = "", props: Optional[Dict[str, Any]] = None) -> str:
    """按运输规则阈值从实际 ATE/LC50 得到 PG；不能仅凭 GHS 类别映射。"""
    value = _safe_float(ate)
    if value is None or value <= 0:
        return ""
    unit_l = (unit or "").strip().lower().replace(" ", "")
    if route in ("oral", "dermal"):
        if unit_l and unit_l not in ("mg/kg", "mgkg"):
            return ""
        if route == "oral":
            return "I" if value <= 5 else "II" if value <= 50 else "III" if value <= 300 else ""
        return "I" if value <= 50 else "II" if value <= 200 else "III" if value <= 1000 else ""
    if form == "dust_mist":
        if unit_l and unit_l not in ("mg/l", "mgl"):
            return ""
        return "I" if value <= 0.2 else "II" if value <= 2 else "III" if value <= 4 else ""
    if form in ("gas", "vapor"):
        if unit_l and unit_l not in ("ppmv", "ppm"):
            # mg/L 需要分子量换算；不能在未换算时直接拿 ppmV 阈值比较。
            return ""
        if form == "vapor":
            try:
                from ..adr_criteria import vapor_pg
                sat = _safe_float((props or {}).get("vapor_saturated_concentration_ppmv"))
                return vapor_pg(value, sat)
            except Exception:
                return ""
        return "I" if value <= 1000 else "II" if value <= 3000 else "III" if value <= 5000 else ""
    return ""


def _class61_entries(assessment: MixtureAssessment, props: Optional[Dict[str, Any]] = None) -> List[Tuple[str, str]]:
    entries: List[Tuple[str, str]] = []
    acute = _acute_categories(assessment)
    for route in ("oral", "dermal"):
        info = acute.get(route)
        if not isinstance(info, dict):
            continue
        pg = _transport_pg_from_ate(info.get("ate"), route, unit=str(info.get("unit") or ""), props=props)
        if pg:
            entries.append((route, pg))
    info = acute.get("inhalation")
    if isinstance(info, dict):
        if any(k in info for k in ("gas", "vapor", "dust_mist")):
            for form in ("gas", "vapor", "dust_mist"):
                sub = info.get(form)
                if not isinstance(sub, dict):
                    continue
                pg = _transport_pg_from_ate(sub.get("ate"), "inhalation", form=form, unit=str(sub.get("unit") or ""), props=props)
                if pg:
                    entries.append(("inhalation", pg))
        else:
            form = str(info.get("form") or "").strip().lower()
            if form in ("gas", "vapor", "dust_mist"):
                pg = _transport_pg_from_ate(info.get("ate"), "inhalation", form=form, unit=str(info.get("unit") or ""), props=props)
                if pg:
                    entries.append(("inhalation", pg))
    return entries


def class61_candidate(assessment: MixtureAssessment, mixture_properties: Optional[Dict[str, Any]] = None) -> Tuple[Optional[str], List[str]]:
    props = mixture_properties if isinstance(mixture_properties, dict) else {}
    entries = _class61_entries(assessment, props)
    if not entries:
        return None, []
    best_route, pg = entries[0]
    for route, candidate in entries[1:]:
        if pg_rank(candidate) < pg_rank(pg):
            pg, best_route = candidate, route
    routes = [best_route] + [r for r, _ in entries if r != best_route]
    routes = list(dict.fromkeys(routes))
    return pg, routes


def physical_transport_candidate(
    assessment: MixtureAssessment,
    mixture_properties: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """从混合物试验数据得到 Class 2/4/5 候选。

    这些类别的运输 PG/UN 仍受 GB 12268/GB 6944 特殊规定和试验方法影响，
    这里只提供可解释的候选，并强制返回 provisional/not_determinable。
    """
    props = mixture_properties if isinstance(mixture_properties, dict) else {}

    def txt(key: str) -> str:
        return str(props.get(key) or "").strip().upper()

    if txt("aerosol_category"):
        return {
            "class": "2", "pg": "", "un": "UN 1950", "psn": "AEROSOLS",
            "status": "provisional", "basis": "混合物气溶胶试验数据",
            "assumption": "Class 2 气溶胶需按喷雾/非喷雾及现行运输规则确认 UN 1950 包装与标签",
        }
    flammable_solid = txt("flammable_solid_category")
    if flammable_solid:
        pg = "II" if flammable_solid in ("1", "2") else "III"
        return {
            "class": "4.1", "pg": pg, "un": "UN 1325",
            "psn": "FLAMMABLE SOLID, ORGANIC, N.O.S.", "status": "provisional",
            "basis": f"混合物易燃固体试验类别 {flammable_solid}",
            "assumption": "Class 4.1 PG 需按燃烧速率试验确认，当前为暂定候选",
        }
    self_heating = txt("self_heating_category")
    if self_heating:
        pg = "II" if self_heating in ("1", "2") else "III"
        return {
            "class": "4.2", "pg": pg, "un": "UN 3088",
            "psn": "SELF-HEATING SOLID, ORGANIC, N.O.S.", "status": "provisional",
            "basis": f"混合物自热试验类别 {self_heating}",
            "assumption": "Class 4.2 PG 需按自热试验/包装体积确认，当前为暂定候选",
        }
    water_reactive = txt("water_reactive_category")
    if water_reactive:
        pg = {"1": "I", "2": "II", "3": "III"}.get(water_reactive, "II")
        return {
            "class": "4.3", "pg": pg, "un": "UN 2813",
            "psn": "WATER-REACTIVE SOLID, N.O.S.", "status": "provisional",
            "basis": f"混合物遇水反应试验类别 {water_reactive}",
            "assumption": "Class 4.3 UN/PSN 与副危险性需按具体物质核对，当前为暂定候选",
        }
    oxidizing = txt("oxidizing_category")
    if oxidizing:
        form = txt("oxidizing_form")
        pg = "II" if oxidizing in ("1", "2") else "III"
        if "液体" in form or "LIQUID" in form or form == "L":
            un, psn = "UN 3139", "OXIDIZING LIQUID, N.O.S."
        else:
            un, psn = "UN 1479", "OXIDIZING SOLID, N.O.S."
        return {
            "class": "5.1", "pg": pg, "un": un, "psn": psn,
            "status": "provisional",
            "basis": f"混合物氧化性试验类别 {oxidizing}（形态 {form or '未填'}）",
            "assumption": "Class 5.1 PG 与形态条目需按现行运输规则确认，当前为暂定候选",
        }
    for key, cls in (
        ("explosive_division", "1"), ("self_reactive_category", "4.1"),
        ("organic_peroxide_category", "5.2"),
        ("pyrophoric_liquid", "4.2"), ("pyrophoric_solid", "4.2"),
    ):
        if not txt(key):
            continue
        candidate_class = txt(key) if key == "explosive_division" else cls
        candidates = []
        try:
            from src.transport_database import get_entries_by_class
            candidates = get_entries_by_class(candidate_class, limit=5)
        except Exception:
            candidates = []
        hint = ""
        if candidates:
            names = [
                f"UN {r.get('un')} {r.get('name_cn') or r.get('name_en') or ''}".strip()
                for r in candidates[:3]
            ]
            hint = "；候选（需人工选型）：" + "、".join(names)
        return {
            "class": cls, "pg": "", "un": "", "psn": "",
            "status": "not_determinable", "basis": f"存在 {key} 数据",
            "assumption": f"Class {cls} 需要专门 UN/包装/试验数据，当前无法自动给出运输条目{hint}",
        }
    return None


__all__ = [
    "component_fp_bp", "pg_rank", "class3_candidate", "class8_candidate",
    "class61_candidate", "physical_transport_candidate",
]
