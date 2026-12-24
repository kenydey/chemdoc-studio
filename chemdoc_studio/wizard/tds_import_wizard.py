# -*- coding: utf-8 -*-
import base64
import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import access, legacy_doc_import, msds_workflow


class TdsImportWizard(models.TransientModel):
    _name = "tds.import.wizard"
    _description = "Import Legacy TDS File (PDF/Word/TXT/JSON)"

    product_id = fields.Many2one(
        "product.template", "Product", required=True)
    lang = fields.Selection(
        [("zh_CN", "Chinese"), ("en_US", "English")],
        default="zh_CN", required=True)
    upload_file = fields.Binary("TDS File (.pdf/.docx/.txt/.json)")
    filename = fields.Char()
    preview_text = fields.Text("解析预览", readonly=True)
    parsed_json = fields.Text("已解析数据", readonly=True)
    parsed_info = fields.Char("解析结果", readonly=True)
    preview_done = fields.Boolean(readonly=True)

    def _parse(self):
        self.ensure_one()
        if not self.upload_file:
            raise UserError("请上传 TDS 文件。")
        data = legacy_doc_import.binary_bytes(self.upload_file)
        text = legacy_doc_import.extract_file(self.filename or "", data)
        if not text.strip():
            raise UserError("未能从文件中提取到文本；扫描版 PDF 请先 OCR 或转成可复制文本。")
        parsed = legacy_doc_import.parse_tds_text(text)
        found = parsed.get("sections_found") or 0
        self.write({
            "parsed_json": json.dumps(parsed, ensure_ascii=False),
            "preview_text": legacy_doc_import.preview_text(text),
            "parsed_info": "识别到 %d / 9 个章节；文件名：%s"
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
        access.check_edit(self.env, "tds")
        if not self.parsed_json:
            self._parse()
        parsed = json.loads(self.parsed_json or "{}")
        sections = parsed.get("sections") or []
        if not any((s.get("content") or s.get("table_json")) for s in sections):
            raise UserError("文件中没有解析到 TDS 章节内容，无法导入。")
        Doc = self.env["tds.document"].sudo()
        existing = Doc.search([("product_tmpl_id", "=", self.product_id.id),
                               ("lang", "=", self.lang)])
        by_key = {s.get("section_key"): s for s in sections}
        def _content(key):
            s = by_key.get("section%d" % key) or {}
            return (s.get("content") or "").strip()
        doc = Doc.create({
            "product_tmpl_id": self.product_id.id,
            "version": msds_workflow.next_version(existing.mapped("version")),
            "state": "draft", "lang": self.lang,
            "description": _content(1),
            "application": _content(2),
            "usage": _content(4),
            "storage": _content(7),
            "legacy_import": True,
            "legacy_filename": self.filename or "",
            "section_ids": [(0, 0, {
                "sequence": (idx + 1) * 10,
                "section_key": s.get("section_key") or "",
                "title": s.get("title") or "",
                "content": s.get("content") or "",
                "table_json": s.get("table_json") or "",
            }) for idx, s in enumerate(sections)],
        })
        return {
            "type": "ir.actions.act_window",
            "name": doc.name,
            "res_model": "tds.document",
            "res_id": doc.id,
            "view_mode": "form",
            "target": "current",
        }
