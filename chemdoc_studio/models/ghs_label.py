import json

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..services import ghs_label as label_service


class GhsLabelTemplate(models.Model):
    """GHS label template (plan 13.1): size/layout/element switches/lang.

    Borrowed form, not the PySide6 drag canvas: fixed layouts + data
    auto-filled from the published MSDS. Template edits are
    technician/admin only (access rights); Sales may print.
    """
    _name = "ghs.label.template"
    _description = "GHS Label Template"
    _order = "is_default desc, name"

    name = fields.Char(required=True)
    size_preset = fields.Selection(
        [(key, "%s mm" % key.replace("x", " x "))
         for key in label_service.SIZE_PRESETS],
        default="100x150", required=True)
    width_mm = fields.Float("Width (mm)", help="Custom size; overrides "
                            "the preset when set.")
    height_mm = fields.Float("Height (mm)")
    layout = fields.Selection(
        [("standard", "Standard"), ("small", "Small label"),
         ("transport", "Transport label")],
        default="standard", required=True)
    lang = fields.Selection(
        [("zh_CN", "Chinese"), ("en_US", "English"),
         ("bilingual", "Bilingual (ZH/EN)")],
        default="zh_CN", required=True)
    font_size = fields.Selection(
        [("small", "Small"), ("medium", "Medium"), ("large", "Large")],
        default="medium", required=True)
    is_default = fields.Boolean("Default Template")
    categ_id = fields.Many2one(
        "product.category", "Product Category",
        help="Empty = applies to all products.")
    paperformat_id = fields.Many2one(
        "report.paperformat", "Paper Format",
        help="Set to the label size; seeded presets ship with the module.")
    # element switches (plan 13.1)
    show_pictograms = fields.Boolean("Pictograms", default=True)
    show_signal_word = fields.Boolean("Signal Word", default=True)
    show_h_statements = fields.Boolean("H Statements", default=True)
    show_p_statements = fields.Boolean("P Statements", default=True)
    show_components = fields.Boolean("Component Table", default=True)
    show_supplier = fields.Boolean("Supplier Info", default=True)
    show_qr_code = fields.Boolean("QR Code", default=False)
    show_logo = fields.Boolean("Logo", default=True)
    show_lot_number = fields.Boolean("Lot Number", default=True)
    show_production_date = fields.Boolean("Production Date", default=False)
    show_net_content = fields.Boolean("Net Content", default=True)
    active = fields.Boolean(default=True)

    def _as_dict(self):
        self.ensure_one()
        return {
            "layout": self.layout, "lang": self.lang,
            "font_size": self.font_size, "size_preset": self.size_preset,
            "width_mm": self.width_mm or None,
            "height_mm": self.height_mm or None,
            "elements": {
                "pictograms": self.show_pictograms,
                "signal_word": self.show_signal_word,
                "h_statements": self.show_h_statements,
                "p_statements": self.show_p_statements,
                "components": self.show_components,
                "supplier": self.show_supplier,
                "qr_code": self.show_qr_code,
                "logo": self.show_logo,
                "lot_number": self.show_lot_number,
                "production_date": self.show_production_date,
                "net_content": self.show_net_content,
            },
        }

    @api.constrains("layout", "lang", "font_size", "size_preset",
                    "width_mm", "height_mm", "show_pictograms",
                    "show_signal_word", "show_h_statements")
    def _check_template(self):
        for template in self:
            errors = label_service.validate_template(template._as_dict())
            if errors:
                raise ValidationError("; ".join(errors))

    @api.model
    def default_for_product(self, product):
        """Category-specific template wins, else the flagged default."""
        domain = [("active", "=", True)]
        categ = product.categ_id if product else False
        while categ:
            found = self.search(domain + [("categ_id", "=", categ.id)],
                                limit=1)
            if found:
                return found
            categ = categ.parent_id
        return self.search(domain + [("is_default", "=", True)], limit=1) \
            or self.search(domain, limit=1)


class GhsLabelPrintLog(models.Model):
    """Label print traceability (plan 13.1, after label_database)."""
    _name = "ghs.label.print.log"
    _description = "GHS Label Print Log"
    _order = "create_date desc"

    product_tmpl_id = fields.Many2one(
        "product.template", "Product", required=True, index=True)
    template_id = fields.Many2one(
        "ghs.label.template", "Label Template", required=True)
    msds_id = fields.Many2one(
        "msds.document", "Source MSDS (published)", required=True)
    msds_version = fields.Integer("MSDS Version", required=True)
    lot_id = fields.Many2one("stock.lot", "Batch / Lot")
    lot_name = fields.Char("Lot Number")
    copies = fields.Integer(default=1, required=True)
    printed_by = fields.Many2one(
        "res.users", "Printed By", default=lambda self: self.env.user,
        readonly=True)
    source = fields.Selection(
        [("product", "Product Form"), ("detail", "Product Detail (bulk)"),
         ("lot", "Stock Lot"), ("picking", "Picking Line"),
         ("wizard", "Print Wizard")],
        default="wizard", required=True)


def published_msds_for(env, product, template):
    """The published MSDS a label may be sourced from, or raise."""
    lang = label_service.msds_lang_for_template(template._as_dict())
    # Label content is governed by GHS-label permission; read the source
    # MSDS with sudo so a role with label access but no MSDS access can print.
    doc = env["msds.document"].sudo().search([
        ("product_tmpl_id", "=", product.id), ("lang", "=", lang),
        ("state", "=", "published")], limit=1)
    if not doc:
        raise UserError(
            "No published MSDS (%s) for %s; GHS labels are printed only "
            "from a published MSDS. Generate, review and publish it "
            "first." % (lang, product.name))
    return doc


def label_data_for(env, product, template, lot=None, copies=1,
                   net_content="", production_date=""):
    """ORM glue: published MSDS -> pure build_label_data dict."""
    doc = published_msds_for(env, product, template)
    try:
        classification = json.loads(doc.classification_json or "{}")
    except ValueError:
        classification = {}
    components = []
    sections = doc.get_sections()
    if len(sections) > 2:
        for row in sections[2].get("rows", [])[1:]:
            if len(row) >= 3:
                components.append({"name_zh": row[0], "name_en": "",
                                   "cas": row[1], "percent": row[2]})
    company = env.company
    product_sudo = product.sudo()
    data = label_service.build_label_data(
        {"name": product_sudo.name,
         "cas_number": product_sudo.cas_number or "",
         "net_content": net_content,
         "qr_content": "product:%s;msds:v%s;lot:%s" % (
             product_sudo.default_code or product_sudo.id, doc.version,
             lot.name if lot else "")},
        {"state": doc.state, "version": doc.version, "lang": doc.lang,
         "classification": classification, "components": components},
        template._as_dict(),
        lot={"name": lot.name if lot else "",
             "production_date": production_date},
        company={"name": company.name,
                 "address": company.partner_id.contact_address or "",
                 "phone": company.phone or "",
                 "emergency_phone":
                     company.chemdoc_emergency_phone or ""},
        copies=copies)
    data["logo"] = company.logo if template.show_logo else False
    return data, doc
