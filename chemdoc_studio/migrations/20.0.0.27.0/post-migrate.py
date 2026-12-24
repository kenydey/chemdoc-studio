from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    sales_group = env.ref("chemdoc_studio.group_msds_sales", raise_if_not_found=False)
    if sales_group:
        role = env["chemdoc.access.role"].sudo().search(
            [("group_id", "=", sales_group.id)], limit=1)
        if role and not role.product_category_ids:
            raw_category = env["product.category"].sudo().search(
                [("name", "=", "原材料")], limit=1)
            if raw_category:
                excluded = env["product.category"].sudo().search(
                    [("id", "child_of", raw_category.id)]).ids
                allowed = env["product.category"].sudo().search(
                    [("id", "not in", excluded)]).ids
                role.sudo().write({"product_category_ids": [(6, 0, allowed)]})
    env["chemdoc.access.role"].sudo()._sync_all()
