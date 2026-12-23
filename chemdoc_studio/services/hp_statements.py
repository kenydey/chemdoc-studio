# -*- coding: utf-8 -*-
"""H/P statement text lookup (zh/en), data bundled in data/hp_statements*.json.

Source: MSDS-Generator chemical_database hazard/precaution statements
(origin/main fef7fe1), deduped by code. Combined codes such as
P305+P351+P338 are expanded part by part; unknown codes are kept as-is
and marked, never silently dropped.
"""
import json
import os

_CACHE = {}


def _load(lang="zh_CN"):
    if lang not in _CACHE:
        fname = "hp_statements_en.json" if lang == "en_US" \
            else "hp_statements.json"
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                            "data", fname)
        with open(path, encoding="utf-8") as fh:
            _CACHE[lang] = json.load(fh)["statements"]
    return _CACHE[lang]


def statement_text(code, lang="zh_CN"):
    """Statement text for one code, or '' if unknown."""
    return _load(lang).get((code or "").strip(), "")


def expand_codes(codes, lang="zh_CN"):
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
        parts = [statement_text(p, lang) for p in code.split("+")]
        if all(parts):
            joiner = "; " if lang == "en_US" else "；"
            lines.append("%s %s" % (code, joiner.join(parts)))
        else:
            mark = "(statement text to be confirmed)" \
                if lang == "en_US" else "（语句文本待确认）"
            lines.append("%s %s" % (code, mark) if lang == "en_US"
                         else "%s%s" % (code, mark))
    return lines
