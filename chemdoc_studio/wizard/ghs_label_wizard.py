from odoo import fields, models
from odoo.exceptions import UserError

from ..models.ghs_label import label_data_for
from ..services import ghs_label as label_service
from ..services import access


class GhsLabelPrintWizard(models.TransientModel):
    """Print GHS labels: product(s) + template + copies (+ lot).

    Every product must have a published MSDS in the template's
    language; the whole batch is refused otherwise, naming the
    products that block it (no partial silent print).
    """
    _name = "ghs.label.print.wizard"
    _description = "Print GHS Labels"

    template_id = fields.Many2one(
        "ghs.label.template", "Label Template", required=True)
    product_ids = fields.Many2many(
        "product.template", string="Products", required=True)
    lot_id = fields.Many2one(
        "stock.lot", "Batch / Lot",
        help="Optional; printed on the label when the template shows "
             "the lot number.")
    copies = fields.Integer("Copies per Product", default=1, required=True)
    net_content = fields.Char("Net Content")
    production_date = fields.Date("Production Date")
    source = fields.Selection(
        [("product", "Product Form"), ("detail", "Product Detail (bulk)"),
         ("lot", "Stock Lot"), ("picking", "Picking Line"),
         ("wizard", "Print Wizard")],
        default="wizard", required=True)

    def _build_pages(self):
        """(pages, [(product, doc), ...]); raises naming blockers."""
        self.ensure_one()
        if self.copies < 1:
            raise UserError("Copies per product must be at least 1.")
        pages, pairs, blocked = [], [], []
        for product in self.product_ids:
            try:
                data, doc = label_data_for(
                    self.env, product, self.template_id, lot=self.lot_id,
                    copies=self.copies, net_content=self.net_content or "",
                    production_date=str(self.production_date or ""))
            except UserError:
                blocked.append(product.name)
                continue
            pages.append(data)
            pairs.append((product, doc))
        if blocked:
            raise UserError(
                "No published MSDS for: %s. GHS labels are printed only "
                "from a published MSDS; publish first, then print."
                % ", ".join(blocked))
        return label_service.expand_copies(pages), pairs

    def get_label_pages(self):
        pages, _pairs = self._build_pages()
        return pages

    def action_print(self):
        self.ensure_one()
        access.check_download(self.env, "ghs_label")
        _pages, pairs = self._build_pages()  # validates before logging
        Log = self.env["ghs.label.print.log"].sudo()
        for product, doc in pairs:
            Log.create({
                "product_tmpl_id": product.id,
                "template_id": self.template_id.id,
                "msds_id": doc.id, "msds_version": doc.version,
                "lot_id": self.lot_id.id or False,
                "lot_name": self.lot_id.name if self.lot_id else "",
                "copies": self.copies, "source": self.source,
            })
        action = self.env.ref(
            "chemdoc_studio.action_report_ghs_label").report_action(self)
        if self.template_id.paperformat_id:
            action["paperformat_id"] = self.template_id.paperformat_id.id
        return action
