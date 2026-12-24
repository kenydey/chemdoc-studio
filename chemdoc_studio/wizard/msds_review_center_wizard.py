# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import review_center


class MsdsReviewCenterWizard(models.TransientModel):
    _name = "msds.review.center.wizard"
    _description = "MSDS Review Center: Version Diff & Structured Sign-off"

    document_id = fields.Many2one(
        "msds.document", "MSDS Document", required=True, readonly=True,
        ondelete="cascade")
    document_lang = fields.Selection(related="document_id.lang", readonly=True)
    product_tmpl_id = fields.Many2one(
        related="document_id.product_tmpl_id", readonly=True)
    compare_document_id = fields.Many2one(
        "msds.document", "对比版本",
        domain="[('product_tmpl_id', '=', product_tmpl_id), "
               "('lang', '=', document_lang)]")
    check_line_ids = fields.One2many(
        "msds.review.check.line", "wizard_id", "结构化签核清单")
    diff_line_ids = fields.One2many(
        "msds.review.diff.line", "wizard_id", "版本差异")
    review_note = fields.Text("审核备注 / 签核意见")
    check_summary = fields.Char(compute="_compute_summary")
    diff_count = fields.Integer(compute="_compute_summary")
    signed_by = fields.Many2one(related="document_id.review_signed_by",
                                readonly=True)
    signed_at = fields.Datetime(related="document_id.review_signed_at",
                                readonly=True)
    document_fingerprint = fields.Char(
        related="document_id.fingerprint", readonly=True)

    @api.depends("check_line_ids.status", "diff_line_ids")
    def _compute_summary(self):
        for wiz in self:
            counts = review_center.checklist_summary(
                wiz.check_line_ids.read(["status"]))
            wiz.check_summary = "通过 %d · 提示 %d · 阻断 %d" % (
                counts.get("ok", 0), counts.get("warn", 0),
                counts.get("error", 0))
            wiz.diff_count = len(wiz.diff_line_ids)

    def _reload_action(self):
        return {
            "type": "ir.actions.act_window",
            "name": "MSDS 审核中心 / 版本对比",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _default_compare(self):
        self.ensure_one()
        doc = self.document_id
        return self.env["msds.document"].sudo().search([
            ("product_tmpl_id", "=", doc.product_tmpl_id.id),
            ("lang", "=", doc.lang),
            ("id", "!=", doc.id),
            ("version", "<", doc.version),
        ], order="version desc, id desc", limit=1)

    def _populate(self, keep_ack=None, keep_compare=False):
        self.ensure_one()
        doc = self.document_id
        if not keep_compare and not self.compare_document_id:
            self.compare_document_id = self._default_compare()
        if keep_ack is None:
            if (doc.review_fingerprint
                    and doc.review_fingerprint == doc.fingerprint):
                try:
                    keep_ack = json.loads(doc.review_ack_json or "{}") or {}
                except ValueError:
                    keep_ack = {}
            else:
                keep_ack = {}
        items = review_center.build_checklist(doc._review_checklist_data())
        self.env["msds.review.check.line"].sudo().search(
            [("wizard_id", "=", self.id)]).unlink()
        self.env["msds.review.diff.line"].sudo().search(
            [("wizard_id", "=", self.id)]).unlink()
        check_vals = []
        for item in items:
            check_vals.append((0, 0, {
                "sequence": item.get("sequence") or 10,
                "key": item.get("key") or "",
                "name": item.get("label") or "",
                "status": item.get("status") or "warn",
                "detail": item.get("detail") or "",
                "acknowledged": bool(keep_ack.get(item.get("key")))
                                  and item.get("status") == "warn",
            }))
        self.check_line_ids = check_vals
        if self.compare_document_id:
            changes = review_center.compare_documents(
                self.compare_document_id._review_snapshot_data(),
                doc._review_snapshot_data())
            diff_vals = []
            for seq, ch in enumerate(changes, start=1):
                diff_vals.append((0, 0, {
                    "sequence": seq * 10,
                    "section": ch.get("section") or "",
                    "field": ch.get("field") or "",
                    "old_value": (ch.get("old") or "")[:2000],
                    "new_value": (ch.get("new") or "")[:2000],
                    "kind": ch.get("kind") or "changed",
                }))
            self.diff_line_ids = diff_vals
        if not self.review_note and doc.review_note:
            self.review_note = doc.review_note

    def _current_ack_map(self):
        return {line.key: bool(line.acknowledged)
                for line in self.check_line_ids}

    def action_refresh(self):
        self.ensure_one()
        self._populate(keep_ack=self._current_ack_map(), keep_compare=True)
        self.check_line_ids.invalidate_recordset()
        return self._reload_action()

    def action_confirm_signoff(self):
        self.ensure_one()
        doc = self.document_id
        doc._check_technician()
        acks = self._current_ack_map()
        fresh = review_center.build_checklist(doc._review_checklist_data())
        errors = [i for i in fresh if i["status"] == "error"]
        if errors:
            raise UserError(
                "存在阻断项，不能签核：\n" + "\n".join(
                    "• %s：%s" % (i["label"], i["detail"]) for i in errors))
        unacked = [i for i in fresh if i["status"] == "warn"
                   and not acks.get(i["key"])]
        if unacked:
            raise UserError(
                "仍有提示项未确认，请勾选确认后再签核：\n" + "\n".join(
                    "• %s：%s" % (i["label"], i["detail"]) for i in unacked))
        doc.sudo().with_context(chemdoc_workflow=True).write({
            "review_checklist_json": json.dumps(
                fresh, ensure_ascii=False),
            "review_ack_json": json.dumps(acks, ensure_ascii=False),
            "review_note": self.review_note or "",
            "review_signed_by": self.env.user.id,
            "review_signed_at": fields.Datetime.now(),
            "review_fingerprint": doc.fingerprint,
        })
        doc.message_post(body=(
            "审核中心结构化签核完成：%s。%s"
            % (self.check_summary, (self.review_note or "").strip())))
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "审核签核完成",
                "message": "已记录签核清单与签核人；现在可以提交/发布 MSDS。",
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }


class MsdsReviewCheckLine(models.TransientModel):
    _name = "msds.review.check.line"
    _description = "MSDS Review Checklist Line"
    _order = "sequence, id"

    wizard_id = fields.Many2one(
        "msds.review.center.wizard", required=True, ondelete="cascade")
    sequence = fields.Integer(default=10)
    key = fields.Char()
    name = fields.Char("检查项")
    status = fields.Selection(
        [("ok", "通过"), ("warn", "提示"), ("error", "阻断")],
        default="warn")
    detail = fields.Text("说明")
    acknowledged = fields.Boolean("已确认")


class MsdsReviewDiffLine(models.TransientModel):
    _name = "msds.review.diff.line"
    _description = "MSDS Review Version Diff Line"
    _order = "sequence, id"

    wizard_id = fields.Many2one(
        "msds.review.center.wizard", required=True, ondelete="cascade")
    sequence = fields.Integer(default=10)
    section = fields.Char("章节/模块")
    field = fields.Char("字段")
    old_value = fields.Text("旧版本")
    new_value = fields.Text("新版本")
    kind = fields.Selection(
        [("changed", "修改"), ("added", "新增"), ("removed", "删除")],
        default="changed")
