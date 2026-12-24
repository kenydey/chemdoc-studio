from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    from odoo.addons.chemdoc_studio.hooks import import_retrieval_data
    from odoo.addons.chemdoc_studio.services import retrieval_data
    import_retrieval_data(env)
    rows = retrieval_data.load_dataset("transport.json.gz")["rows"]
    table = env["chemical.transport"].sudo()._table
    params = []
    for row in rows:
        if row.get("mode") not in ("GB12268", "JTT617"):
            continue
        params.append((
            row.get("special_provisions") or "",
            row.get("limited_quantity") or "",
            row.get("excepted_quantity") or "",
            row.get("packaging") or "",
            row.get("special_packaging") or "",
            row.get("tank") or "",
            row.get("tank_special") or "",
            row.get("hazard_id") or "",
            row.get("transport_category") or "",
            row.get("mode"), row.get("un_number") or "",
            row.get("name_en") or "", row.get("packing_group") or "",
        ))
    cr.executemany(
        "UPDATE %s SET special_provisions=%%s, limited_quantity=%%s, "
        "excepted_quantity=%%s, packaging=%%s, special_packaging=%%s, "
        "tank=%%s, tank_special=%%s, hazard_id=%%s, transport_category=%%s "
        "WHERE mode=%%s AND un_number=%%s AND COALESCE(name_en,'')=%%s "
        "AND COALESCE(packing_group,'')=%%s" % table,
        params)
