from odoo import models

from ..services import access


def _open_wizard(env, products, source, lot=None):
    access.check_download(env, "ghs_label")
    template = env["ghs.label.template"].default_for_product(
        products[:1] if products else env["product.template"])
    return {
        "type": "ir.actions.act_window", "name": "Print GHS Labels",
        "res_model": "ghs.label.print.wizard", "view_mode": "form",
        "target": "new",
        "context": {
            "default_template_id": template.id if template else False,
            "default_product_ids": [(6, 0, products.ids)],
            "default_lot_id": lot.id if lot else False,
            "default_source": source,
        },
    }


class ProductTemplateLabel(models.Model):
    _inherit = "product.template"

    def action_print_ghs_label(self):
        """Product form + product detail bulk entry (plan 13.1)."""
        source = "detail" if len(self) > 1 else "product"
        return _open_wizard(self.env, self, source)


class StockLotLabel(models.Model):
    _inherit = "stock.lot"

    def action_print_ghs_label(self):
        """Stock lot form: label carries the lot number."""
        self.ensure_one()
        return _open_wizard(
            self.env, self.product_id.product_tmpl_id, "lot", lot=self)


class StockMoveLineLabel(models.Model):
    _inherit = "stock.move.line"

    def action_print_ghs_label(self):
        """Receipt/delivery line: alongside native label printing."""
        self.ensure_one()
        return _open_wizard(
            self.env, self.product_id.product_tmpl_id, "picking",
            lot=self.lot_id or None)
