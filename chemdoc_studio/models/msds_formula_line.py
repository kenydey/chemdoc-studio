from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MsdsFormulaLine(models.Model):
    """Independent formula table line (plan section 6: master data).

    One line per component of a finished product. The raw material product
    carries the CAS via its master data; a substance-only placeholder is
    allowed before the raw material is created, but must be linked to a
    raw product before MSDS publishing (enforced in batch 2).
    """
    _name = "msds.formula.line"
    _description = "配方行"
    _order = "product_tmpl_id, sequence, id"

    product_tmpl_id = fields.Many2one(
        "product.template", "成品", required=True,
        ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    raw_product_id = fields.Many2one(
        "product.template", "原料产品",
        help="Archived raw material; its master data provides the CAS number.")
    substance_name_zh = fields.Char(
        "中文名称", related="substance_id.name_zh", store=True, readonly=True)
    substance_name_en = fields.Char(
        "英文名称", related="substance_id.name_en", store=True, readonly=True)
    cas_number = fields.Char(
        "CAS 号", index=True,
        help="输入 CAS 号后自动匹配化学物质并带出中文名称、英文名称；也可直接选择化学物质或原料产品。")
    substance_id = fields.Many2one(
        "chemical.substance", "化学物质", index=True,
        help="根据 CAS 号或原料产品自动填写，也可手动选择。")
    percent = fields.Float("百分比", digits=(16, 4), required=True)
    function = fields.Char(
        "作用", help="配方中的作用，例如溶剂、树脂、助剂。")
    hazard_status = fields.Selection(
        [("hazardous", "危险化学品"), ("non_hazardous", "非危化学品"),
         ("unknown", "未知")],
        string="危险化学品判定", readonly=True, copy=False,
        help="由 MSDS-Generator 同源成分危险判定引擎计算：本地危险化学品信息表、GHS 分类、H 码、cut-off、理化/毒理/生态原始数据及水溶液规则。")
    hazard_reason = fields.Char(
        "判定原因", readonly=True, copy=False,
        help="成分危险化学品判定的依据/原因。")

    @api.model
    def _find_substance_by_cas(self, cas):
        cas = (cas or "").strip()
        if not cas:
            return self.env["chemical.substance"]
        return self.env["chemical.substance"].sudo().search(
            [("cas", "=ilike", cas)], limit=1)

    @api.model
    def _prepare_identity_vals(self, vals):
        """Fill CAS / chemical substance / names from whichever is entered."""
        vals = dict(vals)
        cas = vals.get("cas_number")
        if isinstance(cas, str):
            cas = cas.strip()
            vals["cas_number"] = cas or False
        if vals.get("cas_number"):
            sub = self._find_substance_by_cas(vals["cas_number"])
            if sub:
                vals["substance_id"] = sub.id
                vals["cas_number"] = sub.cas
            else:
                vals["substance_id"] = False
            return vals
        if "substance_id" in vals:
            if vals.get("substance_id"):
                sub = self.env["chemical.substance"].sudo().browse(
                    vals["substance_id"])
                if sub.exists():
                    vals["cas_number"] = sub.cas or False
            return vals
        if "cas_number" in vals and not vals.get("cas_number"):
            vals["substance_id"] = False
            return vals
        if vals.get("raw_product_id"):
            raw = self.env["product.template"].sudo().browse(
                vals["raw_product_id"])
            if raw.substance_id:
                vals["substance_id"] = raw.substance_id.id
                vals["cas_number"] = raw.substance_id.cas or False
        return vals

    @api.onchange("raw_product_id")
    def _onchange_raw_product_id(self):
        if self.raw_product_id and self.raw_product_id.substance_id:
            self.substance_id = self.raw_product_id.substance_id
            self.cas_number = self.substance_id.cas

    @api.onchange("substance_id")
    def _onchange_substance_id(self):
        if self.substance_id:
            self.cas_number = self.substance_id.cas

    @api.onchange("cas_number")
    def _onchange_cas_number(self):
        cas = (self.cas_number or "").strip()
        if not cas:
            return
        if (self.substance_id
                and (self.substance_id.cas or "").strip().lower() == cas.lower()):
            return
        sub = self._find_substance_by_cas(cas)
        if sub:
            self.substance_id = sub
            self.cas_number = sub.cas
        else:
            self.substance_id = False
            return {"warning": {
                "title": "未找到化学物质",
                "message": "CAS 号 %s 未在化学物质库中匹配到记录，请检查 CAS 号，或手动选择化学物质。" % cas,
            }}

    @api.constrains("percent")
    def _check_percent(self):
        for line in self:
            if not 0 < line.percent <= 100:
                raise ValidationError(
                    "Formula percent must be in (0, 100], got %s." % line.percent)

    # -- sync triggers: direct line CRUD (outside the product form) -------
    # The product form saves lines through product.template write, which
    # validates + syncs once; direct CRUD validates + syncs per parent.
    # Bulk programmatic creation can pass context chemdoc_skip_formula_check.
    def _chemdoc_recompute_hazard_status(self, parents):
        """Recalculate ingredient hazard status for all lines of parents."""
        from ..services import hazard_classification

        for parent in parents or []:
            lines = parent.sudo().formula_line_ids
            if not lines:
                continue
            comps = []
            for line in lines:
                substance = (line.raw_product_id.substance_id
                             or line.substance_id)
                raw = (hazard_classification.parse_ghs_json(substance)
                       if substance else {})
                name_zh = (line.substance_name_zh
                           or (substance.name_zh if substance else "")
                           or (line.raw_product_id.name
                               if line.raw_product_id else ""))
                name_en = (line.substance_name_en
                           or (substance.name_en if substance else ""))
                comps.append({
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "cas": line.cas_number or "",
                    "percent": line.percent,
                    "ghs": raw,
                    "hazard_category": (substance.hazard_category
                                        if substance else ""),
                })
            results = hazard_classification.determine_component_statuses(comps)
            for line, result in zip(lines, results):
                vals = {}
                if (line.hazard_status or "") != result["status"]:
                    vals["hazard_status"] = result["status"]
                reason = result.get("reason") or ""
                if (line.hazard_reason or "") != reason:
                    vals["hazard_reason"] = reason
                if vals:
                    line.sudo().with_context(chemdoc_syncing=True).write(vals)

    def _after_change(self, parents):
        if self.env.context.get("chemdoc_syncing") or \
                self.env.context.get("chemdoc_skip_formula_check"):
            return
        for parent in parents:
            parent._chemdoc_validate_and_sync()

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [self._prepare_identity_vals(v) for v in vals_list]
        lines = super().create(vals_list)
        lines._after_change(lines.mapped("product_tmpl_id"))
        return lines

    def write(self, vals):
        parents = self.mapped("product_tmpl_id")
        vals = self._prepare_identity_vals(vals)
        res = super().write(vals)
        self._after_change(parents | self.mapped("product_tmpl_id"))
        return res

    def unlink(self):
        parents = self.mapped("product_tmpl_id")
        res = super().unlink()
        self._after_change(parents)
        return res
