from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    Product = env["product.template"].sudo()
    FV = env["chemdoc.formula.version"].sudo()
    for product in Product.search([("formula_line_ids", "!=", False)]):
        latest = FV.search([("product_tmpl_id", "=", product.id)],
                           order="version desc, id desc", limit=1)
        if not latest:
            latest = FV.create_snapshot(
                product, change_note="升级初始化快照", source="manual")
        for doc in product.msds_ids.filtered(lambda d: not d.formula_version_id):
            version_rec = FV.search([
                ("product_tmpl_id", "=", product.id),
                ("formula_fingerprint", "=", doc.formula_fingerprint),
            ], order="version desc, id desc", limit=1) or latest
            if version_rec:
                doc.sudo().with_context(chemdoc_workflow=True).write(
                    {"formula_version_id": version_rec.id})
    # Regenerate dynamic role ACLs/menus for the new review/formula-version models.
    env["chemdoc.access.role"].sudo()._sync_all()
