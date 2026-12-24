# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import access


class GhsLabelRecord(models.Model):
    """Saved GHS label layout + snapshot, with versions (label library)."""
    _name = "ghs.label.record"
    _description = "GHS Label Library Record"
    _order = "product_tmpl_id, template_id, version desc, id desc"
    _rec_name = "name"

    name = fields.Char(compute="_compute_name", store=True)
    product_tmpl_id = fields.Many2one(
        "product.template", "Product", required=True, ondelete="cascade",
        index=True)
    template_id = fields.Many2one(
        "ghs.label.template", "Label Template", required=True,
        ondelete="restrict")
    msds_id = fields.Many2one(
        "msds.document", "Source MSDS", ondelete="set null")
    msds_version = fields.Integer("MSDS Version", default=0)
    msds_state = fields.Char("MSDS State")
    msds_fingerprint = fields.Char("MSDS Fingerprint")
    scene_json = fields.Text("标签场景 (JSON)", copy=True)
    manual_json = fields.Text("手动字段 (JSON)", copy=True)
    version = fields.Integer("Label Version", default=1, required=True,
                             index=True)
    created_by = fields.Many2one("res.users", "Created By",
                                 default=lambda self: self.env.user,
                                 readonly=True)
    printed_count = fields.Integer("Printed Count", default=0, readonly=True)
    last_printed_at = fields.Datetime("Last Printed At", readonly=True)
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company)
    active = fields.Boolean(default=True)

    @api.depends("product_tmpl_id.name", "template_id.name", "version")
    def _compute_name(self):
        for rec in self:
            rec.name = "%s - %s v%s" % (
                rec.product_tmpl_id.name or "",
                rec.template_id.name or "", rec.version or 1)

    def action_open_designer(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "chemdoc_label_designer",
            "name": "GHS 标签设计器",
            "params": {"record_id": self.id},
        }

    @api.model
    def save_designer_record(self, template_id, product_id, msds_id=None,
                             scene_json=None, manual_json=None, name=None):
        if access.user_access_level(self.env, "ghs_label") == access.ACCESS_NONE:
            raise UserError("当前账号没有 GHS 标签权限。")
        template = self.env["ghs.label.template"].sudo().browse(
            int(template_id))
        product = self.env["product.template"].sudo().browse(
            int(product_id))
        if not template.exists() or not product.exists():
            raise UserError("产品或许可模板不存在。")
        last = self.search([
            ("product_tmpl_id", "=", product.id),
            ("template_id", "=", template.id),
        ], order="version desc", limit=1)
        version = (last.version or 0) + 1 if last else 1
        doc = (self.env["msds.document"].sudo().browse(int(msds_id))
               if msds_id else None)
        if not doc or not doc.exists():
            doc = self.env["msds.document"].sudo().search([
                ("product_tmpl_id", "=", product.id),
                ("state", "=", "published")], limit=1)
        scene_txt = scene_json
        if not isinstance(scene_txt, str):
            scene_txt = json.dumps(scene_txt or template.get_scene(),
                                   ensure_ascii=False)
        manual_txt = manual_json
        if not isinstance(manual_txt, str):
            manual_txt = json.dumps(manual_json or {}, ensure_ascii=False)
        rec = self.create({
            "product_tmpl_id": product.id,
            "template_id": template.id,
            "msds_id": doc.id if doc else False,
            "msds_version": doc.version if doc else 0,
            "msds_state": doc.state if doc else "",
            "msds_fingerprint": doc.formula_fingerprint if doc else "",
            "scene_json": scene_txt,
            "manual_json": manual_txt,
            "version": version,
            "company_id": self.env.company.id,
        })
        return {"record_id": rec.id, "version": rec.version,
                "name": rec.name}

    def _make_preview_wizard(self):
        self.ensure_one()
        wizard = self.env["ghs.label.print.wizard"].sudo().create({
            "template_id": self.template_id.id,
            "product_ids": [(6, 0, [self.product_tmpl_id.id])],
            "copies": 1,
            "source": "wizard",
            "scene_json": self.scene_json or json.dumps(
                self.template_id.get_scene(), ensure_ascii=False),
            "manual_json": self.manual_json or "{}",
            "preview_only": True,
            "allow_draft": True,
            "msds_id": self.msds_id.id if self.msds_id else False,
        })
        return wizard

    def action_export_pdf(self):
        wizard = self._make_preview_wizard()
        return {"type": "ir.actions.act_url",
                "url": "/chemdoc_studio/label/pdf/%s" % wizard.id,
                "target": "new"}

    def action_export_png(self):
        wizard = self._make_preview_wizard()
        return {"type": "ir.actions.act_url",
                "url": "/chemdoc_studio/label/png/%s" % wizard.id,
                "target": "new"}

    def action_export_label_json(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": "/chemdoc_studio/label/record/%s/json" % self.id,
            "target": "new",
        }

    def get_scene(self):
        self.ensure_one()
        try:
            return json.loads(self.scene_json or "{}")
        except ValueError:
            return {}

    def get_manual(self):
        self.ensure_one()
        try:
            return json.loads(self.manual_json or "{}")
        except ValueError:
            return {}
