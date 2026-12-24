from odoo import fields, models
from odoo.exceptions import UserError

import base64
import io
import json
from urllib.parse import quote

import qrcode

from ..models.ghs_label import (label_components_for_doc, label_data_for,
                                published_msds_for)
from ..services import ghs_label as label_service
from ..services import ghs_label_scene as scene_service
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
    # Stage 4: WYSIWYG scene preview/print
    scene_json = fields.Text("标签场景 JSON")
    manual_json = fields.Text("手动字段 JSON")
    preview_only = fields.Boolean("仅预览")
    allow_draft = fields.Boolean("允许草稿预览")
    msds_id = fields.Many2one("msds.document", "数据来源 MSDS")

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

    def _scene_doc_for(self, product):
        """MSDS for scene preview: explicit id, published, or draft preview."""
        if self.msds_id and self.msds_id.product_tmpl_id.id == product.id:
            if self.msds_id.state == "published" or self.preview_only or self.allow_draft:
                return self.msds_id
        lang = label_service.msds_lang_for_template(
            self.template_id._as_dict())
        docs = self.env["msds.document"].sudo().search(
            [("product_tmpl_id", "=", product.id)],
            order="version desc, id desc")
        published = docs.filtered(lambda d: d.state == "published"
                                  and d.lang == lang)[:1]
        if published:
            return published
        if self.preview_only or self.allow_draft:
            same_lang = docs.filtered(lambda d: d.lang == lang)[:1]
            return same_lang or docs[:1]
        return None

    def get_scene_pages(self):
        self.ensure_one()
        template = self.template_id
        width, height = template._scene_size()
        scene = template.get_scene()
        if self.scene_json:
            try:
                given = json.loads(self.scene_json)
                if isinstance(given, dict) and given.get("items"):
                    scene = scene_service.normalize_scene(
                        given, width or 100.0, height or 150.0)
            except ValueError:
                pass
        try:
            manual = json.loads(self.manual_json or "{}") or {}
        except ValueError:
            manual = {}
        company = self.env.company
        pages = []
        for product in self.product_ids:
            doc = self._scene_doc_for(product)
            is_draft = True
            roles = {}
            if doc:
                components = label_components_for_doc(doc)
                try:
                    classification = json.loads(
                        doc.classification_json or "{}")
                except ValueError:
                    classification = {}
                sections = doc.get_sections()
                prod_info = {
                    "name": product.name,
                    "default_code": product.default_code or "",
                    "cas_number": product.cas_number or "",
                    "net_content": manual.get("net_content") or "",
                    "qr_content": "product:%s;msds:v%s;batch:%s;date:%s" % (
                        product.default_code or product.id,
                        doc.version,
                        manual.get("production_batch") or "",
                        manual.get("production_date") or ""),
                }
                roles = label_service.build_label_roles(
                    prod_info,
                    {"state": doc.state, "version": doc.version,
                     "lang": doc.lang, "classification": classification,
                     "sections": sections, "components": components},
                    template._as_dict(),
                    lot={"name": manual.get("production_batch") or "",
                         "production_date": manual.get("production_date") or ""},
                    company={
                        "name": company.name,
                        "address": company.partner_id.contact_address or "",
                        "phone": company.phone or "",
                        "email": company.email or "",
                        "emergency_phone":
                            company.chemdoc_emergency_phone or "",
                    },
                    manual=manual)
                is_draft = doc.state != "published"
            items = scene_service.resolve_items(scene, roles)
            for item in items:
                if item.get("type") == "qr":
                    qr_text = str(item.get("qr_text") or "chemdoc")
                    try:
                        qr_img = qrcode.make(qr_text)
                        buf = io.BytesIO()
                        qr_img.save(buf, format="PNG")
                        item["qr_src"] = "data:image/png;base64,%s" % (
                            base64.b64encode(buf.getvalue()).decode("ascii"))
                    except Exception:
                        item["qr_src"] = "/report/barcode/QR/%s" % quote(qr_text)
                elif item.get("type") == "pictogram":
                    codes = item.get("pictograms") or []
                    if codes:
                        gap = float(item.get("gap_mm") or 1.5)
                        avail = max(1.0, float(item.get("width_mm") or 10)
                                    - gap * len(codes))
                        item["picto_size_mm"] = max(2.0, min(
                            float(item.get("height_mm") or 10),
                            avail / len(codes)))
            watermark = ""
            if not doc:
                watermark = "无可用 MSDS 数据预览 / NO MSDS DATA PREVIEW"
            elif is_draft:
                watermark = "草稿预览 DRAFT PREVIEW — 非正式标签"
            page = {
                "width_mm": width or 100.0,
                "height_mm": height or 150.0,
                "items": items,
                "logo": company.logo or False,
                "watermark": watermark,
                "is_draft": is_draft,
                "msds_version": doc.version if doc else "",
                "template_id": template.id,
                "product_name": product.name,
            }
            pages.extend([page] * max(1, int(self.copies or 1)))
        return pages

    def action_preview_scene(self):
        self.ensure_one()
        access.check_download(self.env, "ghs_label")
        return {"type": "ir.actions.act_url",
                "url": "/chemdoc_studio/label/pdf/%s" % self.id,
                "target": "new"}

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
        return {"type": "ir.actions.act_url",
                "url": "/chemdoc_studio/label/pdf/%s" % self.id,
                "target": "new"}
