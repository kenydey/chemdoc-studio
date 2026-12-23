# -*- coding: utf-8 -*-
"""COA verdict logic (batch 3, plan sec. 8). Pure functions, Odoo-free.

Numeric spec ranges are parsed and judged automatically; text specs
(e.g. "clear liquid", "符合标准") stay pending for manual judgement.
Nothing is guessed: unparseable spec or result -> 'pending'.
"""
import re

_NUM = r"[-+]?\d+(?:\.\d+)?"
_RANGE_RE = re.compile(r"^\s*(%s)\s*(?:~|-|–|—|to)\s*(%s)\s*%%?\s*$" % (_NUM, _NUM),
                       re.IGNORECASE)
_CMP_RE = re.compile(
    r"^\s*(<=|>=|<|>|≤|≥|max\.?|min\.?|不大于|不小于|不超过|不低于)\s*(%s)\s*%%?\s*$"
    % _NUM, re.IGNORECASE)
_SUFFIX_RE = re.compile(r"^\s*(%s)\s*%%?\s*(max\.?|min\.?|maximum|minimum)\s*$"
                        % _NUM, re.IGNORECASE)
_RESULT_RE = re.compile(r"^\s*(%s)\s*%%?\s*$" % _NUM)


def parse_spec(spec):
    """Return ('range', lo, hi) / ('max', v) / ('min', v) / None (text)."""
    text = (spec or "").strip()
    if not text:
        return None
    m = _RANGE_RE.match(text)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        return ("range", min(lo, hi), max(lo, hi))
    m = _CMP_RE.match(text)
    if m:
        op, val = m.group(1).lower(), float(m.group(2))
        if op in ("<=", "≤", "max", "max.", "不大于", "不超过"):
            return ("max", val)
        if op in (">=", "≥", "min", "min.", "不小于", "不低于"):
            return ("min", val)
        # strict < / > treated as inclusive bounds at reported precision
        return ("max", val) if op == "<" else ("min", val)
    m = _SUFFIX_RE.match(text)
    if m:
        val = float(m.group(1))
        return ("max", val) if m.group(2).lower().startswith("max") \
            else ("min", val)
    return None


def parse_result(result):
    """Numeric result value or None for text/empty results."""
    m = _RESULT_RE.match((result or "").strip())
    return float(m.group(1)) if m else None


def judge_line(spec, result, manual_verdict=None):
    """'pass' / 'fail' / 'pending' for one COA line.

    Manual verdict (text specs) wins when given; numeric spec + numeric
    result auto-judges; anything else stays pending.
    """
    if manual_verdict in ("pass", "fail"):
        return manual_verdict
    parsed, value = parse_spec(spec), parse_result(result)
    if parsed is None or value is None:
        return "pending"
    if parsed[0] == "range":
        return "pass" if parsed[1] <= value <= parsed[2] else "fail"
    if parsed[0] == "max":
        return "pass" if value <= parsed[1] else "fail"
    return "pass" if value >= parsed[1] else "fail"


def overall_verdict(verdicts):
    """Document verdict: any fail -> fail; any pending/empty -> pending."""
    verdicts = list(verdicts or [])
    if not verdicts or "pending" in verdicts:
        return "pending"
    return "fail" if "fail" in verdicts else "pass"


def publishable(verdicts):
    """Publish gate: at least one line and every line judged.

    A failing COA may still be published (it is the batch record);
    an unjudged one may not.
    """
    verdicts = list(verdicts or [])
    return bool(verdicts) and "pending" not in verdicts
