# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import access


class GhsLabelBatchWizard(models.TransientModel):
    _name = "ghs.label.batch.wizard"
    _description = "Batch GHS Label Generation"

    product_ids = fields.Many2many(
        "product.template", "ghs_label_batch_product_rel",
        "wizard_id", "product_id", string="Products", required=True)
    template_id = fields.Many2one(
        "ghs.label.template", "Label Template", required=True)
    copies = fields.Integer("Copies per Product", default=1, required=True)
    preview_only = fields.Boolean(
        "仅预览（允许草稿 MSDS，带水印）", default=False,
        help="勾选后允许使用未发布 MSDS 预览，PDF/PNG 带草稿水印；不勾选则所有产品必须已有已发布 MSDS。")
    production_batch = fields.Char("生产批号")
    production_date = fields.Char("生产日期")
    net_weight = fields.Char("净重")
    gross_weight = fields.Char("毛重")
    shelf_life = fields.Char("保质期")
    net_content = fields.Char("净含量")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if not res.get("template_id"):
            tpl = self.env["ghs.label.template"].sudo().default_for_product(
                self.env["product.template"].sudo().browse(
                    self.env.context.get("default_product_id") or []))
            if not tpl:
                tpl = self.env["ghs.label.template"].sudo().search(
                    [], order="is_default desc, id", limit=1)
            if tpl:
                res["template_id"] = tpl.id
        if (self.env.context.get("active_model") == "product.template"
                and self.env.context.get("active_ids")):
            res["product_ids"] = [(6, 0, self.env.context["active_ids"])]
        return res

    def _manual_payload(self):
        self.ensure_one()
        payload = {}
        for key in ("production_batch", "production_date", "net_weight",
                    "gross_weight", "shelf_life", "net_content"):
            val = getattr(self, key)
            if val:
                payload[key] = val
        return payload

    def _create_print_wizard(self):
        self.ensure_one()
        access.check_download(self.env, "ghs_label")
        if not self.product_ids:
            raise UserError("请至少选择一个产品。")
        if self.copies < 1:
            raise UserError("每个产品份数至少为 1。")
        template = self.template_id
        if not self.preview_only:
            from ..models.ghs_label import published_msds_for
            blockers = []
            docs = []
            for product in self.product_ids:
                try:
                    docs.append((product, published_msds_for(
                        self.env, product, template)))
                except UserError:
                    blockers.append(product.name)
            if blockers:
                raise UserError(
                    "以下产品没有匹配的已发布 MSDS，无法正式批量打印：%s"
                    % "、".join(blockers))
            Log = self.env["ghs.label.print.log"].sudo()
            for product, doc in docs:
                Log.create({
                    "product_tmpl_id": product.id,
                    "template_id": template.id,
                    "msds_id": doc.id,
                    "msds_version": doc.version,
                    "lot_name": self.production_batch or "",
                    "copies": self.copies,
                    "source": "wizard",
                })
        manual = self._manual_payload()
        scene = template.get_scene()
        wizard = self.env["ghs.label.print.wizard"].sudo().create({
            "template_id": template.id,
            "product_ids": [(6, 0, self.product_ids.ids)],
            "copies": self.copies,
            "source": "wizard",
            "scene_json": json.dumps(scene, ensure_ascii=False),
            "manual_json": json.dumps(manual, ensure_ascii=False),
            "preview_only": self.preview_only,
            "allow_draft": self.preview_only,
        })
        return wizard

    def action_pdf(self):
        wizard = self._create_print_wizard()
        return {"type": "ir.actions.act_url",
                "url": "/chemdoc_studio/label/pdf/%s" % wizard.id,
                "target": "new"}

    def action_png_zip(self):
        wizard = self._create_print_wizard()
        return {"type": "ir.actions.act_url",
                "url": "/chemdoc_studio/label/batch/png/%s" % wizard.id,
                "target": "new"}

    @api.model
    def action_open_from_products(self):
        return {
            "type": "ir.actions.act_window",
            "name": "批量生成 GHS 标签",
            "res_model": "ghs.label.batch.wizard",
            "view_mode": "form",
            "target": "new",
        }
