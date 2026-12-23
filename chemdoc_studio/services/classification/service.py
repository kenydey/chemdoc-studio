# -*- coding: utf-8 -*-
"""MixtureAssessment 到旧接口/UI/章节数据的适配层。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .models import MixtureAssessment


def _hazards_by_key(a: MixtureAssessment, key: str):
    return [h for h in a.hazards if h.hazard_key == key]


def _classification_list(a: MixtureAssessment) -> List[str]:
    out: List[str] = []
    for h in a.hazards:
        if h.hazard_class and h.hazard_class not in out:
            out.append(h.hazard_class)
    return out


def _classification_groups(a: MixtureAssessment) -> Dict[str, List[str]]:
    groups = {"health": [], "physical": [], "environment": []}
    health = {"acute", "skin_corr", "skin_irrit", "eye_dam", "eye_irrit", "carc", "muta", "repr",
              "stot_se", "stot_re", "skin_sens", "resp_sens", "asp"}
    physical = {
        "flam_liq", "flam_gas", "flam_solid", "aerosol", "oxid", "explos",
        "explosive", "desensitized_explosive", "self_react", "org_perox",
        "pyro", "self_heat", "water_react", "corr_metals", "gas_pressure",
    }
    env = {"aquatic_acute", "aquatic_chronic"}
    for h in a.hazards:
        target = groups["health"] if h.hazard_key in health else groups["physical"] if h.hazard_key in physical else groups["environment"] if h.hazard_key in env else None
        if target is not None and h.hazard_class and h.hazard_class not in target:
            target.append(h.hazard_class)
    return groups


def _signal_en(value: str) -> str:
    return {"危险": "Danger", "警告": "Warning", "": ""}.get(value or "", value or "")


def tox_detail_from_assessment(assessment: MixtureAssessment) -> Dict[str, Any]:
    detail: Dict[str, Any] = {}
    acute = assessment.acute_toxicity or {}

    def _add_route(route: str, info: Optional[Dict[str, Any]], form: str = "") -> None:
        if not isinstance(info, dict):
            return
        ate = info.get("ate")
        if ate is None:
            return
        unit = info.get("unit") or ("mg/L" if route == "inhalation" else "mg/kg")
        cls = info.get("classification") or "未分类"
        route_label = {"oral": "经口", "dermal": "经皮", "inhalation": "吸入"}[route]
        if route == "inhalation" and form:
            route_label += f"（{ {'gas':'气体','vapor':'蒸气','dust_mist':'粉尘/烟雾'}.get(form, form) }）"
        detail[route] = {
            "ate_mix": ate,
            "ld50_mix": ate,
            "classification": cls,
            "route": route,
            "form": form,
            "unit": unit,
            "summary_text": (
                f"根据 GB/T 16483 加合法，{route_label} ATE_mix = {ate:.3g} {unit}，"
                f"分类为 {cls}。"
            ),
            "contributions": info.get("contributions") or [],
        }

    _add_route("oral", acute.get("oral"))
    _add_route("dermal", acute.get("dermal"))
    inh = acute.get("inhalation") or {}
    if isinstance(inh, dict):
        # 旧 UI 只有一个 inhalation 槽位；按分类严重度选形态，不跨单位比较 ATE。
        # 同时保留 by_form 供新 UI/审计使用。
        import re as _re
        candidates = [(k, v) for k, v in inh.items() if isinstance(v, dict) and v.get("ate")]
        if candidates:
            def _category_rank(item):
                cls = str(item[1].get("classification") or "")
                m = _re.search(r"Acute\s+Tox\.?\s*([1-4])", cls)
                if m:
                    return int(m.group(1))
                m = _re.search(r"(?:类别|Category)\s*([1-4])", cls, _re.I)
                return int(m.group(1)) if m else 99
            form, info = min(candidates, key=lambda kv: (_category_rank(kv), {"gas": 0, "vapor": 1, "dust_mist": 2}.get(kv[0], 9)))
            _add_route("inhalation", info, form=form)
            detail["inhalation"]["by_form"] = {
                k: {"ate": v.get("ate"), "unit": v.get("unit"), "classification": v.get("classification")}
                for k, v in inh.items() if isinstance(v, dict)
            }
    return detail


def eco_detail_from_assessment(assessment: MixtureAssessment) -> Dict[str, Any]:
    eco = assessment.ecotoxicity or {}
    out: Dict[str, Any] = {}
    acute = _hazards_by_key(assessment, "aquatic_acute")
    chronic = _hazards_by_key(assessment, "aquatic_chronic")

    if acute:
        h = acute[0]
        sums = (eco.get("acute") or {}).get("sums") or {}
        out["aquatic_acute"] = {
            "classification": h.hazard_class,
            "sum_cm": sums.get("1", 0.0),
            "acute_1_sum": sums.get("1", 0.0),
            "acute_2_sum": sums.get("2", 0.0),
            "acute_3_sum": sums.get("3", 0.0),
            "summary_text": (
                f"水生环境急性危害（加合法）：{h.hazard_class}；"
                f"类别1贡献 {sums.get('1', 0.0):.2f}%，类别2贡献 {sums.get('2', 0.0):.2f}%，"
                f"类别3贡献 {sums.get('3', 0.0):.2f}%（类别1含 M 因子）。"
            ),
            "basis": h.basis,
        }
    if chronic:
        h = chronic[0]
        sums = (eco.get("chronic") or {}).get("sums") or {}
        out["aquatic_chronic"] = {
            "classification": h.hazard_class,
            "sum_cm": sums.get("1", 0.0),
            "chronic_1_sum": sums.get("1", 0.0),
            "chronic_2_sum": sums.get("2", 0.0),
            "chronic_3_sum": sums.get("3", 0.0),
            "summary_text": (
                f"水生环境慢性危害（加合法）：{h.hazard_class}；"
                f"类别1贡献 {sums.get('1', 0.0):.2f}%，类别2贡献 {sums.get('2', 0.0):.2f}%，"
                f"类别3贡献 {sums.get('3', 0.0):.2f}%（类别1含 M 因子）。"
            ),
            "basis": h.basis,
        }
    if not out:
        sums = (eco.get("chronic") or {}).get("sums") or {}
        if any(sums.values()):
            out["aquatic_chronic"] = {
                "classification": None,
                "sum_cm": sums.get("1", 0.0),
                "chronic_1_sum": sums.get("1", 0.0),
                "chronic_2_sum": sums.get("2", 0.0),
                "chronic_3_sum": sums.get("3", 0.0),
                "summary_text": (
                    "水生环境慢性危害（加合法）：未达分类阈值。"
                    f"类别1贡献 {sums.get('1', 0.0):.2f}%，类别2贡献 {sums.get('2', 0.0):.2f}%，"
                    f"类别3贡献 {sums.get('3', 0.0):.2f}%。"
                ),
                "basis": [],
            }
    if eco.get("components"):
        out["components"] = eco.get("components")
    return out


def label_to_section2(
    assessment: MixtureAssessment,
    ingredients: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, str]:
    label = assessment.label
    classifications = label.classification_texts or [h.hazard_class for h in assessment.hazards]
    category_text = "; ".join(classifications) if classifications else "未分类"
    signal = label.signal_word or "无"
    h_text = label.h_statements or "无"
    p_text = label.p_statements or "无"
    basis_lines = []
    for h in assessment.hazards:
        if h.basis:
            basis_lines.append(f"{h.hazard_class}：{'；'.join(h.basis)}")
    if basis_lines:
        basis_lines.append("分类规则版本：" + assessment.rules_version)
    else:
        basis_lines.append("依据 GB 30000/GB 15258 及现有成分数据；当前数据不足以自动分类。")
    pictograms = ", ".join(label.pictograms) if label.pictograms else "无"
    overview = (
        f"本产品/混合物根据现有数据分类为：{category_text}。"
        if classifications
        else "当前数据不足以完成混合物危险性分类，请补充成分分类、浓度及混合物试验数据。"
    )
    label_elements = (
        f"信号词：{signal}\nGHS 危险性类别：{category_text}\n"
        f"象形图：{pictograms}\n危险性说明：{h_text}\n防范说明：{p_text}"
    )
    return {
        "紧急情况概述": overview,
        "GHS危险性类别": category_text,
        "信号词": signal,
        "标签要素": label_elements,
        "GHS象形图": pictograms,
        "危险性说明": h_text,
        "防范说明": p_text,
        "分类依据说明": "\n".join(basis_lines),
    }


def assessment_to_legacy(assessment: MixtureAssessment) -> Dict[str, Any]:
    groups = _classification_groups(assessment)
    signal_cn = assessment.label.signal_word or ""
    return {
        "classification": groups,
        "signal_word": signal_cn,
        "signal_word_en": _signal_en(signal_cn),
        "h_statements": {"GHS": assessment.label.h_codes},
        "p_statements": {"core": assessment.label.p_codes, "by_hazard": {}},
        "h_codes": assessment.label.h_codes,
        "p_codes": assessment.label.p_codes,
        "mixture_h_codes": assessment.label.h_codes,
        "mixture_p_codes": assessment.label.p_codes,
        "ghs_classification": _classification_list(assessment),
        "ghs_classification_text": "; ".join(assessment.label.classification_texts),
        "ghs_pictogram_codes": assessment.label.pictograms,
        "ghs_pictogram_paths": [],
        "tox_detail": tox_detail_from_assessment(assessment),
        "eco_detail": eco_detail_from_assessment(assessment),
        "oel_rows": assessment.oel_rows,
        "exposure_rows": assessment.exposure_rows,
        "transport_info": assessment.transport,
        "section_mapping": {
            "Section2": {
                "UN_GHS": "Hazard identification",
                "CLP": "Hazards identification",
                "OSHA": "Hazard identification",
                "GB": "危险性概述",
            }
        },
        "warnings": assessment.warnings,
        "unresolved": assessment.unresolved,
        "assessment": assessment,
    }
