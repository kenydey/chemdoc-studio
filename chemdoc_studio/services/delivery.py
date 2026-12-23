# -*- coding: utf-8 -*-
"""Delivery package pure logic (batch 5, plan sec. 14).

Selects the latest PUBLISHED document per type per product, names
files, lists what is missing (never silently skipped) and zips.
Odoo-free for standalone tests; the wizard renders PDFs.
"""
import io
import re
import zipfile

DOC_TYPES = ("msds", "coa", "tds", "label")


def safe_name(text):
    text = re.sub(r"[\\/:*?\"<>|]+", "_", str(text or "")).strip()
    return text or "product"


def select_latest_published(docs):
    """docs: [{id,state,version/date...}] -> latest published or None."""
    published = [d for d in (docs or []) if d.get("state") == "published"]
    if not published:
        return None
    return sorted(published,
                  key=lambda d: (str(d.get("sort_key") or ""), d.get("id") or 0),
                  reverse=True)[0]


def plan_package(products, include):
    """products: [{name, docs:{type:[doc...]}}]; include: set of types.

    Returns (entries, missing): entries [{product,type,doc,filename}],
    missing ["Product: MSDS", ...] for requested-but-absent documents.
    Label has no document record: it is planned when a published MSDS
    exists (label prints only from published MSDS, batch 3.5 rule).
    """
    entries, missing = [], []
    for product in products or []:
        name = safe_name(product.get("name"))
        docs = product.get("docs") or {}
        chosen = {t: select_latest_published(docs.get(t))
                  for t in ("msds", "coa", "tds")}
        for dtype in DOC_TYPES:
            if dtype not in include:
                continue
            if dtype == "label":
                if chosen["msds"]:
                    entries.append({"product": product.get("name"),
                                    "type": "label", "doc": chosen["msds"],
                                    "filename": "%s/%s_GHS_Label.pdf"
                                                % (name, name)})
                else:
                    missing.append("%s: GHS label (no published MSDS)"
                                   % product.get("name"))
                continue
            doc = chosen[dtype]
            if doc:
                suffix = ("_v%s" % doc["version"]) if doc.get("version") else ""
                entries.append({
                    "product": product.get("name"), "type": dtype,
                    "doc": doc,
                    "filename": "%s/%s_%s%s.pdf"
                                % (name, name, dtype.upper(), suffix)})
            else:
                missing.append("%s: %s (no published document)"
                               % (product.get("name"), dtype.upper()))
    return entries, missing


def manifest_text(entries, missing):
    lines = ["ChemDoc Studio delivery package", ""]
    lines += ["- %s" % e["filename"] for e in entries]
    if missing:
        lines += ["", "Missing (not included):"]
        lines += ["- %s" % m for m in missing]
    return "\n".join(lines) + "\n"


def build_zip(files):
    """files: {arcname: bytes} -> zip bytes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(files):
            zf.writestr(name, files[name])
    return buf.getvalue()
