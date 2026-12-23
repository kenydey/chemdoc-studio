import gzip
import json
import logging
import os
import time

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Import bundled substance database (131,587 rows) in batches."""
    path = os.path.join(os.path.dirname(__file__), "data", "substances.json.gz")
    start = time.time()
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        payload = json.load(fh)
    fields = payload["fields"]
    rows = [dict(zip(fields, r)) for r in payload["rows"]]
    Substance = env["chemical.substance"].sudo()
    existing = set(Substance.search([]).mapped("cas"))
    to_create = [dict(r, source="local") for r in rows if r["cas"] not in existing]
    batch = 5000
    for i in range(0, len(to_create), batch):
        Substance.create(to_create[i:i + batch])
    _logger.info("ChemDoc Studio: imported %s substances in %.1fs",
                 len(to_create), time.time() - start)
    # Optional trigram indexes for substring search (degrade gracefully).
    try:
        env.cr.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        for col in ("name_zh", "name_en"):
            env.cr.execute(
                "CREATE INDEX IF NOT EXISTS chemical_substance_%s_trgm_idx "
                "ON chemical_substance USING gin (%s gin_trgm_ops)" % (col, col))
    except Exception:  # noqa: BLE001
        _logger.warning("ChemDoc Studio: pg_trgm unavailable, substring search "
                        "falls back to sequential scan with ILIKE")
