import base64

from odoo import fields, models
from odoo.exceptions import UserError

from ..models.supplier_sds import extract_text


class SupplierSdsImportWizard(models.TransientModel):
    _name = "supplier.sds.import.wizard"
    _description = "Import Supplier SDS"

    product_tmpl_id = fields.Many2one("product.template",
                                      "Raw Material Product")
    supplier_id = fields.Many2one("res.partner", "Supplier")
    upload_file = fields.Binary("SDS File (PDF text layer / .txt)")
    upload_filename = fields.Char()
    pasted_text = fields.Text("Or Paste SDS Text")

    def action_import(self):
        self.ensure_one()
        if not self.env.user.has_group(
                "chemdoc_studio.group_msds_technician"):
            raise UserError("Only ChemDoc technicians/administrators may "
                            "import supplier SDS documents.")
        if self.upload_file:
            raw = self.upload_file
            raw_bytes = (raw.content if hasattr(raw, "content")
                         else base64.b64decode(raw))
            text = extract_text(self.upload_filename, raw_bytes)
        elif self.pasted_text:
            text = self.pasted_text
        else:
            raise UserError("Upload a file or paste the SDS text.")
        doc = self.env["supplier.sds.document"].import_text(
            text, filename=self.upload_filename or "",
            product=self.product_tmpl_id, supplier=self.supplier_id)
        return {"type": "ir.actions.act_window", "name": "Supplier SDS",
                "res_model": "supplier.sds.document", "res_id": doc.id,
                "view_mode": "form", "target": "current"}
