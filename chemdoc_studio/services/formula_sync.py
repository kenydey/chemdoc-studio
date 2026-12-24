"""Pure formula<->BOM synchronisation logic (no Odoo dependency).

Consistency rules (plan section 6, recommended values adopted 2026-12-23):
- formula lines are the master data; the BOM is the production view;
- BOM component qty = percent * base_qty / 100 (base_qty default 100 kg);
- percent total must be 100% within +/-0.1 tolerance, otherwise blocked;
- sync is one-way formula -> BOM; BOM-side edits never write back to the
  formula (and therefore never invalidate MSDS revisions);
- the next formula sync overwrites BOM composition from the formula.
"""

DEFAULT_BASE_QTY = 100.0
TOTAL_TOLERANCE = 0.1


def validate_total(percents, tolerance=TOTAL_TOLERANCE):
    """Return (ok, total, diff). Empty formula is not ok unless no lines."""
    total = round(sum(percents or []), 6)
    diff = round(total - 100.0, 6)
    return (abs(diff) <= tolerance, total, diff)


def percent_to_qty(percent, base_qty=DEFAULT_BASE_QTY):
    return round((percent or 0.0) * (base_qty or DEFAULT_BASE_QTY) / 100.0, 6)


def qty_to_percent(qty, base_qty=DEFAULT_BASE_QTY):
    base = base_qty or DEFAULT_BASE_QTY
    return round((qty or 0.0) * 100.0 / base, 6)


def plan_formula_to_bom(formula_lines, bom_lines, base_qty=DEFAULT_BASE_QTY):
    """Diff formula (master) against BOM lines.

    formula_lines: [{key, percent}] key = raw product template id (hashable),
                   lines without a raw product (substance placeholder) must
                   be filtered by caller and counted separately.
    bom_lines:     [{key, qty, id}] key = raw product template id.
    Returns {create:[{key,qty,percent}], update:[{id,key,qty,percent}],
             delete:[id]}.
    Duplicate keys on either side: first wins, extras on BOM side deleted.
    """
    formula = {}
    for line in formula_lines or []:
        formula.setdefault(line["key"], line)
    bom = {}
    delete = []
    for line in bom_lines or []:
        if line["key"] in bom:
            delete.append(line["id"])
        else:
            bom[line["key"]] = line
    create, update = [], []
    for key, fline in formula.items():
        qty = percent_to_qty(fline["percent"], base_qty)
        if key not in bom:
            create.append({"key": key, "qty": qty, "percent": fline["percent"]})
        elif abs((bom[key].get("qty") or 0.0) - qty) > 1e-9:
            update.append({"id": bom[key]["id"], "key": key, "qty": qty,
                           "percent": fline["percent"]})
    for key, bline in bom.items():
        if key not in formula:
            delete.append(bline["id"])
    return {"create": create, "update": update, "delete": delete}


def plan_bom_to_formula(bom_lines, formula_lines, base_qty=DEFAULT_BASE_QTY):
    """Legacy helper retained for tests; no longer used by the addon.

    Diff BOM lines against formula lines (percent = qty/base*100).

    bom_lines:     [{key, qty}]
    formula_lines: [{key, percent, id}]
    Returns {create:[{key,percent}], update:[{id,key,percent}], delete:[id]}.
    Formula lines whose key is None (substance placeholder, no raw product)
    are never touched by BOM-side sync.
    """
    bom = {}
    for line in bom_lines or []:
        bom.setdefault(line["key"], line)
    formula, delete = {}, []
    for line in formula_lines or []:
        if line.get("key") is None:
            continue
        if line["key"] in formula:
            delete.append(line["id"])
        else:
            formula[line["key"]] = line
    create, update = [], []
    for key, bline in bom.items():
        percent = qty_to_percent(bline["qty"], base_qty)
        if key not in formula:
            create.append({"key": key, "percent": percent})
        elif abs((formula[key].get("percent") or 0.0) - percent) > 1e-9:
            update.append({"id": formula[key]["id"], "key": key,
                           "percent": percent})
    for key, fline in formula.items():
        if key not in bom:
            delete.append(fline["id"])
    return {"create": create, "update": update, "delete": delete}


def formula_fingerprint(lines):
    """Stable fingerprint of composition for MSDS invalidation.

    lines: iterable of (key, percent) where key identifies the component
    (raw product id or CAS). Order-insensitive.
    """
    import hashlib
    parts = sorted("%s:%.4f" % (key, percent or 0.0) for key, percent in lines)
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
