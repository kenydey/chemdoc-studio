import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import msds_workflow
from ..services import access
from ..services import tds as tds_logic

CONTENT_FIELDS = ("description", "application", "usage", "storage",
                  "packaging", "shelf_life")


class TdsSection(models.Model):
    _name = "tds.section"
    _description = "TDS Section (9-part full structure)"
    _order = "document_id, sequence, id"

    document_id = fields.Many2one(
        "tds.document", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    section_key = fields.Char("Section Key")
    title = fields.Char("章节标题", required=True)
    content = fields.Text("正文内容")
    table_json = fields.Text("表格 JSON")

    def get_table(self):
        self.ensure_one()
        if not self.table_json:
            return {}
        try:
            data = json.loads(self.table_json)
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}


class TdsSpecLine(models.Model):
    _name = "tds.spec.line"
    _description = "TDS Specification Line"
    _order = "document_id, sequence, id"

    document_id = fields.Many2one(
        "tds.document", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    item_name = fields.Char("Item", required=True)
    spec_range = fields.Char("Specification", required=True)
    unit = fields.Char("Unit")
    method = fields.Char("Test Method")


class TdsDocument(models.Model):
    """Technical data sheet (batch 5): same version/review/publish
    workflow as MSDS; Sales sees published only (record rule)."""
    _name = "tds.document"
    _description = "TDS Document"
    _inherit = ["mail.thread"]
    _order = "product_tmpl_id, version desc"

    name = fields.Char(compute="_compute_name", store=True)
    product_tmpl_id = fields.Many2one(
        "product.template", "Product", required=True, ondelete="cascade",
        index=True)
    version = fields.Integer("Version", required=True, default=1)
    state = fields.Selection(
        [("draft", "Draft"), ("review", "In Review"),
         ("published", "Published"), ("superseded", "Superseded")],
        default="draft", required=True, tracking=True)
    lang = fields.Selection([("zh_CN", "Chinese"), ("en_US", "English")],
                            default="zh_CN", required=True)
    description = fields.Text("Product Description")
    application = fields.Text("Application")
    usage = fields.Text("Usage / Dosage")
    storage = fields.Text("Storage")
    packaging = fields.Text("Packaging")
    shelf_life = fields.Char("Shelf Life")
    spec_line_ids = fields.One2many("tds.spec.line", "document_id",
                                    "Specifications")
    section_ids = fields.One2many("tds.section", "document_id",
                                  "Complete TDS Sections")
    legacy_import = fields.Boolean("历史文件导入", default=False, readonly=True)
    legacy_filename = fields.Char("历史文件名", readonly=True)
    fingerprint = fields.Char("Sign-off Fingerprint", readonly=True,
                              copy=False)
    approved_by = fields.Many2one("res.users", readonly=True)
    approved_date = fields.Datetime(readonly=True)
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company)

    @api.depends("product_tmpl_id", "version")
    def _compute_name(self):
        for doc in self:
            doc.name = "%s TDS v%s" % (doc.product_tmpl_id.name or "",
                                       doc.version)

    @api.model
    def generate_for_product(self, product, lang="zh_CN"):
        """Draft TDS; spec lines prefilled from the COA template."""
        existing = self.search([("product_tmpl_id", "=", product.id),
                                ("lang", "=", lang)])
        product_sudo = product.sudo()
        specs = tds_logic.spec_lines_from_coa_template([{
            "sequence": l.sequence, "item_name": l.item_name,
            "spec_range": l.spec_range, "unit": l.unit,
            "method": l.method,
        } for l in product_sudo.coa_template_line_ids])
        return self.create({
            "product_tmpl_id": product.id,
            "version": msds_workflow.next_version(
                existing.mapped("version")),
            "state": "draft", "lang": lang,
            "spec_line_ids": [(0, 0, s) for s in specs],
            "section_ids": [(0, 0, v) for v in self._default_sections_vals()],
        })

    @api.model
    def _default_sections_vals(self, doc=None):
        titles = [
            "产品简介", "产品应用", "所需化学品", "使用指导", "槽液控制",
            "设备材料", "储存", "劳动防护及环境保护", "废水处理",
        ]
        legacy_map = {}
        if doc:
            legacy_map = {
                1: doc.description or "",
                2: doc.application or "",
                4: doc.usage or "",
                7: "\n".join(x for x in (doc.storage or "", doc.packaging or "",
                                          ("保质期：%s" % doc.shelf_life)
                                          if doc.shelf_life else "") if x),
            }
        out = []
        for idx, title in enumerate(titles, start=1):
            out.append({
                "sequence": idx * 10,
                "section_key": "section%d" % idx,
                "title": title,
                "content": legacy_map.get(idx, ""),
                "table_json": "",
            })
        return out

    def _ensure_sections(self):
        for doc in self:
            if not doc.section_ids:
                vals = self._default_sections_vals(doc)
                doc.with_context(chemdoc_workflow=True).write({
                    "section_ids": [(0, 0, v) for v in vals]})
        return True

    def _section_payload(self):
        self.ensure_one()
        return [{
            "section_key": s.section_key or "",
            "title": s.title or "",
            "content": s.content or "",
            "table_json": s.table_json or "",
        } for s in self.section_ids]

    def _content(self):
        self.ensure_one()
        data = {f: getattr(self, f) or "" for f in CONTENT_FIELDS}
        data["sections"] = self._section_payload()
        return data

    def _specs(self):
        self.ensure_one()
        return [{"sequence": l.sequence, "item_name": l.item_name,
                 "spec_range": l.spec_range, "unit": l.unit or "",
                 "method": l.method or ""} for l in self.spec_line_ids]

    def _check_technician(self):
        access.check_edit(self.env, "tds")

    def _transition(self, action):
        self._check_technician()
        for doc in self:
            target = msds_workflow.next_state(doc.state, action)
            if target is None:
                raise UserError("Cannot %s a TDS in state %s."
                                % (action, doc.state))
            vals = {"state": target}
            if action == "publish":
                errors, _warnings = tds_logic.validate_tds(
                    doc._content(), doc._specs())
                if errors:
                    raise UserError("Cannot publish TDS: "
                                    + " ".join(errors))
                vals.update({
                    "approved_by": self.env.user.id,
                    "approved_date": fields.Datetime.now(),
                    "fingerprint": tds_logic.tds_fingerprint(
                        doc._content(), doc._specs(), doc.lang)})
                previous = self.search([
                    ("product_tmpl_id", "=", doc.product_tmpl_id.id),
                    ("lang", "=", doc.lang),
                    ("state", "=", "published"), ("id", "!=", doc.id)])
                previous.with_context(chemdoc_workflow=True).write(
                    {"state": "superseded"})
            doc.with_context(chemdoc_workflow=True).write(vals)
        return True

    def action_submit_review(self):
        return self._transition("submit_review")

    def action_reject(self):
        return self._transition("reject")

    def action_publish(self):
        return self._transition("publish")

    def action_open_import_tds(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "导入历史 TDS 文件",
            "res_model": "tds.import.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_product_id": self.product_tmpl_id.id,
                        "default_lang": self.lang},
        }

    def action_print_tds(self):
        self.ensure_one()
        access.check_download(self.env, "tds")
        return self.env.ref(
            "chemdoc_studio.action_report_tds").report_action(self)

    def write(self, vals):
        if not self.env.context.get("chemdoc_workflow"):
            locked = self.filtered(
                lambda d: msds_workflow.is_locked(d.state))
            if locked and set(vals) - {"message_follower_ids"}:
                raise UserError("Published/superseded TDS is locked; "
                                "generate a new version instead.")
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda d: msds_workflow.is_locked(d.state)):
            raise UserError("Published/superseded TDS versions are kept "
                            "for traceability and cannot be deleted.")
        return super().unlink()
