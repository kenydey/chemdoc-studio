"""Standalone tests for services/formula_sync.py (no Odoo needed).

Run: python3 tests_standalone/test_formula_sync.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "chemdoc_studio"))
from services import formula_sync as fs  # noqa: E402


def test_validate_total():
    assert fs.validate_total([60, 40]) == (True, 100.0, 0.0)
    assert fs.validate_total([60, 39.95])[0] is True       # within 0.1
    assert fs.validate_total([60, 39.8])[0] is False       # diff -0.2 blocked
    assert fs.validate_total([110])[0] is False
    ok, total, diff = fs.validate_total([50, 40])
    assert (ok, total, diff) == (False, 90.0, -10.0)


def test_conversion_roundtrip():
    assert fs.percent_to_qty(25, 100) == 25.0
    assert fs.percent_to_qty(25, 200) == 50.0
    assert fs.qty_to_percent(50, 200) == 25.0
    for pct in (0.1, 33.3333, 99.9):
        assert abs(fs.qty_to_percent(fs.percent_to_qty(pct, 100), 100) - pct) < 1e-6


def test_plan_formula_to_bom():
    formula = [{"key": 1, "percent": 60}, {"key": 2, "percent": 40}]
    plan = fs.plan_formula_to_bom(formula, [], 100)
    assert plan["create"] == [{"key": 1, "qty": 60.0, "percent": 60},
                              {"key": 2, "qty": 40.0, "percent": 40}]
    bom = [{"key": 1, "qty": 60.0, "id": 11}, {"key": 3, "qty": 5.0, "id": 13}]
    plan = fs.plan_formula_to_bom(formula, bom, 100)
    assert plan["create"] == [{"key": 2, "qty": 40.0, "percent": 40}]
    assert plan["update"] == []
    assert plan["delete"] == [13]
    bom[0]["qty"] = 55.0
    plan = fs.plan_formula_to_bom(formula, bom, 100)
    assert plan["update"] == [{"id": 11, "key": 1, "qty": 60.0, "percent": 60}]


def test_plan_bom_to_formula():
    bom = [{"key": 1, "qty": 70.0}, {"key": 2, "qty": 30.0}]
    formula = [{"key": 1, "percent": 60, "id": 21},
               {"key": None, "percent": 5, "id": 22}]  # placeholder untouched
    plan = fs.plan_bom_to_formula(bom, formula, 100)
    assert plan["update"] == [{"id": 21, "key": 1, "percent": 70.0}]
    assert plan["create"] == [{"key": 2, "percent": 30.0}]
    assert plan["delete"] == []
    plan = fs.plan_bom_to_formula([{"key": 1, "qty": 100.0}], formula, 100)
    assert plan["delete"] == []  # key 2 not in formula; placeholder kept


def test_bidirectional_consistency():
    # formula -> BOM -> formula is identity at base 100 and base 250
    formula = [{"key": 1, "percent": 62.5}, {"key": 2, "percent": 37.5}]
    for base in (100, 250):
        plan = fs.plan_formula_to_bom(formula, [], base)
        bom = [{"key": c["key"], "qty": c["qty"]} for c in plan["create"]]
        back = fs.plan_bom_to_formula(
            bom, [{"key": f["key"], "percent": f["percent"], "id": i}
                  for i, f in enumerate(formula)], base)
        assert back == {"create": [], "update": [], "delete": []}


def test_fingerprint():
    a = fs.formula_fingerprint([(1, 60), (2, 40)])
    assert a == fs.formula_fingerprint([(2, 40), (1, 60)])   # order-insensitive
    assert a != fs.formula_fingerprint([(1, 61), (2, 39)])   # change detected
    assert a != fs.formula_fingerprint([(1, 60), (3, 40)])   # component swap


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all formula_sync tests passed")
