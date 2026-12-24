# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import access


class GhsLabelBatchLine(models.TransientModel):
    _name = "ghs.label.batch.line"
    _description = "Batch GHS Label Line"
    _order = "wizard_id, sequence, id"

    wizard_id = fields.Many2one(
        "ghs.label.batch.wizard", required=True, ondelete="cascade")
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one(
        "product.template", "Product", required=True)
    template_id = fields.Many2one(
        "ghs.label.template", "Label Template",
        help="为空时使用向导上方默认模板。")
    copies = fields.Integer("Copies", default=1)
    msds_id = fields.Many2one(
        "msds.document", "MSDS", help="为空时自动按模板语言选择已发布 MSDS。")
    production_batch = fields.Char("生产批号")
    production_date = fields.Char("生产日期")
    net_weight = fields.Char("净重")
    gross_weight = fields.Char("毛重")
    shelf_life = fields.Char("保质期")
    net_content = fields.Char("净含量")


class GhsLabelBatchWizard(models.TransientModel):
    _name = "ghs.label.batch.wizard"
    _description = "Batch GHS Label Generation"

    product_ids = fields.Many2many(
        "product.template", "ghs_label_batch_product_rel",
        "wizard_id", "product_id", string="Products (quick add)")
    template_id = fields.Many2one(
        "ghs.label.template", "Default Label Template", required=True)
    copies = fields.Integer("Default Copies per Product", default=1, required=True)
    preview_only = fields.Boolean(
        "仅预览（允许草稿 MSDS，带水印）", default=False,
        help="勾选后允许使用未发布 MSDS 预览，PDF/PNG 带草稿水印；不勾选则所有产品必须已有已发布 MSDS。")
    # default manual values copied into newly generated lines
    production_batch = fields.Char("默认生产批号")
    production_date = fields.Char("默认生产日期")
    net_weight = fields.Char("默认净重")
    gross_weight = fields.Char("默认毛重")
    shelf_life = fields.Char("默认保质期")
    net_content = fields.Char("默认净含量")
    line_ids = fields.One2many(
        "ghs.label.batch.line", "wizard_id", "批次明细（每产品可单独设置）")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if not res.get("template_id"):
            tpl = self.env["ghs.label.template"].sudo().search(
                [], order="is_default desc, id", limit=1)
            if tpl:
                res["template_id"] = tpl.id
        if (self.env.context.get("active_model") == "product.template"
                and self.env.context.get("active_ids")):
            res["product_ids"] = [(6, 0, self.env.context["active_ids"])]
        return res

    def _manual_payload_from(self, obj):
        payload = {}
        for key in ("production_batch", "production_date", "net_weight",
                    "gross_weight", "shelf_life", "net_content"):
            val = getattr(obj, key)
            if val:
                payload[key] = val
        return payload

    def _manual_payload(self):
        return self._manual_payload_from(self)

    def _new_line_vals(self, product):
        return {
            "product_id": product.id,
            "template_id": self.template_id.id,
            "copies": max(1, int(self.copies or 1)),
            "production_batch": self.production_batch or "",
            "production_date": self.production_date or "",
            "net_weight": self.net_weight or "",
            "gross_weight": self.gross_weight or "",
            "shelf_life": self.shelf_life or "",
            "net_content": self.net_content or "",
        }

    def action_generate_lines(self):
        self.ensure_one()
        if not self.product_ids:
            raise UserError("请先在上方选择产品。")
        self.line_ids.unlink()
        self.write({"line_ids": [(0, 0, self._new_line_vals(p))
                                 for p in self.product_ids]})
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "name": "批量生成 GHS 标签",
        }

    def _ensure_lines(self):
        self.ensure_one()
        if self.line_ids:
            return self.line_ids
        if not self.product_ids:
            raise UserError("请至少选择一个产品，或在批次明细中添加行。")
        self.write({"line_ids": [(0, 0, self._new_line_vals(p))
                                 for p in self.product_ids]})
        return self.line_ids

    def _line_template(self, line):
        return line.template_id or self.template_id

    def _line_manual(self, line):
        manual = self._manual_payload()
        # per-line values override defaults when non-empty
        manual.update(self._manual_payload_from(line))
        if line.msds_id:
            pass
        return manual

    def line_specs(self):
        self.ensure_one()
        out = []
        for line in self._ensure_lines():
            template = self._line_template(line)
            if not template:
                raise UserError("批次明细缺少标签模板。")
            if not line.product_id:
                raise UserError("批次明细缺少产品。")
            out.append({
                "line": line,
                "product": line.product_id.sudo(),
                "template": template.sudo(),
                "copies": max(1, int(line.copies or self.copies or 1)),
                "manual": self._line_manual(line),
                "msds_id": line.msds_id.id if line.msds_id else False,
            })
        return out

    def _validate_and_log(self):
        self.ensure_one()
        access.check_download(self.env, "ghs_label")
        specs = self.line_specs()
        if not self.preview_only:
            from ..models.ghs_label import published_msds_for
            blockers = []
            docs = {}
            for spec in specs:
                template = spec["template"]
                product = spec["product"]
                doc = spec["msds_id"] and self.env["msds.document"].sudo().browse(
                    spec["msds_id"]) or None
                if doc and doc.product_tmpl_id.id == product.id \
                        and doc.state == "published":
                    docs[(product.id, template.id, doc.id)] = doc
                    continue
                try:
                    doc = published_msds_for(self.env, product, template)
                    docs[(product.id, template.id, doc.id)] = doc
                except UserError:
                    blockers.append(product.name)
            if blockers:
                raise UserError(
                    "以下产品没有匹配所选模板/语言的已发布 MSDS，无法正式批量打印：%s"
                    % "、".join(sorted(set(blockers))))
            Log = self.env["ghs.label.print.log"].sudo()
            for (pid, tid, did), doc in docs.items():
                matching_copies = sum(
                    s["copies"] for s in specs
                    if s["product"].id == pid and s["template"].id == tid
                    and (not s["msds_id"] or s["msds_id"] == did))
                line_batch = next(
                    (self._manual_payload_from(s["line"]).get(
                        "production_batch") for s in specs
                     if s["product"].id == pid and s["template"].id == tid), "")
                Log.create({
                    "product_tmpl_id": pid,
                    "template_id": tid,
                    "msds_id": did,
                    "msds_version": doc.version,
                    "lot_name": line_batch or "",
                    "copies": matching_copies,
                    "source": "wizard",
                })
        return specs

    def action_pdf(self):
        self._validate_and_log()
        return {"type": "ir.actions.act_url",
                "url": "/chemdoc_studio/label/batch/pdf/%s" % self.id,
                "target": "new"}

    def action_png_zip(self):
        self._validate_and_log()
        return {"type": "ir.actions.act_url",
                "url": "/chemdoc_studio/label/batch/png/%s" % self.id,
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
