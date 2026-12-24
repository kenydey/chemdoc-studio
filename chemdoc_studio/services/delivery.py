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


def select_published_docs(docs, latest_only=True):
    """Published docs, newest first; optionally all versions."""
    published = [d for d in (docs or []) if d.get("state") == "published"]
    published.sort(key=lambda d: (str(d.get("sort_key") or ""),
                                  d.get("id") or 0), reverse=True)
    return published[:1] if latest_only else published


def plan_package(products, include, latest_only=True):
    """products: [{name, docs:{type:[doc...]}}]; include: set of types.

    Returns (entries, missing): entries [{product,type,doc,filename}],
    missing ["Product: MSDS", ...] for requested-but-absent documents.
    Label has no document record: it is planned when a published MSDS
    exists (label prints only from published MSDS, batch 3.5 rule).
    latest_only=False exports every published version of MSDS/TDS/COA.
    """
    entries, missing = [], []
    for product in products or []:
        name = safe_name(product.get("name"))
        docs = product.get("docs") or {}
        chosen_lists = {t: select_published_docs(docs.get(t), latest_only)
                        for t in ("msds", "coa", "tds")}
        chosen_latest = {t: (chosen_lists[t][:1] or [None])[0]
                         for t in ("msds", "coa", "tds")}
        for dtype in DOC_TYPES:
            if dtype not in include:
                continue
            if dtype == "label":
                if chosen_latest["msds"]:
                    entries.append({"product": product.get("name"),
                                    "type": "label",
                                    "doc": chosen_latest["msds"],
                                    "filename": "%s/%s_GHS_Label.pdf"
                                                % (name, name)})
                else:
                    missing.append("%s: GHS label (no published MSDS)"
                                   % product.get("name"))
                continue
            selected = chosen_lists[dtype]
            if not selected:
                missing.append("%s: %s (no published document)"
                               % (product.get("name"), dtype.upper()))
                continue
            for doc in selected:
                suffix = ("_v%s" % doc["version"]) if doc.get("version") else ""
                if not latest_only:
                    date_txt = str(doc.get("date") or "").replace("-", "")
                    if date_txt:
                        suffix += "_" + date_txt
                entries.append({
                    "product": product.get("name"), "type": dtype,
                    "doc": doc,
                    "filename": "%s/%s_%s%s.pdf"
                                % (name, name, dtype.upper(), suffix)})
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
