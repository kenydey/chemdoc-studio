# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models
from odoo.exceptions import AccessError

from ..services import access
from ..services import formula_sync


class ChemdocFormulaVersion(models.Model):
    _name = "chemdoc.formula.version"
    _description = "ChemDoc Formula Version / Snapshot"
    _order = "product_tmpl_id, version desc, id desc"
    _rec_name = "name"

    name = fields.Char(compute="_compute_name", store=True)
    product_tmpl_id = fields.Many2one(
        "product.template", "Product", required=True, ondelete="cascade",
        index=True)
    version = fields.Integer("Version", required=True, default=1)
    revision_date = fields.Date(
        "Revision Date", required=True, default=fields.Date.today)
    change_note = fields.Text("Change Note / 修订说明")
    source = fields.Selection(
        [("manual", "手动保存"), ("msds_auto", "MSDS 生成自动快照")],
        default="manual", required=True, readonly=True)
    formula_fingerprint = fields.Char("Formula Fingerprint", readonly=True)
    line_ids = fields.One2many(
        "chemdoc.formula.version.line", "version_id", "Formula Snapshot Lines")
    line_count = fields.Integer(compute="_compute_line_count", store=True)
    measured_snapshot_json = fields.Text(
        "实测数据快照 (JSON)", readonly=True,
        help="保存该配方版本时的产品实测数据/混合物试验数据与证据元数据快照。")
    process_note = fields.Text("工艺备注")
    msds_ids = fields.One2many("msds.document", "formula_version_id",
                               "Linked MSDS")
    msds_count = fields.Integer(compute="_compute_msds_count")
    is_current = fields.Boolean(compute="_compute_is_current",
                                string="Current")
    created_by = fields.Many2one("res.users", default=lambda self: self.env.user,
                                 readonly=True)
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company)

    @api.depends("product_tmpl_id.name", "version")
    def _compute_name(self):
        for rec in self:
            rec.name = "%s - 配方 v%s" % (
                rec.product_tmpl_id.name or "", rec.version or 1)

    @api.depends("line_ids")
    def _compute_line_count(self):
        for rec in self:
            rec.line_count = len(rec.line_ids)

    def _compute_msds_count(self):
        for rec in self:
            rec.msds_count = len(rec.msds_ids)

    def _compute_is_current(self):
        max_by_product = {}
        for rec in self.sudo().search([]):
            pid = rec.product_tmpl_id.id
            max_by_product[pid] = max(max_by_product.get(pid, 0), rec.version or 0)
        for rec in self:
            rec.is_current = (rec.version or 0) == max_by_product.get(
                rec.product_tmpl_id.id, 0)

    def get_lines_snapshot(self):
        self.ensure_one()
        return [{
            "raw_product_id": line.raw_product_id.id or False,
            "substance_id": line.substance_id.id or False,
            "substance_name_zh": line.substance_name_zh or "",
            "substance_name_en": line.substance_name_en or "",
            "cas_number": line.cas_number or "",
            "percent": line.percent or 0.0,
            "function": line.function or "",
            "hazard_status": line.hazard_status or "",
            "hazard_reason": line.hazard_reason or "",
        } for line in self.line_ids]

    @api.model
    def _measured_snapshot(self, product):
        data = {}
        skip_types = ("binary", "many2many", "one2many", "many2one")
        for fname, field in product._fields.items():
            if not fname.startswith("measured_"):
                continue
            if field.type in skip_types:
                continue
            if fname.endswith("_attachment"):
                continue
            value = product[fname]
            if value in (None, "", False, 0, 0.0):
                continue
            if hasattr(value, "isoformat"):
                value = value.isoformat()
            data[fname] = value
        return data

    @api.model
    def create_snapshot(self, product, revision_date=None, change_note="",
                        source="manual", process_note="", lines=None):
        product = product.sudo()
        if not product or not product.exists():
            raise AccessError("产品不存在。")
        last = self.sudo().search(
            [("product_tmpl_id", "=", product.id)],
            order="version desc, id desc", limit=1)
        version = (last.version or 0) + 1 if last else 1
        lines = list(product.formula_line_ids if lines is None else lines)
        fingerprint = product.formula_fingerprint or formula_sync.formula_fingerprint(
            [(line.raw_product_id.id or line.cas_number or line.id,
              line.percent) for line in lines])
        line_vals = []
        for idx, line in enumerate(lines, start=1):
            line_vals.append((0, 0, {
                "sequence": idx * 10,
                "raw_product_id": line.raw_product_id.id or False,
                "substance_id": line.substance_id.id or False,
                "substance_name_zh": line.substance_name_zh or "",
                "substance_name_en": line.substance_name_en or "",
                "cas_number": line.cas_number or "",
                "percent": line.percent or 0.0,
                "function": line.function or "",
                "hazard_status": line.hazard_status or False,
                "hazard_reason": line.hazard_reason or "",
            }))
        return self.sudo().create({
            "product_tmpl_id": product.id,
            "version": version,
            "revision_date": revision_date or fields.Date.today(),
            "change_note": change_note or "",
            "source": source,
            "process_note": process_note or "",
            "formula_fingerprint": fingerprint,
            "line_ids": line_vals,
            "measured_snapshot_json": json.dumps(
                self._measured_snapshot(product), ensure_ascii=False,
                default=str, sort_keys=True),
            "created_by": self.env.user.id,
            "company_id": self.env.company.id,
        })

    @api.model
    def ensure_snapshot(self, product, source="msds_auto", change_note="",
                        revision_date=None):
        """Return latest snapshot matching current formula, else create one."""
        product = product.sudo()
        if not product or not product.exists():
            return self.sudo().browse()
        fingerprint = product.formula_fingerprint or formula_sync.formula_fingerprint(
            [(line.raw_product_id.id or line.cas_number or line.id,
              line.percent) for line in product.formula_line_ids])
        latest = self.sudo().search(
            [("product_tmpl_id", "=", product.id)],
            order="version desc, id desc", limit=1)
        measured_json = json.dumps(
            self._measured_snapshot(product), ensure_ascii=False,
            default=str, sort_keys=True)
        if (latest and latest.formula_fingerprint == fingerprint
                and latest.line_ids
                and (latest.measured_snapshot_json or "{}") == measured_json):
            return latest
        note = change_note or (
            "MSDS 生成自动快照" if source == "msds_auto" else "")
        if latest:
            note = change_note or (
                "配方/实测数据变更自动快照（上一版本 v%s）" % latest.version)
        return self.create_snapshot(
            product, revision_date=revision_date, change_note=note,
            source=source, lines=product.formula_line_ids)

    def action_open_msds(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "MSDS Documents",
            "res_model": "msds.document",
            "view_mode": "list,form",
            "domain": [("formula_version_id", "=", self.id)],
        }


class ChemdocFormulaVersionLine(models.Model):
    _name = "chemdoc.formula.version.line"
    _description = "ChemDoc Formula Version Snapshot Line"
    _order = "version_id, sequence, id"

    version_id = fields.Many2one(
        "chemdoc.formula.version", "Version", required=True,
        ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    raw_product_id = fields.Many2one("product.template", "Raw Material")
    substance_id = fields.Many2one("chemical.substance", "Substance")
    substance_name_zh = fields.Char("中文名称")
    substance_name_en = fields.Char("英文名称")
    cas_number = fields.Char("CAS 号")
    percent = fields.Float("百分比", digits=(16, 4))
    function = fields.Char("作用")
    hazard_status = fields.Char("危险判定快照")
    hazard_reason = fields.Char("判定原因快照")
    product_tmpl_id = fields.Many2one(
        "product.template", related="version_id.product_tmpl_id",
        store=True, readonly=True)
