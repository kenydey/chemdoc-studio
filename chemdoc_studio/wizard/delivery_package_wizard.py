import base64

from odoo import fields, models
from odoo.exceptions import UserError

from ..services import delivery as delivery_logic


class DeliveryPackageWizard(models.TransientModel):
    """One-click customer delivery package (batch 5, plan sec. 14):
    latest published MSDS+COA+TDS+GHS label per product, zipped.
    Only published documents are ever included, so Sales can use it
    without seeing drafts (record rules enforce the same)."""
    _name = "delivery.package.wizard"
    _description = "Delivery Package"

    product_ids = fields.Many2many(
        "product.template", string="Products", required=True)
    lang = fields.Selection([("zh_CN", "Chinese"), ("en_US", "English")],
                            default="zh_CN", required=True)
    include_msds = fields.Boolean("MSDS", default=True)
    include_coa = fields.Boolean("COA", default=True)
    include_tds = fields.Boolean("TDS", default=True)
    include_label = fields.Boolean("GHS Label", default=True)
    require_complete = fields.Boolean(
        "Require Complete Package",
        help="Refuse to build when any requested document is missing; "
             "otherwise missing items are listed in MANIFEST.txt.")
    lot_id = fields.Many2one(
        "stock.lot", "Batch / Lot (COA + label)",
        help="When set, the COA for this lot is preferred and the lot "
             "number is printed on the label.")
    package_file = fields.Binary("Package (zip)", readonly=True)
    package_filename = fields.Char(readonly=True)
    missing_text = fields.Text("Missing Documents", readonly=True)

    def _include_set(self):
        self.ensure_one()
        out = set()
        for dtype in delivery_logic.DOC_TYPES:
            if getattr(self, "include_" + dtype):
                out.add(dtype)
        return out

    def _product_docs(self, product):
        def rows(records, key):
            return [{"id": r.id, "state": r.state,
                     "version": getattr(r, "version", None),
                     "sort_key": str(getattr(r, key, "") or "")}
                    for r in records]
        coas = product.coa_ids
        if self.lot_id:
            lot_coas = coas.filtered(lambda c: c.lot_id == self.lot_id)
            if lot_coas:
                coas = lot_coas
        return {
            "msds": rows(product.msds_ids.filtered(
                lambda d: d.lang == self.lang), "version"),
            "coa": rows(coas, "test_date"),
            "tds": rows(product.tds_ids.filtered(
                lambda d: d.lang == self.lang), "version"),
        }

    def _render_pdf(self, report_xmlid, res_ids):
        report = self.env.ref(report_xmlid)
        content, _fmt = report._render_qweb_pdf(
            report.report_name, res_ids)
        return content

    def action_build(self):
        self.ensure_one()
        include = self._include_set()
        if not include:
            raise UserError("Select at least one document type.")
        products = [{"name": p.name, "record": p,
                     "docs": self._product_docs(p)}
                    for p in self.product_ids]
        entries, missing = delivery_logic.plan_package(products, include)
        if missing and self.require_complete:
            raise UserError("Package incomplete:\n" + "\n".join(missing))
        if not entries:
            raise UserError("Nothing to package:\n" + "\n".join(missing))
        by_name = {p["name"]: p["record"] for p in products}
        report_of = {"msds": "chemdoc_studio.action_report_msds",
                     "coa": "chemdoc_studio.action_report_coa",
                     "tds": "chemdoc_studio.action_report_tds"}
        files = {}
        for entry in entries:
            if entry["type"] == "label":
                files[entry["filename"]] = self._render_label(
                    by_name[entry["product"]])
            else:
                files[entry["filename"]] = self._render_pdf(
                    report_of[entry["type"]], [entry["doc"]["id"]])
        files["MANIFEST.txt"] = delivery_logic.manifest_text(
            entries, missing).encode("utf-8")
        self.write({
            "package_file": base64.b64encode(
                delivery_logic.build_zip(files)).decode("ascii"),
            "package_filename": "chemdoc_delivery_package.zip",
            "missing_text": "\n".join(missing) or False,
        })
        return {"type": "ir.actions.act_window",
                "name": "Delivery Package",
                "res_model": self._name, "res_id": self.id,
                "view_mode": "form", "target": "new"}

    def _render_label(self, product):
        template = self.env["ghs.label.template"].search(
            [("is_default", "=", True)], limit=1) or \
            self.env["ghs.label.template"].search([], limit=1)
        if not template:
            raise UserError("No GHS label template configured.")
        wizard = self.env["ghs.label.print.wizard"].create({
            "template_id": template.id,
            "product_ids": [(6, 0, product.ids)],
            "lot_id": self.lot_id.id or False,
            "copies": 1, "source": "wizard",
        })
        return self._render_pdf(
            "chemdoc_studio.action_report_ghs_label", wizard.ids)
