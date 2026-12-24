# -*- coding: utf-8 -*-
"""Auto-retrieval facade (foundation for the MSDS-Generator style wizard).

This module keeps the retrieval output structured so a future Odoo wizard can
preview/confirm it before writing an MSDS, while existing generation code keeps
receiving the same enrichment dictionary.

Structure (matching MSDS-Generator's review workflow):
- oel_rows / oel_table_rows: valid OEL rows (no blank placeholders)
- exposure_rows / exposure_table_rows: DNEL / PNEC rows
- acute_toxicity / ecotoxicity / transport
- pending_items: explicit gaps for review
"""
from __future__ import annotations

from . import enrichment


def build_retrieval_preview(components, assessment, options=None):
    """Run enrichment and return structured preview + counts for review."""
    enriched = enrichment.enrich_components(components, assessment, options=options)
    oel_rows = enriched.get("oel_table_rows") or []
    exposure_rows = enriched.get("exposure_table_rows") or []
    summary = {
        "component_count": len(components or []),
        "oel_row_count": len(oel_rows),
        "exposure_row_count": len(exposure_rows),
        "pending_count": len(enriched.get("pending_items") or []),
        "oel_conflict_count": len(enriched.get("oel_conflict_notes") or []),
        "has_transport": bool(enriched.get("transport")),
    }
    result = dict(enriched)
    result["retrieval_summary"] = summary
    return result
