# -*- coding: utf-8 -*-
"""GB 6944-2025 表 1 危险性先后顺序查表。

数据来源：chemical_database/gb6944_2025.json 的 precedence.matrix
（由 precedence.table_html 结构化而来）。仅覆盖表中列出的类别/项别组合；
未覆盖组合返回 None，由调用方保留暂定/人工确认状态。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

_PATH = Path(__file__).resolve().parent.parent / "data" / "gb6944_2025.json"

_ROUTE_MAP = {"oral": "经口", "dermal": "经皮", "inhalation": "吸入"}
_STATE_MAP = {"liquid": "液体", "solid": "固体"}


@lru_cache(maxsize=1)
def _matrix() -> Dict[str, Any]:
    try:
        data = json.loads(_PATH.read_text(encoding="utf-8"))
        return (data.get("precedence") or {}).get("matrix") or {}
    except (OSError, json.JSONDecodeError):
        return {}


def _norm_pg(pg: Any) -> str:
    return str(pg or "").strip().upper().replace("$", "").replace("^", "")


def _norm_route(route: Any) -> str:
    s = str(route or "").strip()
    return _ROUTE_MAP.get(s.lower(), s)


def _find_row(primary_class: str, primary_pg: str, route: str) -> Optional[Dict[str, Any]]:
    rows = _matrix().get("rows") or []
    candidates: List[Dict[str, Any]] = []
    for row in rows:
        if str(row.get("class") or "") != str(primary_class):
            continue
        if _norm_pg(row.get("pg")) != _norm_pg(primary_pg):
            continue
        candidates.append(row)
    if not candidates:
        return None
    if str(primary_class) != "6.1":
        return candidates[0]
    if route:
        for row in candidates:
            if str(row.get("route_or_state") or "") == route:
                return row
    # 未提供/无法匹配途径时，宁可返回 None，不用错误途径冒充结论。
    return None


def _find_col(secondary_class: str, secondary_pg: str, route: str, state: str) -> Optional[int]:
    cols = _matrix().get("columns") or []
    for i, col in enumerate(cols):
        if str(col.get("class") or "") != str(secondary_class):
            continue
        if str(secondary_class) in ("4.2", "4.3"):
            return i
        if str(secondary_class) == "6.1":
            if _norm_pg(col.get("pg")) != _norm_pg(secondary_pg):
                continue
            if route and str(col.get("route_or_state") or "") != route:
                continue
            return i
        if str(secondary_class) == "8":
            if _norm_pg(col.get("pg")) != _norm_pg(secondary_pg):
                continue
            if state and str(col.get("route_or_state") or "") != state:
                continue
            return i
        if _norm_pg(col.get("pg")) == _norm_pg(secondary_pg):
            return i
    return None


def resolve_precedence(
    primary_class: str,
    primary_pg: str = "",
    secondary_class: str = "",
    secondary_pg: str = "",
    *,
    route: str = "",
    state: str = "",
) -> Optional[str]:
    """返回表 1 规定的优先类别；无法查表返回 None。"""
    if not primary_class or not secondary_class:
        return None
    state = _STATE_MAP.get(str(state or "").strip().lower(), str(state or "").strip())
    row = _find_row(str(primary_class), str(primary_pg), _norm_route(route))
    if row is None:
        return None
    col_idx = _find_col(str(secondary_class), str(secondary_pg), _norm_route(route), state)
    if col_idx is None:
        return None
    values = row.get("values") or []
    if col_idx >= len(values):
        return None
    value = str(values[col_idx] or "").strip()
    if not value or value in ("-", "—"):
        return None
    return value.split("^")[0]


__all__ = ["resolve_precedence"]
