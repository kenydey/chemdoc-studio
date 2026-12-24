# -*- coding: utf-8 -*-
"""
成分危险判定模块
基于 GHS/CLP 分类、H 语句、cut-off 值等判定成分是否为危险成分
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set
import re

# 导入本地化学品数据库
try:
    from .hazard_database import ChemicalDatabase
    _CHEMICAL_DB_AVAILABLE = True
except ImportError:
    ChemicalDatabase = None
    _CHEMICAL_DB_AVAILABLE = False

# 离线 fallback：强腐蚀/高置信危化品（无 GHS/H 数据时使用）
KNOWN_HAZARDOUS_CAS = {
    "1310-73-2",  # 氢氧化钠
    "7664-93-9",  # 硫酸
    "7647-01-0",  # 盐酸
    "7697-37-2",  # 硝酸
    "7664-38-2",  # 磷酸
    "107-21-1",   # 乙二醇
}

# 低危害 H 码：单独出现时不构成「危险化学品」
LOW_TIER_H_CODES: Set[str] = {"H315", "H319", "H335", "H336"}

# 低危害 GHS 分类关键词（仅含此类时不判危）
_LOW_TIER_GHS_PATTERNS = (
    "STOT SE 3",
    "STOT-SE 3",
    "SKIN IRRIT. 2",
    "SKIN IRRIT 2",
    "EYE IRRIT. 2",
    "EYE IRRIT 2",
    "SKIN IRRITATION CATEGORY 2",
    "EYE IRRITATION CATEGORY 2",
    "皮肤刺激,类别 2",
    "严重眼损伤/眼刺激,类别 2",
    "特异性靶器官毒性-一次接触,类别 3",
)

# 高危害 GHS 分类关键词
_HIGH_TIER_GHS_PATTERNS = (
    "ACUTE TOX",
    "SKIN CORR",
    "EYE DAM",
    "CARC",
    "MUTA",
    "REPR",
    "STOT RE",
    "STOT-RE",
    "STOT SE 1",
    "STOT SE 2",
    "STOT-SE 1",
    "STOT-SE 2",
    "FLAM",
    "OXID",
    "EXPLOS",
    "SELF-REACT",
    "SELF REACT",
    "PYROPHOR",
    "AQUATIC ACUTE 1",
    "AQUATIC CHRONIC 1",
    "急性毒性",
    "皮肤腐蚀",
    "严重眼损伤/眼刺激,类别 1",
    "致癌",
    "致突变",
    "生殖毒性",
    "易燃",
    "氧化",
    "爆炸",
    "遇水放出易燃",
)


@dataclass
class IngredientHazardStatus:
    """成分危险状态"""
    cas: Optional[str] = None
    name: Optional[str] = None
    name_cn: Optional[str] = None
    is_hazardous: bool = False
    classification: List[str] = None
    h_statements: List[str] = None
    p_statements: List[str] = None
    mass_percent: float = 0.0
    reason: str = ""  # 判定原因

    def __post_init__(self):
        if self.classification is None:
            self.classification = []
        if self.h_statements is None:
            self.h_statements = []
        if self.p_statements is None:
            self.p_statements = []


# GHS cut-off 值（浓度阈值，超过此值需披露）
GHS_CUTOFF_LIMITS = {
    "Acute Tox. 1": 0.1,
    "Acute Tox. 2": 0.1,
    "Acute Tox. 3": 1.0,
    "Acute Tox. 4": 1.0,
    "Skin Corr. 1": 1.0,
    "Skin Corr. 1A": 1.0,
    "Skin Corr. 1B": 1.0,
    "Skin Corr. 1C": 1.0,
    "Eye Dam. 1": 1.0,
    "Carc. 1": 0.1,
    "Carc. 1A": 0.1,
    "Carc. 1B": 0.1,
    "Carc. 2": 0.1,
    "Muta. 1": 0.1,
    "Muta. 1A": 0.1,
    "Muta. 1B": 0.1,
    "Muta. 2": 0.1,
    "Repr. 1": 0.1,
    "Repr. 1A": 0.1,
    "Repr. 1B": 0.1,
    "Repr. 2": 0.1,
    "Skin Sens. 1": 0.1,
    "Skin Sens. 1A": 0.1,
    "Skin Sens. 1B": 0.1,
    "STOT RE 1": 1.0,
    "STOT RE 2": 1.0,
    "STOT SE 3": 1.0,
    "Aquatic Acute 1": 0.1,
    "Aquatic Chronic 1": 0.1,
    "Aquatic Chronic 2": 0.1,
    "Aquatic Chronic 3": 1.0,
}

# 法规强制披露物质（即使浓度很低也必须披露）
MANDATORY_DISCLOSURE_CATEGORIES = [
    "Carc. 1", "Carc. 1A", "Carc. 1B",
    "Muta. 1", "Muta. 1A", "Muta. 1B",
    "Repr. 1", "Repr. 1A", "Repr. 1B",
    "Acute Tox. 1", "Acute Tox. 2",
]


def _normalize_ghs_class(ghs_class: str) -> str:
    """规范化 GHS 分类字符串，去掉 (100%) 等后缀"""
    s = str(ghs_class).strip()
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s).strip()
    return s


def _normalize_h_code(h: str) -> Optional[str]:
    """从 H 语句提取标准 H 码，如 H314 或 'H314: ...' -> H314"""
    s = str(h).strip().upper()
    if not s:
        return None
    m = re.match(r"(H\d+[A-Z]*)", s)
    return m.group(1) if m else None


def _normalized_h_set(h_statements: List[str]) -> Set[str]:
    result: Set[str] = set()
    for h in h_statements or []:
        code = _normalize_h_code(h)
        if code:
            result.add(code)
    return result


def _has_significant_h_codes(h_set: Set[str]) -> bool:
    """显著危害 H 码（非低危害 STOT/刺激类）"""
    return any(h not in LOW_TIER_H_CODES for h in h_set)


def _ghs_class_upper(ghs_class: str) -> str:
    return _normalize_ghs_class(ghs_class).upper()


def _is_low_tier_ghs(ghs_class: str) -> bool:
    c = _ghs_class_upper(ghs_class)
    if not c:
        return False
    if any(p in c for p in _HIGH_TIER_GHS_PATTERNS):
        return False
    return any(p in c for p in _LOW_TIER_GHS_PATTERNS)


def _has_high_tier_ghs(classification: List[str]) -> bool:
    for ghs_class in classification:
        if not ghs_class or not str(ghs_class).strip():
            continue
        c = _ghs_class_upper(ghs_class)
        if any(p in c for p in _HIGH_TIER_GHS_PATTERNS):
            return True
        if not _is_low_tier_ghs(ghs_class):
            return True
    return False


def _is_low_tier_only(classification: List[str], h_set: Set[str]) -> bool:
    """分类与 H 码均仅含低危害 STOT/刺激类"""
    has_class = any(c and str(c).strip() for c in classification)
    if not has_class and not h_set:
        return False
    if _has_significant_h_codes(h_set):
        return False
    if _has_high_tier_ghs(classification):
        return False
    for ghs_class in classification:
        if ghs_class and str(ghs_class).strip() and not _is_low_tier_ghs(ghs_class):
            return False
    for h in h_set:
        if h not in LOW_TIER_H_CODES:
            return False
    return has_class or bool(h_set)


def _lookup_cutoff(normalized_class: str) -> Optional[float]:
    if normalized_class in GHS_CUTOFF_LIMITS:
        return GHS_CUTOFF_LIMITS[normalized_class]
    for key, val in GHS_CUTOFF_LIMITS.items():
        if key in normalized_class:
            return val
    return None


def _meets_cutoff_limit(classification: List[str] | Dict[str, bool], mass_percent: float) -> bool:
    """检查是否满足 cut-off 限制（使用规范化后的分类）"""
    if mass_percent <= 0:
        return False

    classifications: List[str] = []
    if isinstance(classification, dict):
        classifications = [k for k, v in classification.items() if v]
    elif isinstance(classification, list):
        classifications = classification

    for ghs_class in classifications:
        normalized = _normalize_ghs_class(str(ghs_class))
        cutoff = _lookup_cutoff(normalized)
        if cutoff is not None and mass_percent >= cutoff:
            return True
        if any(cat in normalized for cat in MANDATORY_DISCLOSURE_CATEGORIES):
            return True

    return False


def _is_mandatory_disclosure(classification: List[str] | Dict[str, bool]) -> bool:
    """检查是否为法规强制披露物质"""
    classifications: List[str] = []
    if isinstance(classification, dict):
        classifications = [k for k, v in classification.items() if v]
    elif isinstance(classification, list):
        classifications = classification

    for ghs_class in classifications:
        normalized = _normalize_ghs_class(str(ghs_class))
        if any(cat in normalized for cat in MANDATORY_DISCLOSURE_CATEGORIES):
            return True

    return False


def _parse_ld50_from_raw(v: Any) -> Optional[float]:
    """从 raw 中的 LD50/LC50 字符串或数值提取数值，如 '2600 mg/kg' -> 2600"""
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = str(v).strip()
    if not s:
        return None
    m = re.search(r"[\d.]+", s)
    if m:
        try:
            return float(m.group())
        except ValueError:
            pass
    return None


def _has_physical_hazard_from_raw(
    raw_data: Optional[Dict[str, Any]],
    classification: List[str],
    formula_context: Optional[Dict[str, Any]] = None,
) -> bool:
    """
    GHS 物理危害：闪点<60°C 或 氧化剂/自反应物质。

    水溶液环境（formula_context.is_aqueous）下，不因纯物质闪点 < 60°C、
    Flam. 或 Oxid. 分类单独触发物理危害判危；自反应/有机过氧化物仍保留。
    """
    aqueous = bool(formula_context and formula_context.get("is_aqueous"))

    if raw_data and not aqueous:
        fp = raw_data.get("flash_point")
        if fp is not None:
            try:
                fp_val = float(fp)
                if fp_val < 60:
                    return True
            except (TypeError, ValueError):
                pass

    self_react = ["SELF-REACT", "SELFREACT", "有机过氧化物"]
    oxid_patterns = ["OXID", "氧化"]
    flam_patterns = ["FLAM", "易燃"]
    for ghs_class in classification:
        c = _ghs_class_upper(ghs_class)
        if any(k in c for k in self_react) or "有机过氧化物" in (ghs_class or ""):
            return True
        if not aqueous and any(k in c for k in oxid_patterns + flam_patterns):
            return True
        if not aqueous and any(k in (ghs_class or "") for k in ("氧化", "易燃")):
            return True
    return False


def _has_health_hazard_from_raw(raw_data: Optional[Dict[str, Any]], h_statements: List[str]) -> bool:
    """GHS 健康危害：LD50->ATE<2000(H300-H302)、皮肤/眼睛腐蚀(H314/H318)、CMR(H340/H350/H360)"""
    cmr_h = {"H340", "H350", "H360", "H350I", "H360D", "H360F", "H360FD", "H360DF", "H360FD"}
    skin_eye_h = {"H314", "H318"}
    acute_h = {"H300", "H301", "H302"}
    h_set = _normalized_h_set(h_statements)
    if h_set & cmr_h:
        return True
    if h_set & skin_eye_h:
        return True
    if h_set & acute_h:
        return True
    if raw_data:
        for key in ("ld50_oral", "ld50_dermal"):
            v = raw_data.get(key)
            ld50 = _parse_ld50_from_raw(v)
            if ld50 is not None and ld50 <= 2000:
                return True
        v = raw_data.get("lc50_inhalation")
        lc50 = _parse_ld50_from_raw(v)
        if lc50 is not None and lc50 <= 20:
            return True
    return False


def _has_env_hazard_from_raw(raw_data: Optional[Dict[str, Any]], classification: List[str]) -> bool:
    """GHS 环境危害：LC50/EC50 < 100 mg/L (H400-H413) 或 Aquatic Acute/Chronic 1"""
    for ghs_class in classification:
        c = _ghs_class_upper(ghs_class)
        if "AQUATIC ACUTE 1" in c or "AQUATIC CHRONIC 1" in c:
            return True
        if "危害水生环境-急性危害,类别 1" in ghs_class or "危害水生环境-长期危害,类别 1" in ghs_class:
            return True
    if raw_data:
        for key in ("fish", "daphnia", "algae"):
            arr = raw_data.get(key)
            if isinstance(arr, list):
                for rec in arr:
                    if isinstance(rec, dict):
                        val = rec.get("value") or rec.get("Value")
                        n = _parse_ld50_from_raw(val)
                        if n is not None and n < 100:
                            return True
    return False


def determine_ingredient_hazard_status(
    cas: Optional[str],
    name: Optional[str],
    name_cn: Optional[str],
    mass_percent: float,
    ghs_classification: List[str] | Dict[str, bool] | None = None,
    h_statements: List[str] | None = None,
    p_statements: List[str] | None = None,
    echa_clp_data: Optional[Dict[str, Any]] = None,
    raw_data: Optional[Dict[str, Any]] = None,
    offline_mode: bool = False,
    formula_context: Optional[Dict[str, Any]] = None,
) -> IngredientHazardStatus:
    """
    判定成分是否为危险成分

    优先级：
    0. 本地危险化学品信息表（hazard_category 非空时判危）
    1. 显著危害 H 码或高危害 GHS 分类
    2. 仅低危害 STOT/刺激类 → 非危
    3. GHS cut-off / 强制披露 / 物化健康环境危害

    formula_context: 可选配方上下文，如 {"is_aqueous": True}，
    水溶液中溶质不因纯物质闪点单独判为物理危害。
    """
    status = IngredientHazardStatus(
        cas=cas,
        name=name,
        name_cn=name_cn,
        mass_percent=mass_percent,
    )

    # 0️⃣ 本地危险化学品信息表（需有 hazard_category）
    if _CHEMICAL_DB_AVAILABLE and ChemicalDatabase:
        try:
            db = ChemicalDatabase()
            identifier = cas or name or name_cn
            if identifier:
                chem = db.lookup_chemical(str(identifier).strip())
                if chem:
                    hazard_cat = (chem.get("hazard_category") or "").strip()
                    if hazard_cat:
                        status.is_hazardous = True
                        status.reason = "在本地危险化学品信息表中"
                        status.classification = [hazard_cat]
                        return status
        except Exception:
            pass

    if ghs_classification is None:
        ghs_classification = []

    if echa_clp_data:
        if not ghs_classification:
            echa_classification = echa_clp_data.get("ghs_classification_list", [])
            if echa_classification:
                ghs_classification = echa_classification
        if not h_statements:
            echa_h = echa_clp_data.get("h_codes", [])
            if echa_h:
                h_statements = echa_h
        if not p_statements:
            echa_p = echa_clp_data.get("p_codes", [])
            if echa_p:
                p_statements = echa_p

    if isinstance(ghs_classification, dict):
        status.classification = [k for k, v in ghs_classification.items() if v]
    elif isinstance(ghs_classification, list):
        status.classification = [str(c) for c in ghs_classification if c]
    else:
        status.classification = []

    status.h_statements = [str(h) for h in (h_statements or []) if h and str(h).strip()]
    status.p_statements = [str(p) for p in (p_statements or []) if p and str(p).strip()]

    h_set = _normalized_h_set(status.h_statements)
    reasons: List[str] = []

    # 离线 fallback
    if cas and cas.strip() in KNOWN_HAZARDOUS_CAS:
        if not status.classification and not h_set:
            status.is_hazardous = True
            reasons.append("CAS号在已知危险化学品列表中")

    # 显著 H 码
    if _has_significant_h_codes(h_set):
        status.is_hazardous = True
        reasons.append("存在显著危害H语句")

    # 高危害 GHS 分类
    if _has_high_tier_ghs(status.classification):
        status.is_hazardous = True
        reasons.append("存在高危害GHS/CLP分类")

    # 仅低危害 STOT/刺激类 → 非危（即使浓度高）
    if not status.is_hazardous and _is_low_tier_only(status.classification, h_set):
        status.reason = "仅含低危害STOT/刺激类分类，不构成危险化学品"
        return status

    # cut-off
    if _meets_cutoff_limit(status.classification, mass_percent):
        status.is_hazardous = True
        reasons.append(f"浓度({mass_percent}%)超过GHS cut-off限制")

    if _is_mandatory_disclosure(status.classification):
        status.is_hazardous = True
        reasons.append("属于法规强制披露物质")

    if _has_physical_hazard_from_raw(raw_data, status.classification, formula_context=formula_context):
        status.is_hazardous = True
        reasons.append("GHS物理危害(闪点<60°C或氧化剂等)")

    if _has_health_hazard_from_raw(raw_data, status.h_statements):
        status.is_hazardous = True
        reasons.append("GHS健康危害(LD50/ATE或皮肤腐蚀/CMR)")

    if _has_env_hazard_from_raw(raw_data, status.classification):
        status.is_hazardous = True
        reasons.append("GHS环境危害(Aquatic)")

    status.reason = "; ".join(reasons) if reasons else (
        "因离线模式，仅基于本地名录判定，未进行在线毒理库检索" if offline_mode else "无危险分类"
    )

    return status


def classify_ingredients_batch(
    ingredients: List[Dict[str, Any]],
    echa_clp_data_map: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, List[IngredientHazardStatus]]:
    """
    批量判定成分危险状态

    输入：
        ingredients: 成分列表，每个元素包含 cas, name, name_cn, mass_percent,
                     ghs_classification, h_statements, p_statements
        echa_clp_data_map: CAS -> ECHA CLP 数据的映射

    输出：
        {
            "hazardous": [IngredientHazardStatus, ...],
            "non_hazardous": [IngredientHazardStatus, ...]
        }
    """
    hazardous = []
    non_hazardous = []

    echa_map = echa_clp_data_map or {}

    def _safe_mass(v: Any) -> float:
        if v is None:
            return 0.0
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
        s = str(v).strip().replace("%", "").strip()
        if not s:
            return 0.0
        try:
            return float(s)
        except (TypeError, ValueError):
            return 0.0

    for ing in ingredients:
        cas = ing.get("cas")
        name = ing.get("name") or ing.get("name_en")
        name_cn = ing.get("name_cn")
        mass_percent = _safe_mass(ing.get("mass_percent"))
        ghs_classification = ing.get("ghs_classification")
        h_statements = ing.get("h_statements", [])
        p_statements = ing.get("p_statements", [])

        echa_data = echa_map.get(cas) if cas else None

        status = determine_ingredient_hazard_status(
            cas=cas,
            name=name,
            name_cn=name_cn,
            mass_percent=mass_percent,
            ghs_classification=ghs_classification,
            h_statements=h_statements,
            p_statements=p_statements,
            echa_clp_data=echa_data,
        )

        if status.is_hazardous:
            hazardous.append(status)
        else:
            non_hazardous.append(status)

    return {
        "hazardous": hazardous,
        "non_hazardous": non_hazardous,
    }
