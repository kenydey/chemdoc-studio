# -*- coding: utf-8 -*-
"""从单物质 raw / 表单字段提取混合物物理试验输入。

注意：这里的值只用于纯物质或用户明确填写了“混合物实测值”的场景。
多组分混合物不得由各成分最低闪点/沸点或成分危险类别自动拼出物理分类。
"""

from __future__ import annotations

from typing import Any, Dict

# 直接作为物理试验输入的键；与 engine._assess_physical 的读取键保持一致。
PHYSICAL_PROPERTY_KEYS = (
    "flash_point_c", "flash_point",
    "initial_boiling_point_c", "boiling_point_c", "boiling_point",
    "flammable_gas", "flammable_gas_category", "flam_gas_category",
    "lower_flame_limit", "upper_flame_limit", "lfl", "ufl",
    "flammable_solid_category", "flam_solid_category",
    "aerosol", "aerosol_category", "aerosol_flammability_category",
    "explosive_division", "explosive_category", "explosive",
    "explosive_compatibility_group", "compatibility_group",
    "desensitized_explosive_category", "desensitized_explosive",
    "oxidizing_gas", "oxidizing_gas_category",
    "oxidizing_liquid", "oxidizing_liquid_category",
    "oxidizing_solid", "oxidizing_solid_category",
    "oxidizing_form", "oxidizer_form", "oxidizing_category", "oxidizer_category",
    "self_reactive_category", "self_react_category",
    "organic_peroxide_category",
    "pyrophoric_liquid", "pyrophoric_solid",
    "self_heating_category", "self_heat_category",
    "water_reactive_category", "water_react_category",
    "corrosive_to_metals", "corr_metals",
    "gas_under_pressure", "gas_pressure", "gas_pressure_type",
    # 混合物毒理/生态实测端点（优先于成分加和）
    "mixture_ld50_oral", "mixture_ld50_dermal", "mixture_lc50_inhalation",
    "mixture_inhalation_form", "mixture_ec50_acute", "mixture_noec_chronic",
    "mixture_skin_corr_category", "mixture_skin_irrit_category",
    "mixture_eye_dam_category", "mixture_eye_irrit_category",
    "mixture_stot_se_category", "mixture_stot_re_category",
    "mixture_skin_sens_category", "mixture_resp_sens_category",
    "mixture_carc_category", "mixture_muta_category", "mixture_repr_category",
    "mixture_aspiration_category",
    # 数据来源/证据元信息（不参与判定，但保留在 MixtureAssessment 中供审核）
    "source", "method", "test_date", "notes", "report_id", "laboratory", "attachment_path",
)


def mixture_properties_from_raw(raw: Any) -> Dict[str, Any]:
    """从 raw 字典取出物理试验字段，并统一闪点/沸点键名。"""
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, Any] = {}
    # 允许 raw 直接携带嵌套 physical_properties/physical_tests。
    for nested_key in ("physical_properties", "physical_tests", "physical_hazards"):
        nested = raw.get(nested_key)
        if isinstance(nested, dict):
            out.update({k: v for k, v in nested.items() if v not in (None, "")})
    for key in PHYSICAL_PROPERTY_KEYS:
        if raw.get(key) not in (None, ""):
            out[key] = raw.get(key)
    if "flash_point_c" not in out and raw.get("flash_point") is not None:
        out["flash_point_c"] = raw.get("flash_point")
    if "initial_boiling_point_c" not in out and raw.get("boiling_point") is not None:
        out["initial_boiling_point_c"] = raw.get("boiling_point")
    if "initial_boiling_point_c" not in out and raw.get("boiling_point_c") is not None:
        out["initial_boiling_point_c"] = raw.get("boiling_point_c")
    return out


__all__ = ["PHYSICAL_PROPERTY_KEYS", "mixture_properties_from_raw"]
