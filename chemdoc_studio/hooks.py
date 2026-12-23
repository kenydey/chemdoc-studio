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
    import_retrieval_data(env)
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


def import_retrieval_data(env):
    """Import bundled OEL/DNEL/PNEC/transport rows (idempotent).

    Only missing keys are created, so manual corrections in the ORM
    survive module upgrades. Returns {model: created_count}.
    """
    from .services import retrieval_data

    specs = [
        ("chemical.oel", "oel.json.gz",
         lambda r: (r["cas"], r["source"], r["limit_type"], r["value"])),
        ("chemical.exposure", "exposure.json.gz",
         lambda r: (r["cas"], r["kind"], r["detail"], r["value"])),
        ("chemical.transport", "transport.json.gz",
         lambda r: (r["mode"], r["un_number"], r["name_en"],
                    r["packing_group"])),
    ]
    created = {}
    for model_name, dataset, key_of in specs:
        payload = retrieval_data.load_dataset(dataset)
        Model = env[model_name].sudo()
        existing = {key_of({f: rec[f] for f in payload["fields"]})
                    for rec in Model.search([])}
        to_create = [r for r in payload["rows"] if key_of(r) not in existing]
        for i in range(0, len(to_create), 5000):
            Model.create(to_create[i:i + 5000])
        created[model_name] = len(to_create)
        _logger.info("ChemDoc Studio: %s +%s rows (dataset %s)",
                     model_name, len(to_create), dataset)
    return created
