# -*- coding: utf-8 -*-
"""Hazard-driven exposure control / PPE recommendations (no Odoo deps)."""
from __future__ import annotations

from typing import Any, Dict, Set


def _hazard_keys(assessment: Any) -> Set[str]:
    if isinstance(assessment, dict):
        items = assessment.get("hazards") or []
    else:
        items = getattr(assessment, "hazards", []) or []
    keys: Set[str] = set()
    for item in items:
        if isinstance(item, dict):
            key = item.get("hazard_key") or item.get("key") or ""
        else:
            key = getattr(item, "hazard_key", "") or ""
        if key:
            keys.add(str(key))
    return keys


def recommend_exposure_controls(assessment: Any) -> Dict[str, str]:
    """Return conservative engineering control / PPE text based on hazards."""
    keys = _hazard_keys(assessment)
    flammable = bool(keys & {
        "class3", "flam_liq", "flam_solid", "flam_gas", "aerosol",
        "flammable_liquid", "flammable_solid", "flammable_gas", "self_heating",
        "water_reactive", "pyrophoric",
    })
    corrosive = bool(keys & {"skin_corr", "eye_dam", "corrosive_metals",
                             "skin_corrosive", "eye_damage"})
    toxic_inhalation = bool(keys & {"acute", "asp", "resp_sens",
                                    "aspiration", "respiratory_sens"})
    dust = bool(keys & {"dust", "stot_se", "stot_re", "aerosol"})

    engineering = "生产过程密闭，局部排风。"
    if flammable:
        engineering += "使用防爆通风/电气设备，远离火种、热源。"
    if dust:
        engineering += "产生粉尘时设置局部除尘。"
    if corrosive:
        engineering += "设置紧急洗眼器和安全淋浴。"
    if toxic_inhalation or "acute" in keys:
        engineering += "存在吸入暴露时优先采用密闭/局部排风。"

    respiratory = (
        "一般作业时不需要特殊呼吸防护；浓度超过职业接触限值时佩戴合适的呼吸防护用品。")
    if toxic_inhalation:
        respiratory = (
            "存在吸入毒性/致敏或吸入危害时，优先密闭/局部排风；浓度超标或应急时使用经认证的呼吸防护用品。")
    if dust:
        respiratory += " 粉尘作业时使用防尘口罩。"
    if flammable:
        respiratory += " 火灾/泄漏应急时使用自给式呼吸器。"

    eye = "佩戴化学安全防护眼镜。"
    if corrosive:
        eye = "佩戴化学安全护目镜，必要时使用全面罩；设置洗眼器。"
    hand = "佩戴耐化学品手套。"
    if corrosive:
        hand = "佩戴与物料相容的耐腐蚀手套，定期检查完整性。"
    skin = "穿普通工作服。"
    if corrosive:
        skin = "穿防化学品渗透的防护服；避免皮肤接触。"
    if flammable:
        skin += " 使用防静电工作服和鞋。"
    special = "高浓度或密闭空间作业须使用自给式呼吸器并由监护人确认。"
    return {
        "工程控制": engineering,
        "呼吸系统防护": respiratory,
        "眼睛防护": eye,
        "手防护": hand,
        "皮肤和身体防护": skin,
        "特殊条件下的特殊防护措施": special,
    }


__all__ = ["recommend_exposure_controls"]
