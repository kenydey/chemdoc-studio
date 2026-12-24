# -*- coding: utf-8 -*-
"""JT/T 617.2/4/5/7 规则查询服务。"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_PATH = _DATA_DIR / "jtt617_rules_2018.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not DATA_PATH.exists():
        return {}
    try:
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def packaging_instruction(code: str) -> str:
    code = str(code or "").strip().upper()
    if not code:
        return ""
    entries = (_load().get("parts") or {}).get("617.4", {}).get("packaging_instructions") or {}
    # 优先直接匹配；JT3 常见字段可能包含多个代码（如 P002IBC08）。
    candidates = [code]
    found = re.findall(r"(?:^|[^A-Z0-9])(P\d{3}|IBC\d{3}|LP\d{3}|PP\d+|MP\d+|OP\d+)(?![A-Z0-9])", code)
    for c in found:
        if c not in candidates:
            candidates.append(c)
    # 代码可能没有分隔符，做一次包含匹配。
    if not found:
        for c in entries:
            if c in code:
                candidates.append(c)
    parts = []
    for c in candidates:
        entry = entries.get(c)
        if not entry:
            continue
        texts = entry.get("texts") or []
        if texts:
            parts.append(f"{c}: {texts[0]}")
    return "\n".join(parts)


def hazard_id_meaning(code: str) -> str:
    code = str(code or "").strip().upper()
    if not code:
        return ""
    mapping = (_load().get("parts") or {}).get("617.5", {}).get("hazard_identification_numbers") or {}
    if code in mapping:
        return str(mapping[code])
    # 识别号可能带前导 X 或空白。
    for key, value in mapping.items():
        if key.upper() == code:
            return str(value)
    return ""


def tunnel_restriction(code: str) -> str:
    raw = str(code or "").strip().upper()
    if not raw:
        return ""
    mapping = (_load().get("parts") or {}).get("617.7", {}).get("tunnel_restrictions") or {}
    if raw in mapping:
        return str(mapping[raw])
    # JT3 运输类别字段形如 1(C/E) 或 2(D/E)
    m = re.search(r"\(([^)]+)\)", raw)
    if m:
        token = m.group(1).strip()
        if token in mapping:
            return str(mapping[token])
    return ""


def class3_pg(flash_point: Optional[float], boiling_point: Optional[float]) -> str:
    """按 JT/T 617.2 第 3 类表给出包装类别。"""
    if boiling_point is not None and boiling_point <= 35:
        return "I"
    if flash_point is None:
        return ""
    if flash_point < 23:
        return "II"
    if 23 <= flash_point <= 60:
        return "III"
    return ""


def class1_compatibility_group(classification_code: str) -> str:
    """返回 JT/T 617.2 配装组代码（取分类代码末尾字母，如 1.1D -> D）。"""
    code = str(classification_code or "").strip().upper()
    m = re.search(r"([A-S])$", code)
    if not m:
        return ""
    group = m.group(1)
    rows = (_load().get("parts") or {}).get("617.2", {}).get("class_1_compatibility_groups") or []
    for row in rows:
        if row and str(row[0]).strip().upper() == group:
            return group
    return ""


def toxic_pg(oral: Optional[float] = None, dermal: Optional[float] = None,
             inhalation_dust_mist: Optional[float] = None) -> str:
    """按 JT/T 617.2 急性毒性阈值给包装类别；取最严重可用途径。"""
    values = [v for v in (oral, dermal, inhalation_dust_mist) if isinstance(v, (int, float))]
    if not values:
        return ""
    if ((oral is not None and oral <= 5) or (dermal is not None and dermal <= 50)
            or (inhalation_dust_mist is not None and inhalation_dust_mist <= 0.2)):
        return "I"
    if ((oral is not None and oral <= 50) or (dermal is not None and dermal <= 200)
            or (inhalation_dust_mist is not None and inhalation_dust_mist <= 2)):
        return "II"
    if ((oral is not None and oral <= 300) or (dermal is not None and dermal <= 1000)
            or (inhalation_dust_mist is not None and inhalation_dust_mist <= 4)):
        return "III"
    return ""


def summary_text() -> str:
    parts = _load().get("parts") or {}
    return "\n".join([
        "JT/T 617 规则表：" + ("已加载" if parts else "缺失"),
        f"617.2 分类表：{len((parts.get('617.2') or {}).get('class_3_packing_groups') or [])} 行",
        f"617.4 包装指南：{len((parts.get('617.4') or {}).get('packaging_instructions') or {})} 个代码",
        f"617.5 危险性识别号：{len((parts.get('617.5') or {}).get('hazard_identification_numbers') or {})} 个",
        f"617.7 隧道限制：{len((parts.get('617.7') or {}).get('tunnel_restrictions') or {})} 个",
    ])


__all__ = [
    "packaging_instruction", "hazard_id_meaning", "tunnel_restriction",
    "class3_pg", "class1_compatibility_group", "toxic_pg", "summary_text",
]
