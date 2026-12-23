# -*- coding: utf-8 -*-
"""混合物分类核心引擎。

本模块是第 2/11/12 部分、GHS 标签、自动填写和后续运输模块的共同输入。
它优先使用混合物实测数据，其次使用成分分类/浓度加和与阈值法；缺少
必要数据时返回明确警告，不自动等权、不把“未分类”当成“无危害”。
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .models import ComponentProfile, HazardResult, MixtureAssessment
from .rules import (
    ACUTE_THRESHOLDS,
    H_FALLBACK_ZH,
    H_TO_ACUTE_FALLBACK,
    acute_category_from_ate,
    acute_h_from_category,
    classification_entries_from_component,
    extract_h_codes,
    hazard_label_meta,
    label_h_codes,
    merge_signal_words,
    normalize_h_code,
    p_codes_for_h,
    split_classification_text,
)

# ---------------------------------------------------------------------------
# 基础解析
# ---------------------------------------------------------------------------
_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
_UNIT_RE = re.compile(r"(mg\s*/\s*(?:kg|L)|mg\s*kg[-_]?1|mg\s*L[-_]?1|ppmV|ppm|g\s*/\s*kg|g\s*/\s*L)", re.I)


def _parse_percent(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    s = str(value).strip().replace("%", "").replace("％", "")
    if not s:
        return None
    m = _NUM_RE.search(s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _parse_number_unit(value: Any, default_unit: str) -> Tuple[Optional[float], str]:
    """解析 LD50/LC50；保留原单位，无法识别的单位返回原值+空单位。"""
    if value is None:
        return None, default_unit
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value), default_unit
    s = str(value).strip()
    if not s:
        return None, default_unit
    m = _NUM_RE.search(s.replace(",", ""))
    if not m:
        return None, default_unit
    try:
        num = float(m.group(0))
    except ValueError:
        return None, default_unit
    um = _UNIT_RE.search(s)
    unit = um.group(0).lower().replace(" ", "") if um else default_unit
    unit = unit.replace("mg/kg", "mg/kg").replace("mgkg-1", "mg/kg").replace("mgkg_1", "mg/kg")
    unit = unit.replace("mg/l", "mg/L").replace("mgl-1", "mg/L").replace("mgl_1", "mg/L")
    if unit in ("g/kg", "g/ kg"):
        num *= 1000.0
        unit = "mg/kg"
    if unit in ("g/l", "g/ l"):
        num *= 1000.0
        unit = "mg/L"
    if unit == "ppm":
        unit = "ppm"
    return num, unit


def _normalize_state(value: Any) -> str:
    s = str(value or "").strip().lower()
    if s in ("gas", "气体"):
        return "gas"
    if s in ("liquid", "液体"):
        return "liquid"
    if s in ("solid", "固体"):
        return "solid"
    if s in ("aerosol", "气溶胶"):
        return "aerosol"
    if s in ("vapor", "vapour", "蒸气", "蒸汽"):
        return "vapor"
    if s in ("dust_mist", "dust", "mist", "粉尘", "烟雾"):
        return "dust_mist"
    return ""


def _inhalation_form_for_state(state: str) -> str:
    if state == "gas":
        return "gas"
    if state == "liquid":
        return "vapor"
    if state in ("solid", "aerosol", "dust_mist"):
        return "dust_mist"
    return ""


def _split_section2_categories(text: Any) -> List[str]:
    return split_classification_text(text)


def _raw_value(raw: Dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in raw and raw.get(key) not in (None, ""):
            return raw.get(key)
    return None


def _parse_acute_endpoints(raw: Dict[str, Any], state: str, warnings: List[str]) -> List[Dict[str, Any]]:
    """从 raw 中提取实测急性毒性值，不伪造具体动物/物种。"""
    out: List[Dict[str, Any]] = []
    specs = [
        ("oral", ("ld50_oral", "ld50_oral_mgkg"), "mg/kg"),
        ("dermal", ("ld50_dermal", "ld50_dermal_mgkg"), "mg/kg"),
        ("inhalation", ("lc50_inhalation", "lc50_inhalation_mg_l"), "mg/L"),
    ]
    for route, keys, default_unit in specs:
        value = _raw_value(raw, *keys)
        if value is None:
            continue
        num, unit = _parse_number_unit(value, default_unit)
        if num is None:
            continue
        form = ""
        if route == "inhalation":
            text = str(value)
            lower = text.lower()
            if "vapor" in lower or "蒸气" in text:
                form = "vapor"
            elif "dust" in lower or "mist" in lower or "粉尘" in text or "烟雾" in text:
                form = "dust_mist"
            elif "gas" in lower or "气体" in text:
                form = "gas"
            if not form:
                form = _inhalation_form_for_state(state)
            if not form:
                warnings.append("吸入 LC50 存在但无法确定气体/蒸气/粉尘形态，未用于分类")
                continue
            # 气体按体积分数 ppmV 表达；蒸气和粉尘/烟雾的 GHS 阈值是 mg/L。
            # 没有分子量/温度信息时，ppm 不能可靠换算为 mg/L，不能直接混用。
            if form == "gas":
                if unit in ("ppm", "ppmv"):
                    unit = "ppmV"
                else:
                    warnings.append(
                        f"气体吸入 LC50 单位 {unit} 不是 ppmV；需先按分子量/温度换算为 ppmV，未用于分类"
                    )
                    continue
            else:
                if unit in ("ppm", "ppmv"):
                    warnings.append(
                        f"吸入 LC50 单位 {unit} 为体积分数；{form} 形态需要 mg/L，未换算前不用于分类"
                    )
                    continue
                if unit != "mg/L":
                    warnings.append(f"吸入 LC50 单位 {unit} 不是 mg/L，未用于分类")
                    continue
            # 暴露时间：仅接受 4h 或未注明；其它时长需要按标准换算。
            duration = None
            dm = re.search(r"(\d+(?:\.\d+)?)\s*h", str(value), re.I)
            if dm:
                try:
                    duration = float(dm.group(1))
                except ValueError:
                    duration = None
            if duration is not None and abs(duration - 4.0) > 1e-6:
                warnings.append(f"吸入 LC50 标注 {duration:g}h，未按 4h 换算，未用于分类")
                continue
            out.append({
                "route": "inhalation", "value": num, "unit": unit,
                "form": form, "duration_h": duration,
                "source": "raw.lc50_inhalation", "estimated": False,
            })
        else:
            if unit != "mg/kg":
                warnings.append(f"{route} LD50 单位 {unit} 不是 mg/kg，未用于分类")
                continue
            out.append({
                "route": route, "value": num, "unit": "mg/kg",
                "form": "", "duration_h": None,
                "source": f"raw.{keys[0]}", "estimated": False,
            })
    return out


def _component_from_dict(
    index: int,
    ing: Dict[str, Any],
    per_data: Optional[Dict[str, Any]],
    warnings: List[str],
) -> ComponentProfile:
    ing = ing or {}
    pid = per_data or {}
    raw = pid.get("raw") or ing.get("raw") or {}
    sec2 = pid.get("section2") or ing.get("section2") or {}
    if not isinstance(raw, dict):
        raw = {}
    if not isinstance(sec2, dict):
        sec2 = {}

    name_cn = str(ing.get("chinese_name") or ing.get("name_cn") or raw.get("name_cn") or "").strip()
    name_en = str(ing.get("english_name") or ing.get("name_en") or raw.get("name_en") or "").strip()
    cas = str(ing.get("cas_number") or ing.get("cas") or raw.get("cas_number") or raw.get("cas") or "").strip()
    mp = _parse_percent(ing.get("mass_percent"))
    if mp is None:
        mp = _parse_percent(ing.get("concentration"))
    if mp is None:
        mp = _parse_percent(ing.get("percent"))
    if mp is None:
        warnings.append(f"成分 {name_cn or name_en or cas or index} 缺少质量百分比")
    if mp is not None and (mp < 0 or mp > 100):
        warnings.append(f"成分 {name_cn or name_en or cas} 质量百分比超出 0–100：{mp}")
        mp = None

    state = _normalize_state(
        raw.get("physical_state") or raw.get("state") or ing.get("physical_state")
    )

    # 分类来源：raw 列表 + section2 文本；去重后交给解析器。
    classifications: List[str] = []
    raw_classes = raw.get("ghs_classification_list") or raw.get("ghs_classification") or []
    if isinstance(raw_classes, dict):
        raw_classes = [k for k, v in raw_classes.items() if v]
    if isinstance(raw_classes, str):
        raw_classes = _split_section2_categories(raw_classes)
    for c in raw_classes or []:
        if c and str(c).strip():
            classifications.append(str(c).strip())
    classifications.extend(_split_section2_categories(sec2.get("GHS危险性类别") or sec2.get("GHS分类")))

    h_codes: List[str] = []
    h_codes.extend(extract_h_codes(raw.get("h_codes") or raw.get("h_statements") or []))
    for key in ("H代码", "危险性说明"):
        h_codes.extend(extract_h_codes(sec2.get(key) or ""))
    if not h_codes and sec2:
        h_codes.extend(extract_h_codes(" ".join(str(v) for v in sec2.values() if isinstance(v, str))))
    h_codes = list(dict.fromkeys(h_codes))

    entries, parse_warnings = classification_entries_from_component(classifications, h_codes)
    warnings.extend(parse_warnings)
    for e in entries:
        if e.get("hazard_key") == "acute" and not e.get("route"):
            warnings.append(
                f"成分 {name_cn or name_en or cas or index} 的急性毒性分类未注明途径，"
                "且没有 H 代码可补全；未用于自动分类"
            )

    endpoints = _parse_acute_endpoints(raw, state, warnings)

    eco: Dict[str, Any] = {}
    for key, target in (("aquatic_acute", "acute"), ("aquatic_chronic", "chronic")):
        for e in entries:
            if e.get("hazard_key") == key:
                try:
                    eco[target] = int(str(e.get("category") or "").strip())
                except ValueError:
                    pass
                break
    m_factor = None
    for key in ("m_factor", "aquatic_m_factor", "M_factor"):
        if raw.get(key) not in (None, ""):
            val = _parse_percent(raw.get(key))
            if val is not None and val > 0:
                m_factor = val
                break
    if m_factor is None:
        for key in ("m_factor", "aquatic_m_factor"):
            if ing.get(key) not in (None, ""):
                val = _parse_percent(ing.get(key))
                if val is not None and val > 0:
                    m_factor = val
                    break
    eco["m_factor"] = m_factor
    eco["source"] = "raw/classification"
    if m_factor is not None:
        eco["m_factor_source"] = "raw"

    # 实测生态终点：可来自 raw，并作为分类来源缺失时的辅助依据。
    def _eco_endpoint(keys: Tuple[str, ...]) -> Optional[Tuple[float, str]]:
        for key in keys:
            if raw.get(key) in (None, ""):
                continue
            num, unit = _parse_number_unit(raw.get(key), "mg/L")
            if num is not None and unit == "mg/L":
                return num, f"raw.{key}"
        return None

    acute_endpoint = _eco_endpoint((
        "ec50_acute_mg_l", "ec50_acute", "acute_ec50", "ec50",
        "lc50_fish_96h", "ec50_daphnia_48h", "ec50_algae_72h",
    ))
    chronic_endpoint = _eco_endpoint((
        "noec_chronic_mg_l", "noec_chronic", "chronic_noec", "noec",
    ))
    if acute_endpoint:
        value, source = acute_endpoint
        eco["acute_endpoint_mg_l"] = value
        eco["acute_endpoint_source"] = source
        if "acute" not in eco:
            cat = "1" if value <= 1 else "2" if value <= 10 else "3" if value <= 100 else ""
            if cat:
                eco["acute"] = int(cat)
                eco["endpoint_derived"] = True
    if chronic_endpoint:
        value, source = chronic_endpoint
        eco["chronic_endpoint_mg_l"] = value
        eco["chronic_endpoint_source"] = source
        if "chronic" not in eco:
            cat = "1" if value <= 0.1 else "2" if value <= 1 else "3" if value <= 10 else "4" if value <= 100 else ""
            if cat:
                eco["chronic"] = int(cat)
                eco["endpoint_derived"] = True
    for key, out_key in (("log_kow", "log_kow"), ("logKow", "log_kow"), ("bcf", "bcf")):
        if raw.get(key) not in (None, ""):
            try:
                eco[out_key] = float(str(raw.get(key)).replace(",", "").strip())
            except (TypeError, ValueError):
                pass
    if eco.get("endpoint_derived"):
        warnings.append(
            f"成分 {name_cn or name_en or cas} 的水生环境类别由实测终点推导，需与 GHS 分类来源核对"
        )

    return ComponentProfile(
        index=index,
        chinese_name=name_cn,
        english_name=name_en,
        cas=cas,
        mass_percent=mp,
        physical_state=state,
        classifications=classifications,
        class_entries=entries,
        h_codes=h_codes,
        acute_endpoints=endpoints,
        eco_data=eco,
        m_factor=m_factor,
        warnings=[],
    )


# ---------------------------------------------------------------------------
# 危险判定
# ---------------------------------------------------------------------------
def _hazard_result(
    hazard_key: str,
    classification: str,
    category: str,
    h_codes: Sequence[str],
    basis: Sequence[str],
    contributions: Sequence[Dict[str, Any]],
    *,
    route: str = "",
    form: str = "",
    confidence: str = "derived",
    notes: Sequence[str] = (),
) -> HazardResult:
    meta = {"hazard_key": hazard_key, "category": category, "route": route, "form": form}
    signal, pictograms = hazard_label_meta(meta)
    h_clean = [c for c in dict.fromkeys(normalize_h_code(x) for x in h_codes if x)]
    return HazardResult(
        hazard_key=hazard_key,
        hazard_class=classification,
        category=category,
        route=route,
        form=form,
        h_codes=h_clean,
        signal_word=signal,
        pictograms=pictograms,
        p_codes=p_codes_for_h(h_clean),
        basis=list(basis),
        contributions=list(contributions),
        confidence=confidence,
        notes=list(notes),
    )


def _component_acute_entry(c: ComponentProfile, route: str, form: str = "") -> Optional[Dict[str, Any]]:
    for e in c.class_entries:
        if e.get("hazard_key") != "acute":
            continue
        # 急性毒性必须按途径分类；源数据没有途径且 H 代码也没能补全时，
        # 不在三个途径上同时猜测。
        if not e.get("route") or e.get("route") != route:
            continue
        if route == "inhalation":
            e_form = e.get("form") or ""
            if e_form:
                if form and e_form != form:
                    continue
            elif form:
                # 源分类只写“吸入”未写形态时，只能用成分物态推断；物态未知
                # 则不能把同一类别同时算作气体/蒸气/粉尘。
                if _inhalation_form_for_state(c.physical_state) != form:
                    continue
        elif form and e.get("form") and e.get("form") != form:
            continue
        if e.get("category"):
            return e
    return None


def _actual_endpoint(c: ComponentProfile, route: str, form: str = "") -> Optional[Dict[str, Any]]:
    for ep in c.acute_endpoints:
        if ep.get("route") != route:
            continue
        if route == "inhalation" and form and ep.get("form") != form:
            continue
        return ep
    return None


def _category_ate(route: str, form: str, category: str) -> Optional[float]:
    table_key = form if route == "inhalation" else route
    thresholds, _ = ACUTE_THRESHOLDS.get(table_key, ([], ""))
    try:
        idx = int(str(category).upper()[0]) - 1
    except Exception:
        return None
    if 0 <= idx < len(thresholds):
        return thresholds[idx]
    return None


def _mixture_acute_endpoints(
    mixture_properties: Optional[Dict[str, Any]],
    warnings: List[str],
) -> List[Dict[str, Any]]:
    """读取混合物实测急性毒性端点；存在时优先于成分加和。"""
    props = mixture_properties if isinstance(mixture_properties, dict) else {}
    raw: Dict[str, Any] = {}
    if props.get("mixture_ld50_oral") not in (None, ""):
        raw["ld50_oral"] = props.get("mixture_ld50_oral")
    if props.get("mixture_ld50_dermal") not in (None, ""):
        raw["ld50_dermal"] = props.get("mixture_ld50_dermal")
    if props.get("mixture_lc50_inhalation") not in (None, ""):
        val = str(props.get("mixture_lc50_inhalation"))
        form = str(props.get("mixture_inhalation_form") or "").strip().lower()
        if form and not any(k in val.lower() for k in ("gas", "vapor", "dust", "mist", "气体", "蒸气", "粉尘", "烟雾")):
            val += f" {form}"
        raw["lc50_inhalation"] = val
    if not raw:
        return []
    state = str(props.get("mixture_physical_state") or "").strip().lower()
    return _parse_acute_endpoints(raw, state, warnings)


def _assess_acute(
    components: List[ComponentProfile],
    warnings: List[str],
    mixture_properties: Optional[Dict[str, Any]] = None,
) -> Tuple[List[HazardResult], Dict[str, Any]]:
    results: List[HazardResult] = []
    detail: Dict[str, Any] = {
        "oral": None,
        "dermal": None,
        "inhalation": {"gas": None, "vapor": None, "dust_mist": None},
    }

    mixture_endpoints = _mixture_acute_endpoints(mixture_properties, warnings)

    def _evaluate(route: str, form: str = "") -> None:
        # 混合物实测终点优先；有实测值时不再用成分加和覆盖。
        mix_ep = None
        for ep in mixture_endpoints:
            if ep.get("route") != route:
                continue
            if route == "inhalation" and ep.get("form") != form:
                continue
            mix_ep = ep
            break
        if mix_ep is not None:
            ate = float(mix_ep.get("value") or 0)
            category = acute_category_from_ate(ate, route, form)
            h = acute_h_from_category(route, category) if category else ""
            if category and h:
                route_label = {"oral": "经口", "dermal": "经皮", "inhalation": "吸入"}[route]
                if route == "inhalation":
                    route_label += f"（{ {'gas':'气体','vapor':'蒸气','dust_mist':'粉尘/烟雾'}.get(form, form) }）"
                unit = mix_ep.get("unit") or ("mg/L" if route == "inhalation" else "mg/kg")
                results.append(_hazard_result(
                    "acute", f"Acute Tox. {category}", category, [h],
                    [f"混合物实测 {route_label} 终点 {ate:g} {unit} → Acute Tox. {category}"],
                    [{"mixture_test": True, "ate": ate, "unit": unit, "source": mix_ep.get("source") or "mixture_test"}],
                    route=route, form=form, confidence="observed",
                    notes=["分类依据为混合物实测终点，不使用成分加和"],
                ))
                info = {
                    "ate": ate,
                    "unit": unit,
                    "classification": f"Acute Tox. {category}",
                    "category": category,
                    "h_code": h,
                    "route": route,
                    "form": form,
                    "mixture_test": True,
                    "contributions": [{"source": mix_ep.get("source") or "mixture_test"}],
                }
                if route == "inhalation":
                    detail["inhalation"][form] = info
                else:
                    detail[route] = info
            else:
                warnings.append(f"混合物实测 {route}/{form or ''} 终点未落入 ATE 1–4 阈值，未用于分类")
            return
        sum_ci_atei = 0.0
        contributions: List[Dict[str, Any]] = []
        unit = "mg/kg"
        if route == "inhalation":
            _, unit = ACUTE_THRESHOLDS.get(form, ([], "mg/L"))
        for c in components:
            if c.mass_percent is None or c.mass_percent <= 0:
                continue
            # 1) 实测值优先；2) 否则使用源分类类别的转换 ATE；3) 都没有则跳过。
            actual = _actual_endpoint(c, route, form)
            cat_entry = _component_acute_entry(c, route, form)
            if actual and actual.get("value") is not None:
                ate = float(actual["value"])
                source = actual.get("source") or "actual"
                category = acute_category_from_ate(ate, route, form)
                unit = actual.get("unit") or unit
            elif cat_entry and cat_entry.get("category"):
                ate = _category_ate(route, form, str(cat_entry.get("category")))
                source = "converted_ate"
                category = str(cat_entry.get("category"))
                if not ate:
                    warnings.append(
                        f"成分 {c.chinese_name or c.cas} 的 {route}/{form or ''} 分类缺少可用 ATE"
                    )
                    continue
            else:
                continue
            if not ate or ate <= 0:
                continue
            if category is None:
                # 有实测值但超出目录覆盖范围（例如类别 5）；不生成类别 1-4 结论。
                continue
            sum_ci_atei += c.mass_percent / ate
            contributions.append({
                "component": c.chinese_name or c.english_name or c.cas,
                "cas": c.cas,
                "mass_percent": c.mass_percent,
                "ate": ate,
                "unit": unit,
                "category": category,
                "source": source,
            })

        if sum_ci_atei <= 0:
            return
        ate_mix = 100.0 / sum_ci_atei
        category = acute_category_from_ate(ate_mix, route, form)
        if not category:
            return
        h = acute_h_from_category(route, category)
        if not h:
            return
        route_label = {"oral": "经口", "dermal": "经皮", "inhalation": "吸入"}[route]
        if route == "inhalation":
            route_label += f"（{ {'gas':'气体','vapor':'蒸气','dust_mist':'粉尘/烟雾'}.get(form, form) }）"
        basis = [
            f"GB 30000.18：100/ATE_mix = Σ(Ci/ATEi) = {sum_ci_atei:.4f} → ATE_mix={ate_mix:.4f} {unit}",
            f"分类：Acute Tox. {category}（{route_label}）",
        ]
        results.append(_hazard_result(
            "acute", f"Acute Tox. {category}", category, [h], basis, contributions,
            route=route, form=form, confidence="derived",
        ))
        info = {
            "ate": ate_mix,
            "unit": unit,
            "classification": f"Acute Tox. {category}",
            "category": category,
            "h_code": h,
            "route": route,
            "form": form,
            "contributions": contributions,
        }
        if route == "inhalation":
            detail["inhalation"][form] = info
        else:
            detail[route] = info

    _evaluate("oral")
    _evaluate("dermal")
    for form in ("gas", "vapor", "dust_mist"):
        _evaluate("inhalation", form)
    return results, detail


def _assess_skin_eye(
    components: List[ComponentProfile],
    mixture_properties: Optional[Dict[str, Any]] = None,
) -> List[HazardResult]:
    props = mixture_properties if isinstance(mixture_properties, dict) else {}
    skin_corr = 0.0
    skin_irrit = 0.0
    eye_dam = 0.0
    eye_irrit = 0.0
    corr_cats: List[str] = []
    for c in components:
        if c.mass_percent is None or c.mass_percent <= 0:
            continue
        for e in c.class_entries:
            if e.get("hazard_key") == "skin_corr":
                skin_corr += c.mass_percent
                corr_cats.append(str(e.get("category") or "").upper())
            elif e.get("hazard_key") == "skin_irrit":
                skin_irrit += c.mass_percent
            elif e.get("hazard_key") == "eye_dam":
                eye_dam += c.mass_percent
            elif e.get("hazard_key") == "eye_irrit":
                eye_irrit += c.mass_percent

    out: List[HazardResult] = []
    if skin_corr >= 5.0:
        sub = "1A" if "1A" in corr_cats else "1B" if "1B" in corr_cats else "1C" if "1C" in corr_cats else "1"
        out.append(_hazard_result(
            "skin_corr", f"Skin Corr. {sub}", sub, ["H314"],
            [f"GB 30000.19：皮肤腐蚀类别1合计 {skin_corr:.2f}% ≥ 5%"],
            [{"skin_corr_percent": skin_corr, "skin_irrit_percent": skin_irrit}],
        ))
    elif skin_corr >= 1.0 or (10.0 * skin_corr + skin_irrit) >= 10.0:
        out.append(_hazard_result(
            "skin_irrit", "Skin Irrit. 2", "2", ["H315"],
            [f"GB 30000.19：皮肤腐蚀合计 {skin_corr:.2f}% / 皮肤刺激合计 {skin_irrit:.2f}% 达到皮肤刺激类别2"],
            [{"skin_corr_percent": skin_corr, "skin_irrit_percent": skin_irrit}],
        ))

    eye_source = skin_corr + eye_dam
    if eye_source >= 3.0:
        out.append(_hazard_result(
            "eye_dam", "Eye Dam. 1", "1", ["H318"],
            [f"GB 30000.20：皮肤腐蚀+眼损伤类别1合计 {eye_source:.2f}% ≥ 3%"],
            [{"skin_corr_percent": skin_corr, "eye_dam_percent": eye_dam}],
        ))
    elif (10.0 * eye_source + eye_irrit) >= 10.0:
        out.append(_hazard_result(
            "eye_irrit", "Eye Irrit. 2", "2", ["H319"],
            [f"GB 30000.20：10×(皮肤腐蚀+眼损伤) + 眼刺激 = {10.0 * eye_source + eye_irrit:.2f}% ≥ 10%"],
            [{"skin_corr_percent": skin_corr, "eye_dam_percent": eye_dam, "eye_irrit_percent": eye_irrit}],
        ))
    # 混合物皮肤/眼试验数据优先于成分加和结果：按终点组覆盖。
    raw_direct = {
        "skin_corr": (str(props.get("mixture_skin_corr_category") or "").strip().upper(), "Skin Corr.", "H314"),
        "skin_irrit": (str(props.get("mixture_skin_irrit_category") or "").strip().upper(), "Skin Irrit.", "H315"),
        "eye_dam": (str(props.get("mixture_eye_dam_category") or "").strip().upper(), "Eye Dam.", "H318"),
        "eye_irrit": (str(props.get("mixture_eye_irrit_category") or "").strip().upper(), "Eye Irrit.", "H319"),
    }
    valid_cats = {
        "skin_corr": ("1", "1A", "1B", "1C"),
        "skin_irrit": ("2",),
        "eye_dam": ("1",),
        "eye_irrit": ("2",),
    }
    valid_skin = any(raw_direct[k][0] in valid_cats[k] for k in ("skin_corr", "skin_irrit"))
    valid_eye = any(raw_direct[k][0] in valid_cats[k] for k in ("eye_dam", "eye_irrit"))
    direct = {
        k: v for k, v in raw_direct.items()
        if v[0] and v[0] in valid_cats[k]
    }
    if valid_skin:
        out = [x for x in out if x.hazard_key not in ("skin_corr", "skin_irrit")]
        if "skin_corr" in direct and not valid_eye:
            # 只有实测皮肤腐蚀且未提供眼试验时，才派生严重眼损伤。
            direct["eye_dam"] = ("1", "Eye Dam.", "H318")
        elif not valid_eye:
            # 实测仅为刺激时，清除原先由皮肤腐蚀加和派生的眼损伤结论。
            out = [x for x in out if x.hazard_key not in ("eye_dam", "eye_irrit")]
    if valid_eye:
        out = [x for x in out if x.hazard_key not in ("eye_dam", "eye_irrit")]
    for key, (cat, prefix, h) in direct.items():
        if key == "eye_dam" and not valid_eye and not valid_skin:
            continue
        out.append(_hazard_result(
            key, f"{prefix} {cat}", cat, [h],
            [f"混合物实测/试验判定：{prefix} {cat}"],
            [{"mixture_test": True, "category": cat}],
            confidence="observed",
        ))
    return out


def _has_entry(c: ComponentProfile, key: str, categories: Optional[Iterable[str]] = None) -> Optional[Dict[str, Any]]:
    cats = {str(x).upper() for x in categories} if categories else None
    for e in c.class_entries:
        if e.get("hazard_key") != key:
            continue
        if cats is not None and str(e.get("category") or "").upper() not in cats:
            continue
        return e
    return None


def _assess_cmr(
    components: List[ComponentProfile],
    mixture_properties: Optional[Dict[str, Any]] = None,
) -> List[HazardResult]:
    props = mixture_properties if isinstance(mixture_properties, dict) else {}
    out: List[HazardResult] = []
    specs = [
        ("carc", "Carc.", "H350", "H351", 0.1, 1.0),
        ("muta", "Muta.", "H340", "H341", 0.1, 1.0),
        # 生殖毒性类别2的混合物临界值为0.1%（GB 30000.24 / GHS 3.7）。
        ("repr", "Repr.", "H360", "H361", 0.1, 0.1),
    ]
    for key, prefix, h1, h2, cut1, cut2 in specs:
        cat1 = 0.0
        cat2 = 0.0
        cat1_cats: List[str] = []
        cat1_h: List[str] = []
        cat2_h: List[str] = []
        for c in components:
            if c.mass_percent is None or c.mass_percent <= 0:
                continue
            for e in c.class_entries:
                if e.get("hazard_key") != key:
                    continue
                cat = str(e.get("category") or "").upper()
                if cat.startswith("1"):
                    cat1 += c.mass_percent
                    if cat in ("1A", "1B"):
                        cat1_cats.append(cat)
                    cat1_h.extend(e.get("h_codes") or [])
                elif cat.startswith("2"):
                    cat2 += c.mass_percent
                    cat2_h.extend(e.get("h_codes") or [])
        if cat1 >= cut1:
            sub = "1A" if "1A" in cat1_cats else "1B" if "1B" in cat1_cats else "1"
            h = list(dict.fromkeys(cat1_h or [h1]))
            out.append(_hazard_result(
                key, f"{prefix} {sub}", sub, h,
                [f"GB 30000：{prefix}类别1组分合计 {cat1:.2f}% ≥ {cut1}%"],
                [{"class_1_percent": cat1, "class_2_percent": cat2}],
            ))
        elif cat2 >= cut2:
            h = list(dict.fromkeys(cat2_h or [h2]))
            out.append(_hazard_result(
                key, f"{prefix} 2", "2", h,
                [f"GB 30000：{prefix}类别2组分合计 {cat2:.2f}% ≥ {cut2}%"],
                [{"class_1_percent": cat1, "class_2_percent": cat2}],
            ))
    direct_specs = (
        ("carc", "mixture_carc_category", "Carc.", {"1A": "H350", "1B": "H350", "2": "H351"}),
        ("muta", "mixture_muta_category", "Muta.", {"1A": "H340", "1B": "H340", "2": "H341"}),
        ("repr", "mixture_repr_category", "Repr.", {"1A": "H360", "1B": "H360", "2": "H361"}),
    )
    for key, prop_key, prefix, hmap in direct_specs:
        cat = str(props.get(prop_key) or "").strip().upper()
        if cat not in hmap:
            continue
        out = [x for x in out if x.hazard_key != key]
        out.append(_hazard_result(
            key, f"{prefix} {cat}", cat, [hmap[cat]],
            [f"混合物实测/试验判定：{prefix} {cat}"],
            [{"mixture_test": True, "category": cat}],
            confidence="observed",
        ))
    return out


def _assess_stot_sens_asp(components: List[ComponentProfile], mixture_properties: Optional[Dict[str, Any]]) -> List[HazardResult]:
    props = mixture_properties if isinstance(mixture_properties, dict) else {}
    out: List[HazardResult] = []
    # STOT SE 1/2、STOT RE 1/2：类别 1/2 组分合计 ≥1%。
    for key, prefix in (("stot_se", "STOT SE"), ("stot_re", "STOT RE")):
        sums = {"1": 0.0, "2": 0.0, "3": 0.0}
        hs: Dict[str, List[str]] = {"1": [], "2": [], "3": []}
        for c in components:
            if c.mass_percent is None or c.mass_percent <= 0:
                continue
            for e in c.class_entries:
                if e.get("hazard_key") != key:
                    continue
                cat = str(e.get("category") or "").upper()
                if cat in sums:
                    sums[cat] += c.mass_percent
                    hs[cat].extend(e.get("h_codes") or [])
        if key == "stot_se":
            # 类别 3 的 20% 门槛与类别 1/2 的 1% 要分别判断。
            if sums["1"] >= 1.0:
                out.append(_hazard_result("stot_se", "STOT SE 1", "1", list(dict.fromkeys(hs["1"] or ["H370"])),
                                          [f"STOT SE 类别1组分合计 {sums['1']:.2f}% ≥ 1%"], [{"sums": sums}]))
            elif sums["2"] >= 1.0:
                out.append(_hazard_result("stot_se", "STOT SE 2", "2", list(dict.fromkeys(hs["2"] or ["H371"])),
                                          [f"STOT SE 类别2组分合计 {sums['2']:.2f}% ≥ 1%"], [{"sums": sums}]))
            elif sums["3"] >= 20.0:
                out.append(_hazard_result("stot_se", "STOT SE 3", "3", list(dict.fromkeys(hs["3"] or ["H335"])),
                                          [f"STOT SE 类别3组分合计 {sums['3']:.2f}% ≥ 20%"], [{"sums": sums}]))
        else:
            if sums["1"] >= 1.0:
                out.append(_hazard_result("stot_re", "STOT RE 1", "1", list(dict.fromkeys(hs["1"] or ["H372"])),
                                          [f"STOT RE 类别1组分合计 {sums['1']:.2f}% ≥ 1%"], [{"sums": sums}]))
            elif sums["2"] >= 1.0:
                out.append(_hazard_result("stot_re", "STOT RE 2", "2", list(dict.fromkeys(hs["2"] or ["H373"])),
                                          [f"STOT RE 类别2组分合计 {sums['2']:.2f}% ≥ 1%"], [{"sums": sums}]))
    # 皮肤/呼吸致敏：0.1% 的混合物分类临界值。
    for key, prefix, h in (("skin_sens", "Skin Sens.", "H317"), ("resp_sens", "Resp. Sens.", "H334")):
        total = 0.0
        subcats: List[str] = []
        hlist: List[str] = []
        for c in components:
            if c.mass_percent is None or c.mass_percent <= 0:
                continue
            for e in c.class_entries:
                if e.get("hazard_key") != key:
                    continue
                total += c.mass_percent
                subcats.append(str(e.get("category") or "").upper())
                hlist.extend(e.get("h_codes") or [])
        if total >= 0.1:
            if key == "resp_sens":
                sub = "1A" if "1A" in subcats else "1B" if "1B" in subcats else "1"
                out.append(_hazard_result(key, f"{prefix} {sub}", sub, list(dict.fromkeys(hlist or [h])),
                                          [f"{prefix} 类别1组分合计 {total:.2f}% ≥ 0.1%"], [{"total_percent": total}]))
            else:
                sub = "1A" if "1A" in subcats else "1B" if "1B" in subcats else "1"
                out.append(_hazard_result(key, f"{prefix} {sub}", sub, list(dict.fromkeys(hlist or [h])),
                                          [f"{prefix} 类别1组分合计 {total:.2f}% ≥ 0.1%"], [{"total_percent": total}]))
    # 吸入危害：类别 1 组分合计 ≥10%，并需运动黏度 ≤20.5 mm²/s。
    asp_total = 0.0
    for c in components:
        if c.mass_percent is None or c.mass_percent <= 0:
            continue
        for e in c.class_entries:
            if e.get("hazard_key") == "asp" and e.get("category") == "1":
                asp_total += c.mass_percent
    if asp_total >= 10.0:
        viscosity = None
        if isinstance(mixture_properties, dict):
            for k in ("kinematic_viscosity", "viscosity", "kinematic_viscosity_mm2_s"):
                if mixture_properties.get(k) not in (None, ""):
                    viscosity = _parse_percent(mixture_properties.get(k))
                    break
        if viscosity is None:
            out.append(_hazard_result("asp", "Asp. Tox. 1", "1", ["H304"],
                                      [f"吸入危害类别1组分合计 {asp_total:.2f}% ≥ 10%；运动黏度未提供，按待确认处理"],
                                      [{"total_percent": asp_total}], confidence="estimated",
                                      notes=["运动黏度未知，需确认 ≤20.5 mm²/s"]))
        elif viscosity <= 20.5:
            out.append(_hazard_result("asp", "Asp. Tox. 1", "1", ["H304"],
                                      [f"吸入危害类别1组分合计 {asp_total:.2f}% ≥ 10%，运动黏度 {viscosity:g} mm²/s ≤ 20.5"],
                                      [{"total_percent": asp_total, "viscosity": viscosity}]))
        else:
            # 不满足黏度条件，不分类。
            pass
    # 混合物实测目标器官/致敏/吸入危害数据优先于成分加和。
    direct_specs = (
        ("stot_se", "mixture_stot_se_category", "STOT SE",
         {"1": "H370", "2": "H371", "3": "H335"}),
        ("stot_re", "mixture_stot_re_category", "STOT RE",
         {"1": "H372", "2": "H373"}),
        ("skin_sens", "mixture_skin_sens_category", "Skin Sens.",
         {"1": "H317", "1A": "H317", "1B": "H317"}),
        ("resp_sens", "mixture_resp_sens_category", "Resp. Sens.",
         {"1": "H334", "1A": "H334", "1B": "H334"}),
        ("asp", "mixture_aspiration_category", "Asp. Tox.", {"1": "H304"}),
    )
    for key, prop_key, prefix, hmap in direct_specs:
        cat = str(props.get(prop_key) or "").strip().upper()
        if cat not in hmap:
            continue
        out = [x for x in out if x.hazard_key != key]
        out.append(_hazard_result(
            key, f"{prefix} {cat}", cat, [hmap[cat]],
            [f"混合物实测/试验判定：{prefix} {cat}"],
            [{"mixture_test": True, "category": cat}],
            confidence="observed",
        ))
    return out


def _assess_aquatic(
    components: List[ComponentProfile],
    warnings: List[str],
    mixture_properties: Optional[Dict[str, Any]] = None,
) -> Tuple[List[HazardResult], Dict[str, Any]]:
    props = mixture_properties if isinstance(mixture_properties, dict) else {}
    direct_acute = ""
    direct_chronic = ""
    tested_acute = False
    tested_chronic = False
    for key, target in (("mixture_ec50_acute", "acute"), ("mixture_noec_chronic", "chronic")):
        value = props.get(key)
        if value in (None, ""):
            continue
        num, unit = _parse_number_unit(value, "mg/L")
        if num is None or unit != "mg/L":
            warnings.append(f"混合物 {key} 单位不是 mg/L，未用于分类")
            continue
        if target == "acute":
            tested_acute = True
            direct_acute = "1" if num <= 1 else "2" if num <= 10 else "3" if num <= 100 else ""
            if direct_acute:
                warnings.append(f"混合物水生急性类别由实测终点 {num:g} mg/L 推导")
        else:
            tested_chronic = True
            direct_chronic = "1" if num <= 0.1 else "2" if num <= 1 else "3" if num <= 10 else "4" if num <= 100 else ""
            if direct_chronic:
                warnings.append(f"混合物水生慢性类别由实测 NOEC {num:g} mg/L 推导")
    acute = {"1": 0.0, "2": 0.0, "3": 0.0}
    chronic = {"1": 0.0, "2": 0.0, "3": 0.0, "4": 0.0}
    m_used = False
    for c in components:
        if c.mass_percent is None or c.mass_percent <= 0:
            continue
        m = c.m_factor if c.m_factor is not None else 1.0
        if c.eco_data.get("acute") in (1, 2, 3):
            cat = str(c.eco_data["acute"])
            acute[cat] += c.mass_percent * (m if cat == "1" else 1.0)
            if cat == "1" and c.m_factor is None:
                warnings.append(f"成分 {c.chinese_name or c.cas} 缺少 M 因子，暂按 1 计算")
        if c.eco_data.get("chronic") in (1, 2, 3, 4):
            cat = str(c.eco_data["chronic"])
            chronic[cat] += c.mass_percent * (m if cat == "1" else 1.0)
            if cat == "1" and c.m_factor is None:
                warnings.append(f"成分 {c.chinese_name or c.cas} 缺少 M 因子，暂按 1 计算")

    out: List[HazardResult] = []
    detail: Dict[str, Any] = {"acute": {"sums": acute}, "chronic": {"sums": chronic}}

    # GHS 4.1.3.5.5 的急性和慢性加和门槛。
    acute_1 = acute["1"]
    acute_2 = 10.0 * acute["1"] + acute["2"]
    acute_3 = 100.0 * acute["1"] + 10.0 * acute["2"] + acute["3"]
    if acute_1 >= 25.0:
        out.append(_hazard_result("aquatic_acute", "Aquatic Acute 1", "1", ["H400"],
                                  ["GB 30000.28：急性类别1 Σ(C×M) ≥ 25%"], [{"sums": acute}],
                                  confidence="derived"))
    elif acute_2 >= 25.0:
        out.append(_hazard_result("aquatic_acute", "Aquatic Acute 2", "2", ["H401"],
                                  ["GB 30000.28：10×Σ(C1×M)+ΣC2 ≥ 25%"], [{"sums": acute}],
                                  confidence="derived"))
    elif acute_3 >= 25.0:
        out.append(_hazard_result("aquatic_acute", "Aquatic Acute 3", "3", ["H402"],
                                  ["GB 30000.28：100×Σ(C1×M)+10×ΣC2+ΣC3 ≥ 25%"], [{"sums": acute}],
                                  confidence="derived"))
    detail["acute"].update({"w2": acute_2, "w3": acute_3})

    chronic_1 = chronic["1"]
    chronic_2 = 10.0 * chronic["1"] + chronic["2"]
    chronic_3 = 100.0 * chronic["1"] + 10.0 * chronic["2"] + chronic["3"]
    if chronic_1 >= 25.0:
        out.append(_hazard_result("aquatic_chronic", "Aquatic Chronic 1", "1", ["H410"],
                                  ["GB 30000.28：慢性类别1 Σ(C×M) ≥ 25%"], [{"sums": chronic}],
                                  confidence="derived"))
    elif chronic_2 >= 25.0:
        out.append(_hazard_result("aquatic_chronic", "Aquatic Chronic 2", "2", ["H411"],
                                  ["GB 30000.28：10×Σ(C1×M)+ΣC2 ≥ 25%"], [{"sums": chronic}],
                                  confidence="derived"))
    elif chronic_3 >= 25.0:
        out.append(_hazard_result("aquatic_chronic", "Aquatic Chronic 3", "3", ["H412"],
                                  ["GB 30000.28：100×Σ(C1×M)+10×ΣC2+ΣC3 ≥ 25%"], [{"sums": chronic}],
                                  confidence="derived"))
    detail["chronic"].update({"w2": chronic_2, "w3": chronic_3})
    # 混合物实测生态数据优先于成分加和结果；实测不分类也必须清除加和结果。
    if tested_acute:
        out = [h for h in out if h.hazard_key != "aquatic_acute"]
        if direct_acute:
            h = {"1": "H400", "2": "H401", "3": "H402"}[direct_acute]
            out.append(_hazard_result(
                "aquatic_acute", f"Aquatic Acute {direct_acute}", direct_acute, [h],
                [f"混合物实测急性水生毒性终点判定为类别 {direct_acute}"],
                [{"mixture_test": True, "category": direct_acute}],
                confidence="observed",
            ))
        detail["acute"]["mixture_test"] = direct_acute or "not_classified"
    if tested_chronic:
        out = [h for h in out if h.hazard_key != "aquatic_chronic"]
        if direct_chronic:
            h = {"1": "H410", "2": "H411", "3": "H412", "4": "H413"}[direct_chronic]
            out.append(_hazard_result(
                "aquatic_chronic", f"Aquatic Chronic {direct_chronic}", direct_chronic, [h],
                [f"混合物实测慢性水生毒性终点判定为类别 {direct_chronic}"],
                [{"mixture_test": True, "category": direct_chronic}],
                confidence="observed",
            ))
        detail["chronic"]["mixture_test"] = direct_chronic or "not_classified"
    detail["components"] = [
        {
            "name": c.chinese_name or c.english_name or c.cas,
            "acute_category": c.eco_data.get("acute"),
            "chronic_category": c.eco_data.get("chronic"),
            "acute_endpoint_mg_l": c.eco_data.get("acute_endpoint_mg_l"),
            "chronic_endpoint_mg_l": c.eco_data.get("chronic_endpoint_mg_l"),
            "endpoint_derived": bool(c.eco_data.get("endpoint_derived")),
            "log_kow": c.eco_data.get("log_kow"),
            "bcf": c.eco_data.get("bcf"),
        }
        for c in components
    ]
    return out, detail


def _phys_get(props: Dict[str, Any], *keys: str) -> Any:
    for key in keys:
        val = props.get(key)
        if val not in (None, ""):
            return val
    return None


def _phys_text(props: Dict[str, Any], *keys: str) -> str:
    val = _phys_get(props, *keys)
    return str(val).strip() if val is not None else ""


def _phys_bool(props: Dict[str, Any], *keys: str) -> bool:
    val = _phys_get(props, *keys)
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return bool(val)
    return str(val or "").strip().lower() in ("1", "true", "yes", "y", "是", "有", "passed", "pass")


def _phys_float(props: Dict[str, Any], *keys: str) -> Optional[float]:
    val = _phys_get(props, *keys)
    if val is None:
        return None
    try:
        return float(str(val).replace("℃", "").replace("°C", "").replace("°c", "").strip())
    except (TypeError, ValueError):
        return None


def _phys_cat(props: Dict[str, Any], *keys: str) -> str:
    s = _phys_text(props, *keys).upper().replace(" ", "").replace("类别", "").replace("CATEGORY", "")
    s = s.replace("CAT.", "").replace("类", "")
    if s.startswith("TYPE"):
        s = s[4:]
    return s


def _physical_input(props: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(props or {})
    for key in ("physical_tests", "physical_hazards", "physical_properties", "test_data", "mixture_test_data"):
        nested = merged.get(key)
        if isinstance(nested, dict):
            merged = {**merged, **nested}
    return merged


def _assess_physical(
    components: List[ComponentProfile],
    mixture_properties: Optional[Dict[str, Any]],
    warnings: List[str],
) -> List[HazardResult]:
    out: List[HazardResult] = []
    props = _physical_input(mixture_properties if isinstance(mixture_properties, dict) else {})

    fp = _phys_float(props, "flash_point_c", "flash_point")
    bp = _phys_float(props, "initial_boiling_point_c", "boiling_point_c", "boiling_point")

    # 易燃液体：闪点/初沸点均为混合物测定值才允许自动分类。
    if fp is not None:
        if fp < 23:
            if bp is None:
                warnings.append(
                    "混合物闪点 <23℃ 但缺少初始沸点，无法区分 Flam. Liq. 1/2，未自动给出易燃液体类别"
                )
            elif bp <= 35:
                out.append(_hazard_result(
                    "flam_liq", "Flam. Liq. 1", "1", ["H224"],
                    ["混合物实测闪点 <23℃ 且初始沸点 ≤35℃"],
                    [{"flash_point": fp, "boiling_point": bp}],
                    confidence="observed",
                ))
            else:
                out.append(_hazard_result(
                    "flam_liq", "Flam. Liq. 2", "2", ["H225"],
                    ["混合物实测闪点 <23℃ 且初始沸点 >35℃"],
                    [{"flash_point": fp, "boiling_point": bp}],
                    confidence="observed",
                ))
        elif fp <= 60:
            out.append(_hazard_result(
                "flam_liq", "Flam. Liq. 3", "3", ["H226"],
                ["混合物实测闪点 23–60℃"],
                [{"flash_point": fp, "boiling_point": bp}],
                confidence="observed",
            ))
        elif fp <= 93:
            out.append(_hazard_result(
                "flam_liq", "Flam. Liq. 4", "4", ["H227"],
                ["混合物实测闪点 60–93℃"],
                [{"flash_point": fp, "boiling_point": bp}],
                confidence="observed",
            ))

    # 易燃气体：优先读取明确的混合物试验类别；仅有“易燃”布尔值时根据
    # 爆炸极限计算，缺爆炸极限则按最严重类别并保留提示。
    fg_cat = _phys_cat(props, "flammable_gas_category", "flam_gas_category")
    if fg_cat not in ("1", "2") and _phys_bool(props, "flammable_gas", "flammable"):
        lfl = _phys_float(props, "lower_flame_limit", "lfl")
        ufl = _phys_float(props, "upper_flame_limit", "ufl")
        if lfl is not None:
            fg_cat = "1" if lfl <= 13 or (ufl is not None and ufl - lfl >= 12) else "2"
        else:
            fg_cat = "1"
            warnings.append("仅提供易燃气体标志，缺少爆炸极限；按 Flam. Gas 1 保守处理")
    if fg_cat in ("1", "2"):
        out.append(_hazard_result(
            "flam_gas", f"Flam. Gas {fg_cat}", fg_cat, ["H220" if fg_cat == "1" else "H221"],
            [f"混合物易燃气体试验/数据判定为类别 {fg_cat}"],
            [{"flammable_gas_category": fg_cat}],
            confidence="derived",
        ))

    # 易燃固体
    fs_cat = _phys_cat(props, "flammable_solid_category", "flam_solid_category")
    if fs_cat in ("1", "2"):
        out.append(_hazard_result(
            "flam_solid", f"Flam. Solid {fs_cat}", fs_cat, ["H228"],
            [f"混合物易燃固体试验/数据判定为类别 {fs_cat}"],
            [{"flammable_solid_category": fs_cat}],
            confidence="derived",
        ))

    # 气溶胶
    aerosol_cat = _phys_cat(props, "aerosol_category", "aerosol_flammability_category")
    if aerosol_cat not in ("1", "2", "3") and _phys_bool(props, "aerosol"):
        aerosol_cat = "1"
        warnings.append("仅提供气溶胶标志，缺少易燃性试验类别；按 Aerosol 1 保守处理")
    if aerosol_cat in ("1", "2", "3"):
        h = {"1": ["H222", "H229"], "2": ["H223", "H229"], "3": ["H229"]}[aerosol_cat]
        out.append(_hazard_result(
            "aerosol", f"Aerosol {aerosol_cat}", aerosol_cat, h,
            [f"混合物气溶胶试验/数据判定为类别 {aerosol_cat}"],
            [{"aerosol_category": aerosol_cat}],
            confidence="derived",
        ))

    # 爆炸物：需要混合物试验确定项别；不根据成分并集判断。
    explosive_div = _phys_text(props, "explosive_division", "explosive_category", "explosive")
    if explosive_div:
        div = explosive_div.upper().replace(" ", "").replace("类别", "")
        if div in ("UNSTABLE", "不稳定"):
            div = "unstable"
        compat_from_div = ""
        if len(div) == 4 and div[:3] in ("1.1", "1.2", "1.3", "1.4", "1.5", "1.6") and div[3].isalpha():
            div, compat_from_div = div[:3], div[3]
        if div in ("unstable", "1.1", "1.2", "1.3", "1.4", "1.5", "1.6"):
            h = {"unstable": ["H200"], "1.1": ["H201"], "1.2": ["H202"], "1.3": ["H203"],
                 "1.4": ["H204"], "1.5": ["H205"], "1.6": []}.get(div, [])
            compat = (
                _phys_text(props, "explosive_compatibility_group", "compatibility_group")
                or compat_from_div
            )
            cls = "Explosives (unstable)" if div == "unstable" else f"Explosives {div}"
            note = [f"配装组：{compat}"] if compat else []
            out.append(_hazard_result(
                "explosive", cls, div, h,
                [f"混合物爆炸性试验判定：{cls}" + (f"，配装组 {compat}" if compat else "")],
                [{"explosive_division": div, "compatibility_group": compat}],
                confidence="observed", notes=note,
            ))

    # 退敏爆炸物
    desens_cat = _phys_cat(props, "desensitized_explosive_category", "desensitized_explosive")
    if desens_cat in ("1", "2", "3", "4"):
        h = {"1": ["H206"], "2": ["H207"], "3": ["H207"], "4": ["H208"]}[desens_cat]
        out.append(_hazard_result(
            "desensitized_explosive", f"Desensitized explosives {desens_cat}", desens_cat, h,
            [f"混合物退敏爆炸物试验判定为类别 {desens_cat}"],
            [{"desensitized_explosive_category": desens_cat}],
            confidence="observed",
        ))

    # 氧化性物质：气体/液体/固体分别读取试验类别。
    ox_common = _phys_cat(props, "oxidizing_category", "oxidizer_category")
    ox_forms = [
        ("gas", "oxidizing_gas_category", "oxidizing_gas", "Ox. Gas", "H270"),
        ("liquid", "oxidizing_liquid_category", "oxidizing_liquid", "Ox. Liq.", "H271"),
        ("solid", "oxidizing_solid_category", "oxidizing_solid", "Ox. Sol.", "H271"),
    ]
    ox_form = _phys_text(props, "oxidizing_form", "oxidizer_form").lower()
    for form, cat_key, bool_key, prefix, h1 in ox_forms:
        cat = _phys_cat(props, cat_key)
        if not cat and ox_form == form and ox_common in ("1", "2", "3"):
            cat = ox_common
        if not cat and _phys_bool(props, bool_key):
            cat = "1"
            warnings.append(f"仅提供 {prefix} 标志，缺少氧化性试验类别；按类别 1 保守处理")
        if cat in ("1", "2", "3"):
            h = [h1] if cat == "1" else ["H272"]
            cls = f"{prefix} {cat}"
            out.append(_hazard_result(
                "oxid", cls, cat, h,
                [f"混合物氧化性试验/数据判定：{cls}"],
                [{"form": form, "category": cat}],
                confidence="derived",
            ))

    # 自反应物质和有机过氧化物（A–G 型）
    for key, prefix, cat_key in (
        ("self_react", "Self-react.", "self_reactive_category"),
        ("org_perox", "Org. Perox.", "organic_peroxide_category"),
    ):
        cat = _phys_cat(props, cat_key, cat_key.replace("_category", ""))
        if cat in ("A", "B", "C", "D", "E", "F", "G"):
            h = {"A": ["H240"], "B": ["H240"], "C": ["H241"], "D": ["H241"],
                 "E": ["H242"], "F": ["H242"], "G": []}[cat]
            cls = f"{prefix} {cat}"
            out.append(_hazard_result(
                key, cls, cat, h,
                [f"混合物试验判定：{cls}"],
                [{cat_key: cat}],
                confidence="derived",
            ))

    # 自燃液体/固体
    for key, key_name, prefix in (
        ("pyrophoric_liquid", "Pyr. Liq. 1", "pyrophoric_liquid"),
        ("pyrophoric_solid", "Pyr. Sol. 1", "pyrophoric_solid"),
    ):
        if _phys_bool(props, key):
            out.append(_hazard_result(
                "pyro", key_name, "1", ["H250"],
                ["混合物自燃性试验判定为类别 1"],
                [{key: True}],
                confidence="observed",
            ))

    # 自热物质
    sh_cat = _phys_cat(props, "self_heating_category", "self_heat_category")
    if sh_cat in ("1", "2"):
        out.append(_hazard_result(
            "self_heat", f"Self-heat. {sh_cat}", sh_cat, ["H251" if sh_cat == "1" else "H252"],
            [f"混合物自热试验判定为类别 {sh_cat}"],
            [{"self_heating_category": sh_cat}],
            confidence="derived",
        ))

    # 遇水放出易燃气体
    wr_cat = _phys_cat(props, "water_reactive_category", "water_react_category")
    if wr_cat in ("1", "2", "3"):
        out.append(_hazard_result(
            "water_react", f"Water-react. {wr_cat}", wr_cat, ["H260" if wr_cat == "1" else "H261"],
            [f"混合物遇水反应试验判定为类别 {wr_cat}"],
            [{"water_reactive_category": wr_cat}],
            confidence="derived",
        ))

    # 金属腐蚀性
    if _phys_bool(props, "corrosive_to_metals", "corr_metals"):
        out.append(_hazard_result(
            "corr_metals", "Corrosive to metals", "1", ["H290"],
            ["混合物金属腐蚀试验判定为腐蚀性"],
            [{"corrosive_to_metals": True}],
            confidence="observed",
        ))

    # 加压气体：False/0/no/否/无 明确表示没有加压气体，不能按非空字符串分类。
    raw_gup = _phys_get(props, "gas_under_pressure", "gas_pressure", "gas_pressure_type")
    gup = ""
    if isinstance(raw_gup, bool):
        gup = "compressed" if raw_gup else ""
    elif isinstance(raw_gup, (int, float)):
        gup = "compressed" if raw_gup else ""
    elif raw_gup is not None:
        text_gup = str(raw_gup).strip()
        low_gup = text_gup.lower()
        if low_gup not in ("", "0", "false", "no", "n", "否", "无", "没有", "none", "null", "n/a", "na", "不适用"):
            gup = text_gup
    if gup:
        low = gup.lower()
        refrigerated = "refriger" in low or "冷冻" in gup
        cat = "refrigerated" if refrigerated else "compressed"
        cls = "Gases under pressure (refrigerated liquefied)" if refrigerated else "Gases under pressure (compressed)"
        out.append(_hazard_result(
            "gas_pressure", cls, cat, ["H281" if refrigerated else "H280"],
            [f"混合物气体状态：{gup}"],
            [{"gas_under_pressure": gup}],
            confidence="observed",
        ))

    if not props and any(c.class_entries and any(e.get("unsupported_physical") for e in c.class_entries) for c in components):
        warnings.append("配方含物理危害成分，但缺少混合物实测/试验数据；物理危害未自动分类")
    # 其余物理危害也必须由混合物试验/架桥数据判定，不从成分分类并集推断。
    return out


def _make_label(assessment: MixtureAssessment) -> None:
    # 汇总每个危险结论；标签顺序：健康/物理/环境中的类别顺序由 hazard 结果保留。
    entries = [h.to_dict() for h in assessment.hazards]
    # 标签 H 已做省略；内部 hazard 列表保留完整结果。
    all_h: List[str] = []
    for h in assessment.hazards:
        all_h.extend(h.h_codes)
    display_h = label_h_codes(all_h)
    signal = merge_signal_words(h.signal_word for h in assessment.hazards)
    pics = []
    from .rules import pictogram_precedence
    pics = pictogram_precedence(entries)
    # P 代码按实际显示的 H 及危险结论汇总；用 H 顺序稳定排序。
    p_codes = p_codes_for_h(display_h)
    # 分类去重（按出现顺序）。
    classifications = list(dict.fromkeys(h.hazard_class for h in assessment.hazards))
    texts = []
    for h in assessment.hazards:
        try:
            from src.ghs_classification_zh import translate_ghs_classification
            txt = translate_ghs_classification(h.hazard_class) or h.hazard_class
        except Exception:
            txt = h.hazard_class
        if h.hazard_key == "acute" and h.route:
            route_label = {"oral": "经口", "dermal": "经皮", "inhalation": "吸入"}.get(h.route, h.route)
            if h.route == "inhalation" and h.form:
                route_label += f"·{'气体' if h.form == 'gas' else '蒸气' if h.form == 'vapor' else '粉尘/烟雾'}"
            txt = f"{txt}（{route_label}）"
        texts.append(txt)
    texts = list(dict.fromkeys(t for t in texts if t))
    assessment.label.classifications = classifications
    assessment.label.classification_texts = texts
    assessment.label.h_codes = display_h
    assessment.label.p_codes = p_codes
    assessment.label.signal_word = signal
    assessment.label.pictograms = pics
    assessment.label.text_source = "GB 30000/GB 15258 中文文本"

    # 文本渲染：延迟导入，避免在无 GUI/缺数据环境下导入失败。
    try:
        from src.ghs_text_renderer import get_default_renderer
        renderer = get_default_renderer()
        assessment.label.text_source = getattr(renderer, "zh_source", assessment.label.text_source)
        norm_h = renderer._normalize_code_list(display_h) if hasattr(renderer, "_normalize_code_list") else display_h
        h_texts = renderer.render_statement(norm_h, lang="ZH")
        h_lines = []
        for code, txt in zip(norm_h, h_texts):
            txt = (txt or "").strip()
            if not txt or "未收录" in txt:
                txt = H_FALLBACK_ZH.get(code, "")
            if txt:
                h_lines.append(f"{code} {txt}")
        assessment.label.h_statements = "\n".join(h_lines)
    except Exception:
        try:
            from src.ghs_classifier import H_CODE_DESCRIPTIONS
            assessment.label.h_statements = "\n".join(
                f"{code} {H_CODE_DESCRIPTIONS.get(code, '')}".strip() for code in display_h
            )
        except Exception:
            assessment.label.h_statements = "\n".join(display_h)
    try:
        from src.ghs_text_renderer import get_default_renderer
        renderer = get_default_renderer()
        p_texts = renderer.render_statement(p_codes, lang="ZH")
        assessment.label.p_statements = "\n".join(
            f"{code} {(txt or '').strip()}" for code, txt in zip(p_codes, p_texts) if (txt or "").strip()
        )
    except Exception:
        try:
            from src.ghs_classifier import P_CODE_DESCRIPTIONS
            assessment.label.p_statements = "\n".join(
                f"{code} {P_CODE_DESCRIPTIONS.get(code, '')}".strip() for code in p_codes
            )
        except Exception:
            assessment.label.p_statements = "\n".join(p_codes)


def assess_mixture(
    ingredients: Sequence[Dict[str, Any]],
    per_ingredient_data: Optional[Sequence[Dict[str, Any]]] = None,
    mixture_properties: Optional[Dict[str, Any]] = None,
    profile: str = "CN_GB30000",
) -> MixtureAssessment:
    """对完整配方进行统一评估。

    ingredients 为配方表（至少包含名称/CAS/concentration 或 mass_percent）；
    per_ingredient_data 为与 ingredients 对齐的检索结果（raw/section2）。
    不自动补全缺失百分比；总和不在 100% 附近时会返回 input_valid=False。
    """
    assessment = MixtureAssessment(profile_id=profile)
    assessment.physical_properties = dict(mixture_properties or {}) if isinstance(mixture_properties, dict) else {}
    warnings: List[str] = []
    components: List[ComponentProfile] = []
    for i, ing in enumerate(ingredients or []):
        pid = per_ingredient_data[i] if per_ingredient_data and i < len(per_ingredient_data) else {}
        c = _component_from_dict(i, ing or {}, pid, warnings)
        components.append(c)
    assessment.components = components

    known = [c.mass_percent for c in components if c.mass_percent is not None]
    total = sum(known) if known else 0.0
    assessment.concentration_sum = round(total, 4)
    if not components:
        warnings.append("配方为空，无法进行混合物分类")
        assessment.input_valid = False
    elif not known:
        warnings.append("所有成分均缺少质量百分比，无法进行加和分类")
        assessment.input_valid = False
    elif abs(total - 100.0) > 1.0:
        warnings.append(f"成分质量百分比合计为 {total:.2f}%，不等于 100%；未自动等权，分类结果需人工核对")
        # 不强行等权；仍按真实百分比计算，便于用户看到部分结果并修正配方。
        assessment.input_valid = False

    if components:
        acute_results, acute_detail = _assess_acute(components, warnings, mixture_properties)
        assessment.acute_toxicity = acute_detail
        assessment.hazards.extend(acute_results)
        assessment.hazards.extend(_assess_skin_eye(components, mixture_properties))
        assessment.hazards.extend(_assess_cmr(components, mixture_properties))
        assessment.hazards.extend(_assess_stot_sens_asp(components, mixture_properties))
        aquatic_results, eco_detail = _assess_aquatic(components, warnings, mixture_properties)
        assessment.hazards.extend(aquatic_results)
        assessment.ecotoxicity = eco_detail
        assessment.hazards.extend(_assess_physical(components, mixture_properties, warnings))

    # 物理分类不能从成分分类并集推断。即使来源是明确 H 代码，只要缺少
    # 混合物试验/架桥数据，也保留为待确认项。
    physical_keys = {
        "flam_liq", "flam_gas", "flam_solid", "aerosol", "oxid", "explosive",
        "explos", "desensitized_explosive", "self_react", "org_perox",
        "pyro", "self_heat", "water_react", "corr_metals", "gas_pressure",
    }
    assessed_physical = {h.hazard_key for h in assessment.hazards if h.hazard_key in physical_keys}
    for c in components:
        for e in c.class_entries:
            key = str(e.get("hazard_key") or "")
            if key in physical_keys and key not in assessed_physical:
                assessment.unresolved.append(
                    f"成分 {c.chinese_name or c.cas} 的物理危害 '{e.get('classification')}' 缺少混合物试验/架桥数据"
                )
    assessment.warnings = list(dict.fromkeys(warnings + [w for c in components for w in c.warnings]))
    _make_label(assessment)
    return assessment
