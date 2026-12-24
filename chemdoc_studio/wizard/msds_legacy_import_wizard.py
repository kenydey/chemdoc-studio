# -*- coding: utf-8 -*-
import base64
import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import access, legacy_doc_import, msds_workflow


class MsdsLegacyImportWizard(models.TransientModel):
    _name = "msds.legacy.import.wizard"
    _description = "Import Legacy MSDS File (PDF/Word/TXT/JSON)"

    product_id = fields.Many2one(
        "product.template", "Product", required=True)
    lang = fields.Selection(
        [("zh_CN", "Chinese"), ("en_US", "English")],
        default="zh_CN", required=True)
    upload_file = fields.Binary("MSDS File (.pdf/.docx/.txt/.json)")
    filename = fields.Char()
    preview_text = fields.Text("解析预览", readonly=True)
    parsed_json = fields.Text("已解析数据", readonly=True)
    parsed_info = fields.Char("解析结果", readonly=True)
    preview_done = fields.Boolean(readonly=True)

    def _parse(self):
        self.ensure_one()
        if not self.upload_file:
            raise UserError("请上传 MSDS 文件。")
        data = legacy_doc_import.binary_bytes(self.upload_file)
        text = legacy_doc_import.extract_file(self.filename or "", data)
        if not text.strip():
            raise UserError("未能从文件中提取到文本；扫描版 PDF 请先 OCR 或转成可复制文本。")
        parsed = legacy_doc_import.parse_msds_text(text)
        found = parsed.get("sections_found") or 0
        self.write({
            "parsed_json": json.dumps(parsed, ensure_ascii=False),
            "preview_text": legacy_doc_import.preview_text(text),
            "parsed_info": "识别到 %d / 16 个章节；文件名：%s"
                           % (found, self.filename or ""),
            "preview_done": True,
        })
        return parsed

    def action_parse(self):
        self._parse()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name, "res_id": self.id,
            "view_mode": "form", "target": "new",
        }

    def action_import(self):
        self.ensure_one()
        access.check_edit(self.env, "msds")
        if not self.parsed_json:
            self._parse()
        parsed = json.loads(self.parsed_json or "{}")
        sections = parsed.get("sections") or []
        if not any(s.get("rows") for s in sections):
            raise UserError("文件中没有解析到 MSDS 章节内容，无法导入。")
        Doc = self.env["msds.document"].sudo()
        product = self.product_id.sudo()
        existing = Doc.search([("product_tmpl_id", "=", product.id),
                               ("lang", "=", self.lang)])
        version = self.env["chemdoc.formula.version"].sudo().ensure_snapshot(
            product, source="msds_auto")
        assessment = {"input_valid": True, "label": {}, "hazards": [],
                      "warnings": ["历史文件导入，分类/标签字段需人工核对"],
                      "transport": {}}
        fingerprint = msds_workflow.document_fingerprint(
            sections, assessment, product.formula_fingerprint)
        doc = Doc.create({
            "product_tmpl_id": product.id,
            "version": msds_workflow.next_version(existing.mapped("version")),
            "state": "draft", "lang": self.lang,
            "sections_json": json.dumps(sections, ensure_ascii=False),
            "classification_json": json.dumps(assessment, ensure_ascii=False),
            "formula_fingerprint": product.formula_fingerprint,
            "formula_version_id": version.id if version else False,
            "fingerprint": fingerprint,
            "generated_by": self.env.user.id,
            "unresolved_text": "历史文件导入：分类/标签/运输等字段需人工核对后再发布。",
            "legacy_import": True,
            "legacy_filename": self.filename or "",
        })
        return {
            "type": "ir.actions.act_window",
            "name": doc.name,
            "res_model": "msds.document",
            "res_id": doc.id,
            "view_mode": "form",
            "target": "current",
        }
