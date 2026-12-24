# -*- coding: utf-8 -*-
"""运输分类决策辅助：组分 GHS 估算与缺失混合物试验输入识别。"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def _text(value: Any) -> str:
    if isinstance(value, (list, tuple, set)):
        return " ".join(str(x or "") for x in value)
    return str(value or "")


def _component_text(component: Any) -> str:
    return " ".join((
        _text(getattr(component, "classifications", None)),
        _text(getattr(component, "h_codes", None)),
    )).lower()


def _first_category(text: str, patterns: Sequence[str]) -> Tuple[Optional[str], str]:
    for pattern in patterns:
        m = re.search(pattern, text, re.I)
        if m:
            cat = m.group(1)
            return str(cat).upper(), ("liquid" if "liquid" in pattern or "液体" in pattern else
                                      "solid" if "solid" in pattern or "固体" in pattern else "")
    return None, ""


def estimate_transport_inputs(assessment: Any, props: Optional[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[str], List[str]]:
    """从检索到的组分GHS分类生成保守的运输输入，返回 (有效props, 估算字段, 假设)。

    这不是混合物试验本身：所有推断字段都进入 provisional 路径并记录假设，
    不得把组分数据冒充混合物实测。
    """
    out = dict(props or {})
    estimated: List[str] = []
    assumptions: List[str] = []
    comps = list(getattr(assessment, "components", []) or [])

    def set_if_missing(key: str, value: Any, label: str) -> None:
        if out.get(key) in (None, ""):
            out[key] = value
            if key not in estimated:
                estimated.append(key)
                assumptions.append(f"{label}由组分GHS分类估算（{value}），需混合物试验/实测数据确认")

    # 氧化性液体/固体：优先读取"氧化性液体,类别 3" / "Ox. Liq. 3" 文本。
    ox_rows = []
    for c in comps:
        text = _component_text(c)
        m = re.search(r"(?:氧化性液体|ox\.?\s*liq\.?)[^\d]{0,18}([123])", text, re.I)
        if m:
            ox_rows.append((int(m.group(1)), "liquid"))
            continue
        m = re.search(r"(?:氧化性固体|ox\.?\s*sol\.?)[^\d]{0,18}([123])", text, re.I)
        if m:
            ox_rows.append((int(m.group(1)), "solid"))
    if ox_rows:
        cat, form = min(ox_rows, key=lambda x: x[0])
        set_if_missing("oxidizing_category", str(cat), "氧化性类别")
        set_if_missing("oxidizing_form", form, "氧化性形态")

    # 易燃固体：Flam. Solid 1/2 / H228
    fs_rows = []
    for c in comps:
        text = _component_text(c)
        if "h228" in text or "flam. solid" in text or "易燃固体" in text:
            m = re.search(r"(?:flam\.?\s*solid|易燃固体)[^\d]{0,12}([12])", text, re.I)
            fs_rows.append(m.group(1) if m else "2")
    if fs_rows:
        set_if_missing("flammable_solid_category", min(fs_rows), "易燃固体类别")

    # 自热物质 / 遇水放出易燃气体
    for key, label, patterns in (
        ("self_heating_category", "自热物质类别", (r"(?:self-heat\.?|自热)[^\d]{0,12}([12])",)),
        ("water_reactive_category", "遇水放出易燃气体类别", (r"(?:water-react\.?|遇水[^\d]{0,8})[^\d]{0,12}([123])",)),
    ):
        rows = []
        for c in comps:
            text = _component_text(c)
            for pat in patterns:
                m = re.search(pat, text, re.I)
                if m:
                    rows.append(m.group(1))
                    break
        if rows:
            set_if_missing(key, min(rows), label)

    # 气溶胶 / 爆炸物 / 有机过氧化物（仅生成暂定输入；配方仍需人工核对）
    aerosol_rows = []
    explosive_rows = []
    peroxide_rows = []
    for c in comps:
        text = _component_text(c)
        m = re.search(r"(?:aerosol|气溶胶)[^\d]{0,10}([123])", text, re.I)
        if m:
            aerosol_rows.append(m.group(1))
        m = re.search(r"(?:explosives?|爆炸物)[^\d]{0,10}(unstable|不稳定|1\.[1-6])", text, re.I)
        if m:
            explosive_rows.append("unstable" if "不稳定" in m.group(1) or m.group(1).lower() == "unstable" else m.group(1))
        m = re.search(r"(?:org\.?\s*perox\.?|有机过氧化物)[^a-g]{0,10}([a-g])", text, re.I)
        if m:
            peroxide_rows.append(m.group(1).upper())
    if aerosol_rows:
        set_if_missing("aerosol_category", min(aerosol_rows), "气溶胶类别")
    if explosive_rows:
        set_if_missing("explosive_division", sorted(explosive_rows)[0], "爆炸物项别")
    if peroxide_rows:
        set_if_missing("organic_peroxide_category", min(peroxide_rows), "有机过氧化物类别")

    # 自燃液体/固体
    for c in comps:
        text = _component_text(c)
        if "pyrophoric" in text or "自燃" in text:
            form = "solid" if ("solid" in text or "固体" in text) else "liquid"
            set_if_missing("pyrophoric_" + form, True, "自燃" + ("固体" if form == "solid" else "液体") + "标志")

    return out, estimated, assumptions


def missing_transport_inputs(assessment: Any, props: Optional[Dict[str, Any]]) -> List[str]:
    """返回缺失的混合物试验字段标签；空列表表示无已知缺失。"""
    out = props or {}
    missing: List[str] = []
    texts = " ".join(_component_text(c) for c in (getattr(assessment, "components", []) or []))
    unresolved = " ".join(str(x or "") for x in (getattr(assessment, "unresolved", []) or []))
    warnings = " ".join(str(x or "") for x in (getattr(assessment, "warnings", []) or []))
    haystack = (texts + " " + unresolved + " " + warnings).lower()

    def need(key: str, label: str, *aliases: str) -> None:
        if label in missing:
            return
        if not any(out.get(k) not in (None, "") for k in (key, *aliases)):
            missing.append(label)

    if "氧化性液体" in haystack or "氧化性固体" in haystack or "oxidizing" in haystack:
        need("oxidizing_form", "氧化性形态")
        need("oxidizing_category", "氧化性类别")
    if "易燃固体" in haystack or "flam. solid" in haystack:
        need("flammable_solid_category", "易燃固体类别")
    if "自热" in haystack or "self-heat" in haystack:
        need("self_heating_category", "自热物质类别")
    if "遇水" in haystack or "water-react" in haystack:
        need("water_reactive_category", "遇水放出易燃气体类别")
    if "有机过氧化物" in haystack or "org. perox" in haystack:
        need("organic_peroxide_category", "有机过氧化物类别")
        need("organic_peroxide_name", "有机过氧化物名称")
    if "爆炸物" in haystack or "explosive" in haystack:
        need("explosive_division", "爆炸物项别")
    if "气溶胶" in haystack or "aerosol" in haystack:
        need("aerosol_category", "气溶胶类别")
    if "加压气体" in haystack or "gases under pressure" in haystack:
        need("gas_under_pressure", "加压气体状态")
    if "退敏爆炸物" in haystack or "desensitized" in haystack:
        need("desensitized_explosive_category", "退敏爆炸物类别")
    if "自反应" in haystack or "self-react" in haystack:
        need("self_reactive_category", "自反应物质类别")
    # 只有未知GHS文本、完全没有可识别危险结果时，需要补充检索/分类数据。
    comps = list(getattr(assessment, "components", []) or [])
    has_component_data = any(getattr(c, "classifications", None) or getattr(c, "h_codes", None) for c in comps)
    if not has_component_data and not getattr(assessment, "hazards", None) and not out.get("flash_point_c") and not out.get("flash_point"):
        missing.append("成分GHS分类与理化数据")
    elif not getattr(assessment, "hazards", None) and ("未识别" in warnings or "未识别" in haystack) and not missing:
        missing.append("可识别的GHS危险性分类")
    return missing
