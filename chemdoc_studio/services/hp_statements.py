# -*- coding: utf-8 -*-
"""H/P statement text lookup (Chinese), data bundled in data/hp_statements.json.

Source: MSDS-Generator chemical_database hazard/precaution statements
(origin/main fef7fe1), deduped by code. Combined codes such as
P305+P351+P338 are expanded part by part; unknown codes are kept as-is
and marked, never silently dropped.
"""
import json
import os

_CACHE = None


def _load():
    global _CACHE
    if _CACHE is None:
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                            "data", "hp_statements.json")
        with open(path, encoding="utf-8") as fh:
            _CACHE = json.load(fh)["statements"]
    return _CACHE


def statement_text(code):
    """Chinese text for one code, or '' if unknown."""
    return _load().get((code or "").strip(), "")


def expand_codes(codes):
    """['H225', 'P305+P351+P338'] -> ['H225 高度易燃液体和蒸气', ...].

    Combined P codes join their part texts with '；'. A code with no
    bundled text renders as 'CODE（语句文本待确认）' so the gap is
    visible in the generated MSDS instead of silently blank.
    """
    lines = []
    for code in codes or []:
        code = (code or "").strip()
        if not code:
            continue
        parts = [statement_text(p) for p in code.split("+")]
        if all(parts):
            lines.append("%s %s" % (code, "；".join(parts)))
        else:
            lines.append("%s（语句文本待确认）" % code)
    return lines
