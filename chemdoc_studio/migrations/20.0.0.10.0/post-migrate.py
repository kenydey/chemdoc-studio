from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    Role = env["chemdoc.access.role"].sudo()
    for role in Role.search([]):
        old = role.access_msds or "none"
        if old == "none":
            continue
        vals = {}
        for field in ("access_formula", "access_bom", "access_raw_material"):
            if getattr(role, field) == "none":
                vals[field] = old
        if vals:
            role.write(vals)
    Role._ensure_default_roles()
