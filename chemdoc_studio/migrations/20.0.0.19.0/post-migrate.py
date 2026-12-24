from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Recompute ingredient hazard status/reason with the Generator engine."""
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    Line = env["msds.formula.line"].sudo()
    products = env["product.template"].sudo().search([
        ("formula_line_ids", "!=", False)])
    if products:
        Line.with_context(chemdoc_recomputing_hazard=True
                          )._chemdoc_recompute_hazard_status(products)
