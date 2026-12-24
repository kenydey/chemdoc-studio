# -*- coding: utf-8 -*-
"""
运输信息数据补全器（TransportDataFetcher）

目标：为运输分类计算补全关键输入字段：
- 闪点 flash_point (°C)
- 初沸点 boiling_point (°C)
- 经口 LD50 ld50_oral (mg/kg)

优先来源：
1) per_ingredient_data 中 raw（来自 retrieve_for_msds 的结构化字段）
2) 若缺失，尝试通过 PubChem-MCP 客户端补全（可选，失败不阻塞）
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple


def _safe_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        try:
            return float(v)
        except Exception:
            return None
    s = str(v).strip()
    if not s:
        return None
    try:
        return float(s)
    except Exception:
        return None


_RE_NUM = re.compile(r"(-?\d+(?:\.\d+)?)")


def parse_temperature_to_c(value: Any) -> Optional[float]:
    """
    解析温度到摄氏度（°C）。
    支持示例：12, "12", "12 C", "12°C", "54 F", "54°F", "Flash point: 12 deg C"
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s:
        return None
    m = _RE_NUM.search(s)
    if not m:
        return None
    num = float(m.group(1))
    s_low = s.lower()
    # 华氏度：只认显式单位，不能用裸 " f" 子串（flash point / for / from）。
    if re.search(r"(?:°\s*f\b|\bdeg(?:ree)?s?\s*f\b|\bfahrenheit\b|\d\s*f\b)", s_low):
        return round((num - 32.0) * 5.0 / 9.0, 2)
    # 默认摄氏度
    return round(num, 2)


def parse_ld50_mgkg(value: Any) -> Optional[float]:
    """
    从 'LD50 1234 mg/kg' 等文本解析 LD50 (mg/kg)。
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s:
        return None
    # 不等式/范围无法还原为确定 LD50，不用首个数冒充。
    if re.search(r"(?:^|[\s(])(?:[<>≤≥]=?|约|大约)", s) or re.search(r"\d\s*[-~–—]\s*\d", s):
        return None
    # g/kg 必须优先识别，避免被当作 mg/kg 或取首数。
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:g/kg|g\s*kg[-_]?1|g\.kg)", s, re.I)
    if m:
        return float(m.group(1)) * 1000.0
    # 匹配 mg/kg
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:mg/kg|mg\s*kg[-_]?1|mg\.kg)", s, re.I)
    if m:
        return float(m.group(1))
    # 无法确认单位：不取首个数。
    return None


class TransportDataFetcher:
    """
    运输数据补全器。输入 per_ingredient_data[i]['raw'] / ['section2'] 等，
    输出 enriched dict，至少包含 flash_point_c / boiling_point_c / ld50_oral_mgkg。
    """

    def __init__(self) -> None:
        # 可选：PubChem-MCP（若不可用则为 None）
        try:
            from src.pubchem_mcp_client import fetch_pubchem_mcp, pubchem_result_to_dict

            self._fetch_pubchem_mcp = fetch_pubchem_mcp
            self._pubchem_result_to_dict = pubchem_result_to_dict
            self._pubchem_available = True
        except Exception:
            self._fetch_pubchem_mcp = None
            self._pubchem_result_to_dict = None
            self._pubchem_available = False

    def enrich_component(
        self,
        identifier: str,
        raw: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        对单个成分补全运输分类需要的字段。
        """
        out: Dict[str, Any] = dict(raw or {})

        # 兼容旧键与规范 *_c/*_mgkg 键；不能读不到时用 None 覆盖已有规范值。
        fp = out.get("flash_point") if out.get("flash_point") is not None else out.get("flash_point_c")
        bp = out.get("boiling_point") if out.get("boiling_point") is not None else out.get("boiling_point_c")
        ld50 = (out.get("ld50_oral") if out.get("ld50_oral") is not None
                else out.get("ld50_oral_mgkg") if out.get("ld50_oral_mgkg") is not None
                else out.get("oral_ld50"))

        fp_c = parse_temperature_to_c(fp)
        bp_c = parse_temperature_to_c(bp)
        ld50_mgkg = parse_ld50_mgkg(ld50)

        # 如缺失，尝试 PubChem-MCP 补全（不强制）
        if self._pubchem_available and self._fetch_pubchem_mcp and (fp_c is None or bp_c is None or ld50_mgkg is None):
            try:
                res = self._fetch_pubchem_mcp((identifier or "").strip())
                if res is not None and self._pubchem_result_to_dict:
                    d = self._pubchem_result_to_dict(res)
                elif isinstance(res, dict):
                    d = res
                else:
                    d = {}
                if fp_c is None:
                    fp_c = parse_temperature_to_c(d.get("flash_point"))
                if bp_c is None:
                    bp_c = parse_temperature_to_c(d.get("boiling_point"))
                if ld50_mgkg is None:
                    ld50_mgkg = parse_ld50_mgkg(d.get("ld50_oral"))
            except Exception:
                pass

        if fp_c is not None:
            out["flash_point_c"] = fp_c
        elif "flash_point_c" not in out:
            out["flash_point_c"] = None
        if bp_c is not None:
            out["boiling_point_c"] = bp_c
        elif "boiling_point_c" not in out:
            out["boiling_point_c"] = None
        if ld50_mgkg is not None:
            out["ld50_oral_mgkg"] = ld50_mgkg
        elif "ld50_oral_mgkg" not in out:
            out["ld50_oral_mgkg"] = None
        return out

