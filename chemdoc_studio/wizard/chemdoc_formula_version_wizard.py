# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import AccessError

from ..services import access


class ChemdocFormulaVersionWizard(models.TransientModel):
    _name = "chemdoc.formula.version.wizard"
    _description = "Save Formula Version Snapshot"

    product_id = fields.Many2one(
        "product.template", "Product", required=True,
        domain="[('formula_line_ids', '!=', False)]")
    revision_date = fields.Date(
        "Revision Date", required=True, default=fields.Date.today)
    change_note = fields.Text("Change Note / 修订说明")
    process_note = fields.Text("工艺备注")
    line_preview = fields.Text("当前配方快照", compute="_compute_preview")

    @api.depends("product_id")
    def _compute_preview(self):
        for wiz in self:
            lines = []
            for line in wiz.product_id.sudo().formula_line_ids:
                lines.append("%s  CAS %s  %g%%  %s" % (
                    line.substance_name_zh or line.substance_name_en or "",
                    line.cas_number or "", line.percent or 0,
                    line.function or ""))
            total = sum(wiz.product_id.sudo().formula_line_ids.mapped("percent")) \
                if wiz.product_id else 0
            wiz.line_preview = "配方合计：%g%%\n%s" % (
                total, "\n".join(lines) or "（无配方行）")

    def action_save(self):
        self.ensure_one()
        if not (access.user_can_edit(self.env, "formula")
                or access.user_can_edit(self.env, "raw_material")):
            raise AccessError("当前账号没有编辑配方的权限。")
        version = self.env["chemdoc.formula.version"].sudo().create_snapshot(
            self.product_id, revision_date=self.revision_date,
            change_note=self.change_note or "", source="manual",
            process_note=self.process_note or "")
        return {
            "type": "ir.actions.act_window",
            "name": version.name,
            "res_model": "chemdoc.formula.version",
            "res_id": version.id,
            "view_mode": "form",
            "target": "current",
        }
