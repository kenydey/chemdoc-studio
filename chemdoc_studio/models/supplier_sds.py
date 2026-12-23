import base64
import io
import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import sds_import


def extract_text(filename, raw):
    """Text-layer extraction only (no OCR, plan sec. 14)."""
    name = (filename or "").lower()
    if name.endswith((".txt", ".md")) or not name:
        return raw.decode("utf-8", errors="replace")
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader
        except ImportError:
            try:
                from PyPDF2 import PdfReader
            except ImportError:
                raise UserError(
                    "PDF text extraction needs the pypdf package on the "
                    "server; install it or paste the SDS text instead. "
                    "Scanned PDFs (no text layer) go to manual entry.")
        reader = PdfReader(io.BytesIO(raw))
        return "\n".join((page.extract_text() or "")
                          for page in reader.pages)
    raise UserError("Unsupported file type; upload a PDF (text layer) "
                    "or .txt, or paste the text.")


class SupplierSdsDocument(models.Model):
    """Imported supplier SDS archive (batch 5). Parsed fields stay
    draft until a technician confirms; confirming backfills the
    substance library GHS data for matched CAS numbers (only where
    empty, never overwriting curated data)."""
    _name = "supplier.sds.document"
    _description = "Supplier SDS (Imported)"
    _inherit = ["mail.thread"]
    _order = "create_date desc"

    name = fields.Char(compute="_compute_name", store=True)
    product_tmpl_id = fields.Many2one(
        "product.template", "Raw Material Product", index=True,
        help="Optional link to the raw-material product this SDS "
             "belongs to.")
    supplier_id = fields.Many2one("res.partner", "Supplier")
    supplier_name = fields.Char("Supplier (parsed)")
    product_name = fields.Char("Product Name (parsed)")
    state = fields.Selection(
        [("draft", "Parsed - To Review"), ("confirmed", "Confirmed")],
        default="draft", required=True, tracking=True)
    confidence = fields.Float("Parse Confidence", readonly=True)
    needs_review = fields.Boolean("Needs Review", readonly=True)
    cas_numbers = fields.Char("CAS Numbers (parsed)", readonly=True)
    h_codes = fields.Char("H Codes (parsed)", readonly=True)
    p_codes = fields.Char("P Codes (parsed)", readonly=True)
    signal_word = fields.Char("Signal Word (parsed)", readonly=True)
    revision_date_text = fields.Char("Revision Date (parsed)",
                                     readonly=True)
    sections_json = fields.Text("Sections (JSON)", readonly=True)
    source_filename = fields.Char(readonly=True)
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company)

    @api.depends("product_name", "supplier_name")
    def _compute_name(self):
        for doc in self:
            doc.name = "Supplier SDS: %s" % (
                doc.product_name or doc.supplier_name or doc.id)

    @api.model
    def import_text(self, text, filename="", product=None, supplier=None):
        parsed = sds_import.parse_supplier_sds(text)
        if parsed["sections_found"] == 0 and not parsed["cas_numbers"]:
            raise UserError(
                "No SDS sections or CAS numbers recognised; check the "
                "file has a text layer (scanned PDFs need manual entry).")
        return self.create({
            "product_tmpl_id": product.id if product else False,
            "supplier_id": supplier.id if supplier else False,
            "supplier_name": parsed["supplier_name"],
            "product_name": parsed["product_name"],
            "confidence": parsed["confidence"],
            "needs_review": parsed["needs_review"],
            "cas_numbers": ", ".join(parsed["cas_numbers"]),
            "h_codes": ", ".join(parsed["h_codes"]),
            "p_codes": ", ".join(parsed["p_codes"]),
            "signal_word": parsed["signal_word"],
            "revision_date_text": parsed["revision_date"],
            "sections_json": json.dumps(parsed["sections"],
                                         ensure_ascii=False),
            "source_filename": filename,
        })

    def _check_technician(self):
        if not self.env.user.has_group(
                "chemdoc_studio.group_msds_technician"):
            raise UserError("Only ChemDoc technicians/administrators may "
                            "import or confirm supplier SDS documents.")

    def action_confirm(self):
        self._check_technician()
        Substance = self.env["chemical.substance"]
        for doc in self:
            if doc.state != "draft":
                raise UserError("Only a parsed draft can be confirmed.")
            backfilled = []
            for cas in [c.strip() for c in
                        (doc.cas_numbers or "").split(",") if c.strip()]:
                substance = Substance.search([("cas", "=", cas)], limit=1)
                if substance and not substance.ghs_json and doc.h_codes:
                    substance.sudo().write({"ghs_json": json.dumps({
                        "h_codes": [h.strip() for h in
                                    doc.h_codes.split(",") if h.strip()],
                        "p_codes": [p.strip() for p in
                                    doc.p_codes.split(",") if p.strip()],
                        "signal_word": doc.signal_word or "",
                        "source": "supplier_sds",
                    }, ensure_ascii=False)})
                    backfilled.append(cas)
            doc.write({"state": "confirmed", "needs_review": False})
            doc.message_post(body=(
                "Confirmed. Substance GHS backfilled for CAS: %s"
                % (", ".join(backfilled) or "none (already curated "
                   "or unknown CAS)")))
        return True
