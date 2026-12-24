# -*- coding: utf-8 -*-
"""TDS (technical data sheet) pure logic (batch 5, plan sec. 14).

Content assembly + publish gate, Odoo-free for standalone tests.
A TDS is publishable only with a description and at least one
specification line; missing application/usage/storage are warnings,
never silently invented.
"""
import hashlib
import json

REQUIRED_FIELDS = ("description",)
WARN_FIELDS = ("application", "usage", "storage", "packaging")


def spec_lines_from_coa_template(template_lines):
    """COA template rows -> TDS spec rows (same item/spec/unit/method)."""
    out = []
    for i, line in enumerate(template_lines or []):
        out.append({
            "sequence": line.get("sequence") or (i + 1) * 10,
            "item_name": (line.get("item_name") or "").strip(),
            "spec_range": (line.get("spec_range") or "").strip(),
            "unit": (line.get("unit") or "").strip(),
            "method": (line.get("method") or "").strip(),
        })
    return [r for r in out if r["item_name"]]


def validate_tds(content, spec_lines):
    """Return (errors, warnings); errors block publishing."""
    content = content or {}
    errors, warnings = [], []
    for f in REQUIRED_FIELDS:
        if not str(content.get(f) or "").strip():
            errors.append("TDS %s is required before publishing." % f)
    lines = [l for l in (spec_lines or [])
             if str(l.get("item_name") or "").strip()]
    if not lines:
        errors.append("TDS needs at least one specification line.")
    for l in lines:
        if not str(l.get("spec_range") or "").strip():
            errors.append("Specification missing for item: %s"
                          % l["item_name"])
    for f in WARN_FIELDS:
        if not str(content.get(f) or "").strip():
            warnings.append("TDS %s is empty." % f)
    return errors, warnings


def tds_fingerprint(content, spec_lines, lang):
    payload_data = {
        "content": {k: (content or {}).get(k) or "" for k in
                    ("description", "application", "usage", "storage",
                     "packaging", "shelf_life")},
        "spec": spec_lines or [], "lang": lang or "",
    }
    if (content or {}).get("sections"):
        payload_data["sections"] = content.get("sections")
    payload = json.dumps(payload_data, ensure_ascii=False, sort_keys=True,
                         default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
