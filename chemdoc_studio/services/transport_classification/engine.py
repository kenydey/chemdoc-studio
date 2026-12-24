# -*- coding: utf-8 -*-
"""运输候选生成引擎：把现有规则输出统一成 TransportCandidate。

本模块先覆盖当前可解释的 Class 3/8/6.1、Class 2/4/5 试验候选和
Class 9 环境危害；Class 1/5.2/7 等专家型类别继续输出 not_determinable。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from ..classification.models import MixtureAssessment

from .models import TransportCandidate, TransportClassification
from .rules import (
    class3_candidate,
    class61_candidate,
    class8_candidate,
    component_fp_bp,
    physical_transport_candidate,
)
from .rule_engine import match_rules
from ..adr_criteria import aquatic_mixture_category, class8_mixture_pg
from ..adr_aquatic import (
    aquatic_bridging,
    classify_tested_mixture,
    mixture_from_ingredients,
    more_conservative_category,
)


def _aquatic_ingredients_from_assessment(assessment: MixtureAssessment) -> List[Dict[str, Any]]:
    ingredients: List[Dict[str, Any]] = []
    for comp in assessment.components or []:
        eco = getattr(comp, "eco_data", None) or {}
        h_codes = set(getattr(comp, "h_codes", None) or [])
        acute = eco.get("acute")
        chronic = eco.get("chronic")
        ac = "Acute 1" if str(acute) == "1" else ("Acute 1" if "H400" in h_codes and acute in (None, "") else "")
        cc = ""
        if str(chronic) == "1":
            cc = "Chronic 1"
        elif str(chronic) == "2":
            cc = "Chronic 2"
        elif "H410" in h_codes and chronic in (None, ""):
            cc = "Chronic 1"
        elif "H411" in h_codes and chronic in (None, ""):
            cc = "Chronic 2"
        if not ac and not cc:
            continue
        ingredients.append({
            "concentration": getattr(comp, "mass_percent", 0),
            "acute_category": ac,
            "chronic_category": cc,
            "lc50": eco.get("acute_endpoint_mg_l"),
            "noec": eco.get("chronic_endpoint_mg_l"),
            "m_factor": getattr(comp, "m_factor", None) or eco.get("m_factor"),
            "rapidly_degradable": bool(eco.get("rapidly_degradable", False)),
        })
    return ingredients


def _rule_inputs(
    assessment: MixtureAssessment,
    per_ingredient_data: Optional[Sequence[Dict[str, Any]]] = None,
    mixture_properties: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    props = mixture_properties if isinstance(mixture_properties, dict) else {}
    fp = props.get("flash_point_c", props.get("flash_point"))
    bp = props.get("initial_boiling_point_c", props.get("boiling_point_c", props.get("boiling_point")))
    try:
        fp = float(fp) if fp is not None else None
    except (TypeError, ValueError):
        fp = None
    try:
        bp = float(bp) if bp is not None else None
    except (TypeError, ValueError):
        bp = None
    estimated = False
    if fp is None or bp is None:
        f2, b2 = component_fp_bp(per_ingredient_data)
        if fp is None:
            fp = f2
            estimated = estimated or f2 is not None
        if bp is None:
            bp = b2
            estimated = estimated or b2 is not None
    acute = assessment.acute_toxicity or {}

    def _ate(route: str, form: str = "") -> Optional[float]:
        info = acute.get(route)
        if not isinstance(info, dict):
            return None
        if form:
            sub = info.get(form)
            if isinstance(sub, dict) and sub.get("ate") is not None:
                return sub.get("ate")
        value = info.get("ate")
        return value if isinstance(value, (int, float)) else None

    # 蒸气 LC50 必须为 ppmV；统一引擎可能给出 mg/L，未提供分子量时不能冒充 ppmV。
    vapor_ppmv = None
    raw_vapor_ppmv = props.get("inhalation_vapor_lc50_ppmv", props.get("vapor_lc50_ppmv"))
    if raw_vapor_ppmv not in (None, ""):
        try:
            vapor_ppmv = float(raw_vapor_ppmv)
        except (TypeError, ValueError):
            vapor_ppmv = None
    if vapor_ppmv is None:
        vinfo = (acute.get("inhalation") or {}).get("vapor") if isinstance(acute.get("inhalation"), dict) else None
        if isinstance(vinfo, dict) and vinfo.get("ate") is not None:
            try:
                vval = float(vinfo.get("ate"))
            except (TypeError, ValueError):
                vval = None
            vunit = str(vinfo.get("unit") or "").strip().lower()
            if vval is not None and vunit in ("ppmv", "ppm"):
                vapor_ppmv = vval
            elif vval is not None and vunit == "mg/l":
                try:
                    mw = float(props.get("molecular_weight") or props.get("mw"))
                except (TypeError, ValueError):
                    mw = 0.0
                if mw > 0:
                    # 25℃ 近似：ppm = mg/L × 24450 / 分子量；仅作换算并保留单位来源。
                    vapor_ppmv = vval * 24450.0 / mw
    vapor_ratio = None
    try:
        sat_ppmv = float(props.get("vapor_saturated_concentration_ppmv"))
        if vapor_ppmv is not None and vapor_ppmv > 0:
            vapor_ratio = sat_ppmv / vapor_ppmv
    except (TypeError, ValueError):
        vapor_ratio = None

    skin = next((h for h in assessment.hazards if h.hazard_key == "skin_corr"), None)
    class9_group = props.get("class9_group") or ""
    class9_pg = props.get("class9_pg") or ""
    if props.get("class9_un") or props.get("class9_description"):
        try:
            from src.adr_class9 import pg_for, recommend_group
            rec = recommend_group(
                str(props.get("class9_description") or ""),
                str(props.get("class9_un") or ""),
                bool(props.get("class9_liquid", False)),
            )
            if rec.get("group"):
                class9_group = str(rec.get("group"))
            if not class9_pg:
                class9_pg = str(rec.get("packing_group") or pg_for(
                    str(props.get("class9_un") or ""), class9_group,
                ))
        except Exception:
            pass
    # 有机过氧化物名称查表、Class 8 加权计算、Class 9 加和计算。
    perp = {}
    if props.get("organic_peroxide_name"):
        try:
            from src.adr_organic_peroxides import lookup_organic_peroxide
            hits = lookup_organic_peroxide(str(props.get("organic_peroxide_name")))
            if len(hits) == 1:
                perp = hits[0]
        except Exception:
            perp = {}
    class8_calc = ""
    if isinstance(props.get("corrosive_ingredients"), list):
        class8_calc = class8_mixture_pg(props.get("corrosive_ingredients") or [])
    aquatic_calc = ""
    aquatic_tier = ""
    aquatic_warnings: List[str] = []
    aquatic_methods: Dict[str, str] = {}
    aquatic_acute_sum = props.get("aquatic_acute_sum")
    aquatic_chronic_sum = props.get("aquatic_chronic_sum")
    # 第一层：测试混合物；第二层：架桥；第三层：成分加和。
    tested_calc = ""
    if any(props.get(k) is not None for k in (
        "aquatic_mixture_lc50", "aquatic_mixture_noec", "aquatic_mixture_ecx",
    )):
        tested = classify_tested_mixture(
            lc50=props.get("aquatic_mixture_lc50"),
            noec=props.get("aquatic_mixture_noec"),
            ecx=props.get("aquatic_mixture_ecx"),
            rapidly_degradable=props.get("aquatic_mixture_rapidly_degradable", False),
            bcf=props.get("aquatic_mixture_bcf"),
            log_kow=props.get("aquatic_mixture_log_kow"),
            acute_endpoints=props.get("aquatic_mixture_acute_endpoints"),
            chronic_endpoints=props.get("aquatic_mixture_chronic_endpoints"),
            water_solubility_mg_l=props.get("aquatic_mixture_water_solubility_mg_l"),
        )
        tested_calc = str(tested.get("category") or "")
        if tested_calc:
            aquatic_methods["tested-mixture"] = tested_calc
    if isinstance(props.get("aquatic_bridging"), dict):
        b = props.get("aquatic_bridging") or {}
        bridged = aquatic_bridging(
            str(b.get("method") or ""), str(b.get("tested_category") or ""),
            **{k: v for k, v in b.items() if k not in ("method", "tested_category")},
        )
        if bridged.get("status") == "supported" and bridged.get("category"):
            aquatic_methods["bridging"] = str(bridged.get("category"))
    if not isinstance(props.get("aquatic_ingredients"), list) or not props.get("aquatic_ingredients"):
        auto_ingredients = _aquatic_ingredients_from_assessment(assessment)
    else:
        auto_ingredients = props.get("aquatic_ingredients") or []
    if auto_ingredients:
        mix = mixture_from_ingredients(auto_ingredients)
        if mix.get("category"):
            aquatic_methods[str(mix.get("tier") or "summation")] = str(mix.get("category"))
        aquatic_acute_sum = mix.get("acute1_sum", aquatic_acute_sum)
        aquatic_chronic_sum = mix.get("chronic1_sum", aquatic_chronic_sum)
        aquatic_warnings = list(mix.get("warnings") or [])
    if aquatic_methods:
        aquatic_calc = more_conservative_category(*aquatic_methods.values())
        aquatic_tier = "+".join(k for k, v in aquatic_methods.items() if v == aquatic_calc)
    if aquatic_calc and not class9_group:
        liquid_flag = props.get("class9_liquid")
        if liquid_flag is None:
            states = [str(getattr(c, "physical_state", "") or "").lower()
                      for c in (assessment.components or [])]
            if any("liquid" in x or "液" in x for x in states):
                liquid_flag = True
            elif any("solid" in x or "固" in x for x in states):
                liquid_flag = False
        if liquid_flag is True:
            class9_group = "M6"
        elif liquid_flag is False:
            class9_group = "M7"
        else:
            aquatic_warnings.append("水生环境危害但无法确定液体/固体，不能自动选择 M6/M7")
    # 加和和 0 不是“存在水生危害证据”；None 才能让规则引擎的 exists 为假。
    for _sum_name, _sum_val in (("acute", aquatic_acute_sum), ("chronic", aquatic_chronic_sum)):
        try:
            if _sum_val is not None and float(_sum_val) <= 0:
                if _sum_name == "acute":
                    aquatic_acute_sum = None
                else:
                    aquatic_chronic_sum = None
        except (TypeError, ValueError):
            pass
    if (aquatic_acute_sum is not None or aquatic_chronic_sum is not None) and not aquatic_calc:
        aquatic_calc = aquatic_mixture_category(
            aquatic_acute_sum, aquatic_chronic_sum,
            props.get("aquatic_chronic2_sum"), props.get("aquatic_m_factor", 1.0),
        )
    inputs = {
        "flash_point_c": fp,
        "initial_boiling_point_c": bp,
        "flash_point_estimated": estimated,
        "oral_ld50_mg_kg": _ate("oral"),
        "dermal_ld50_mg_kg": _ate("dermal"),
        "inhalation_dust_mist_lc50_mg_l": _ate("inhalation", "dust_mist"),
        "inhalation_vapor_lc50_ppmv": vapor_ppmv,
        "skin_corr_category": str(skin.category or "").upper() if skin else "",
        "flammable_solid_category": props.get("flammable_solid_category"),
        "self_heating_category": props.get("self_heating_category"),
        "water_reactive_category": props.get("water_reactive_category"),
        "oxidizing_category": props.get("oxidizing_category"),
        "oxidizing_form": props.get("oxidizing_form"),
        "aerosol_category": props.get("aerosol_category"),
        "aerosol_group": props.get("aerosol_group"),
        "gas_group": props.get("gas_group"),
        "pyrophoric": bool(props.get("pyrophoric_liquid") or props.get("pyrophoric_solid")),
        "burning_time_s": props.get("burning_time_s"),
        "flame_passes_wetted_zone": props.get("flame_passes_wetted_zone"),
        "wetted_zone_stops_flame_min": props.get("wetted_zone_stops_flame_min"),
        "metal_powder_spread_time_min": props.get("metal_powder_spread_time_min"),
        "friction_ignition": props.get("friction_ignition"),
        "self_heating_2_5cm": props.get("self_heating_2_5cm"),
        "self_heating_10cm": props.get("self_heating_10cm"),
        "self_heating_450l_ignition_c": props.get("self_heating_450l_ignition_c"),
        "water_reactive_gas_rate_l_kg_min": props.get("water_reactive_gas_rate_l_kg_min"),
        "water_reactive_gas_rate_l_kg_h": props.get("water_reactive_gas_rate_l_kg_h"),
        "oxidizing_solid_test_pg": props.get("oxidizing_solid_test_pg"),
        "oxidizing_liquid_test_pg": props.get("oxidizing_liquid_test_pg"),
        "organic_peroxide_type": props.get("organic_peroxide_type") or perp.get("type"),
        "organic_peroxide_category": props.get("organic_peroxide_category"),
        "organic_peroxide_name": props.get("organic_peroxide_name"),
        "organic_peroxide_un": perp.get("un") or props.get("organic_peroxide_un"),
        "sadt_c": props.get("sadt_c"),
        "infectious_category": props.get("infectious_category"),
        "infectious_host": props.get("infectious_host"),
        "infectious_medical_waste": props.get("infectious_medical_waste"),
        "radionuclide": props.get("radionuclide"),
        "radionuclide_activity": props.get("radionuclide_activity"),
        "transport_index": props.get("transport_index"),
        "corrosive_ingredients_pct": props.get("corrosive_ingredients_pct"),
        "class8_mixture_pg": class8_calc or props.get("class8_mixture_pg"),
        "aquatic_acute_sum": aquatic_acute_sum,
        "aquatic_chronic_sum": aquatic_chronic_sum,
        "aquatic_mixture_category": aquatic_calc or props.get("aquatic_mixture_category"),
        "aquatic_mixture_tier": aquatic_tier,
        "aquatic_mixture_warnings": aquatic_warnings,
        "aquatic_mixture_methods": aquatic_methods,
        "vapor_saturated_concentration_ppmv": props.get("vapor_saturated_concentration_ppmv"),
        "vapor_ratio": vapor_ratio,
        "explosive_test_series": props.get("explosive_test_series"),
        "class9_group": class9_group,
        "class9_pg": class9_pg,
        "class9_description": props.get("class9_description"),
        "battery_chemistry": props.get("battery_chemistry"),
        "battery_configuration": props.get("battery_configuration"),
        "battery_38_3_passed": props.get("battery_38_3_passed"),
        "is_gmo": props.get("is_gmo"),
        "explosive_classification_code": props.get("explosive_classification_code"),
        "explosive_division": props.get("explosive_division"),
        "aquatic_acute": any(h.hazard_key == "aquatic_acute" for h in assessment.hazards),
        "aquatic_chronic": any(h.hazard_key == "aquatic_chronic" for h in assessment.hazards),
    }
    return inputs


def classify_transport(
    assessment: MixtureAssessment,
    per_ingredient_data: Optional[Sequence[Dict[str, Any]]] = None,
    mixture_properties: Optional[Dict[str, Any]] = None,
) -> TransportClassification:
    pg3, fp, bp, fp_estimated = class3_candidate(assessment, per_ingredient_data, mixture_properties)
    pg8, pg8_estimated = class8_candidate(assessment)
    pg61, routes61 = class61_candidate(assessment, mixture_properties)
    environmental = bool(
        [h for h in assessment.hazards if h.hazard_key in ("aquatic_acute", "aquatic_chronic")]
    )
    physical = physical_transport_candidate(assessment, mixture_properties)

    rule_inputs = _rule_inputs(assessment, per_ingredient_data, mixture_properties)
    candidates: List[TransportCandidate] = []
    for match in match_rules(rule_inputs):
        candidates.append(TransportCandidate(
            hazard_class=str(match.get("hazard_class") or ""),
            pg=str(match.get("pg") or ""),
            un=str(match.get("un") or ""),
            psn=str(match.get("psn") or ""),
            status=str(match.get("status") or "provisional"),
            basis=str(match.get("basis") or ""),
            assumptions=list(match.get("assumptions") or []),
            rule_id=str(match.get("rule_id") or ""),
            source=str(match.get("source") or ""),
            inputs=dict(match.get("inputs") or {}),
        ))

    return TransportClassification(
        class3=(pg3, fp, bp, fp_estimated),
        class8=(pg8, pg8_estimated),
        class61=(pg61, routes61),
        physical=physical,
        environmental=environmental,
        candidates=candidates,
    )


__all__ = ["classify_transport"]
