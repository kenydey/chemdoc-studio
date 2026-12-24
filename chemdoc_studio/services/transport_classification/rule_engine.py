# -*- coding: utf-8 -*-
"""可审计的运输规则表达式引擎。

规则 JSON 使用少量三值逻辑运算符：
- all / any / not
- 叶子条件：{field, op, value}
- op: eq, ne, lt, le, gt, ge, in, exists, missing, truthy

缺字段时返回 None（未知），不把缺失当成 False；规则只有明确为 True 才匹配。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent.parent
RULES_PATH = BASE_DIR / "data" / "adr_2025_transport_rules.json"


@lru_cache(maxsize=1)
def _load() -> Dict[str, Any]:
    if not RULES_PATH.exists():
        return {}
    try:
        data = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _leaf(condition: Dict[str, Any], inputs: Dict[str, Any]) -> Optional[bool]:
    field = str(condition.get("field") or "")
    op = str(condition.get("op") or "eq").lower()
    if field not in inputs:
        return None
    value = inputs.get(field)
    if op == "exists":
        return value not in (None, "")
    if op == "missing":
        return value in (None, "")
    if value is None:
        return None
    target = condition.get("value")
    try:
        if op == "eq":
            return value == target
        if op == "ne":
            return value != target
        if op == "lt":
            return float(value) < float(target)
        if op == "le":
            return float(value) <= float(target)
        if op == "gt":
            return float(value) > float(target)
        if op == "ge":
            return float(value) >= float(target)
        if op == "in":
            return value in (target or [])
        if op == "truthy":
            return bool(value)
    except (TypeError, ValueError):
        return None
    return None


def evaluate(condition: Any, inputs: Dict[str, Any]) -> Optional[bool]:
    if not isinstance(condition, dict):
        return None
    if "all" in condition:
        results = [evaluate(c, inputs) for c in condition.get("all") or []]
        if any(r is False for r in results):
            return False
        if any(r is None for r in results):
            return None
        return True
    if "any" in condition:
        results = [evaluate(c, inputs) for c in condition.get("any") or []]
        if any(r is True for r in results):
            return True
        if any(r is None for r in results):
            return None
        return False
    if "not" in condition:
        result = evaluate(condition.get("not"), inputs)
        return None if result is None else not result
    return _leaf(condition, inputs)


def _missing_field(condition: Any, inputs: Dict[str, Any]) -> List[str]:
    if not isinstance(condition, dict):
        return []
    if "all" in condition:
        out = []
        for c in condition.get("all") or []:
            out.extend(_missing_field(c, inputs))
        return out
    if "any" in condition:
        out = []
        for c in condition.get("any") or []:
            out.extend(_missing_field(c, inputs))
        return out
    if "not" in condition:
        return _missing_field(condition.get("not"), inputs)
    field = str(condition.get("field") or "")
    return [field] if field and field not in inputs else []


def match_rules(inputs: Dict[str, Any]) -> List[Dict[str, Any]]:
    rules = _load().get("rules") or []
    matches: List[Dict[str, Any]] = []
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        result = evaluate(rule.get("when"), inputs)
        if result is not True:
            continue
        then = rule.get("then") or {}
        matches.append({
            "rule_id": str(rule.get("rule_id") or ""),
            "hazard_class": str(then.get("hazard_class") or ""),
            "pg": str(then.get("pg") or ""),
            "un": str(then.get("un") or ""),
            "psn": str(then.get("psn") or ""),
            "status": str(rule.get("status") or "provisional"),
            "source": str(rule.get("source") or ""),
            "basis": str(rule.get("basis") or ""),
            "assumptions": list(rule.get("assumptions") or []),
            "inputs": {k: inputs.get(k) for k in (rule.get("inputs") or [])},
            "required_missing": [],
        })
    return matches


def missing_requirements(inputs: Dict[str, Any]) -> List[str]:
    fields: List[str] = []
    for rule in _load().get("rules") or []:
        if not isinstance(rule, dict):
            continue
        for f in rule.get("requires") or []:
            if f not in inputs or inputs.get(f) in (None, ""):
                if f not in fields:
                    fields.append(f)
    return fields


def summary_text() -> str:
    rules = _load().get("rules") or []
    return "\n".join([
        "ADR 2025 运输规则表达式",
        f"规则数：{len(rules)}",
        f"涉及类别：{', '.join(sorted({str(r.get('hazard_class') or '') for r in rules if isinstance(r, dict)}))}",
    ])


__all__ = ["evaluate", "match_rules", "missing_requirements", "summary_text"]
