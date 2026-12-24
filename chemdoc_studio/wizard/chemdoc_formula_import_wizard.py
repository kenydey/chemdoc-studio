# -*- coding: utf-8 -*-
import base64
import json

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..services import access, formula_import


class ChemdocFormulaImportWizard(models.TransientModel):
    _name = "chemdoc.formula.import.wizard"
    _description = "Import Formula from Excel/CSV"

    product_id = fields.Many2one(
        "product.template", "Product", required=True)
    upload_file = fields.Binary("Excel/CSV 文件")
    filename = fields.Char()
    import_mode = fields.Selection(
        [("replace", "替换现有配方"), ("append", "追加到现有配方")],
        default="replace", required=True)
    preview_text = fields.Text("解析预览", readonly=True)
    parsed_json = fields.Text("已解析数据", readonly=True)
    parsed_info = fields.Char("解析结果", readonly=True)
    preview_done = fields.Boolean(readonly=True)

    def _parse(self):
        self.ensure_one()
        if not self.upload_file:
            raise UserError("请上传 Excel(.xlsx) 或 CSV 文件。")
        data = formula_import.binary_bytes(self.upload_file)
        try:
            lines = formula_import.parse_file(self.filename or "", data)
        except ValueError as exc:
            raise UserError(str(exc))
        if not lines:
            raise UserError("文件中没有解析到配方行；请检查表头是否包含 CAS/中文名/百分比等列。")
        info = "解析到 %d 行配方" % len(lines)
        bad = sum(1 for l in lines if l.get("errors"))
        if bad:
            info += "，其中 %d 行有格式问题（导入时会失败）" % bad
        self.write({
            "parsed_json": json.dumps(lines, ensure_ascii=False),
            "preview_text": formula_import.preview_lines(lines),
            "parsed_info": info,
            "preview_done": True,
        })
        return lines

    def action_parse(self):
        self._parse()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name, "res_id": self.id,
            "view_mode": "form", "target": "new",
        }

    def action_import(self):
        self.ensure_one()
        if not (access.user_can_edit(self.env, "formula")
                or access.user_can_edit(self.env, "raw_material")):
            raise AccessError("当前账号没有编辑配方的权限。")
        if not self.parsed_json:
            self._parse()
        lines = json.loads(self.parsed_json or "[]")
        errors = []
        for line in lines:
            errors.extend(line.get("errors") or [])
        if errors:
            raise UserError("存在格式错误，请修正文件后重新导入：\n"
                            + "\n".join(errors[:10]))
        product = self.product_id.sudo()
        Product = self.env["product.template"].sudo()
        Line = self.env["msds.formula.line"].sudo()
        if self.import_mode == "replace":
            existing = Line.search([("product_tmpl_id", "=", product.id)])
            if existing:
                existing.with_context(chemdoc_skip_formula_check=True).unlink()
        vals_list = []
        for line in lines:
            raw = None
            if line.get("raw_hint"):
                raw = Product.search([
                    "|", ("default_code", "=", line["raw_hint"]),
                    ("name", "=", line["raw_hint"])], limit=1)
            if not raw and line.get("cas_number"):
                raw = Product.search([
                    ("substance_id.cas", "=ilike", line["cas_number"])],
                    limit=1)
            vals = {
                "product_tmpl_id": product.id,
                "cas_number": line.get("cas_number") or False,
                "percent": line.get("percent"),
                "function": line.get("function") or "",
                "raw_product_id": raw.id if raw else False,
            }
            # create identity from CAS first; set names if substance not found
            vals_list.append(vals)
        if not vals_list:
            raise UserError("没有可导入的配方行。")
        created = Line.with_context(
            chemdoc_skip_formula_check=True).create(vals_list)
        for line, rec in zip(lines, created):
            if not rec.substance_id:
                rec.with_context(chemdoc_skip_formula_check=True).write({
                    "substance_name_zh": line.get("name_zh") or "",
                    "substance_name_en": line.get("name_en") or "",
                    "cas_number": line.get("cas_number") or "",
                    "substance_id": False,
                })
        # validate total / fingerprint / BOM / hazard in one pass
        product.with_context(chemdoc_syncing=True)._chemdoc_validate_and_sync()
        return {
            "type": "ir.actions.act_window",
            "name": "产品",
            "res_model": "product.template",
            "res_id": product.id,
            "view_mode": "form",
            "target": "current",
        }
