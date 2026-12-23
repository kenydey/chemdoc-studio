from odoo import api, fields, models

from ..services import formula_sync


class MrpBom(models.Model):
    _inherit = "mrp.bom"

    def _chemdoc_sync_to_formula(self):
        """BOM-side edits sync back to the formula master data.

        Only for BOMs whose finished product already has a formula (the
        formula table is the master; a plain production BOM without a
        formula is left untouched). Percent = qty / base qty x 100, total
        validated, MSDS fingerprint/status updated. Guarded by the
        chemdoc_syncing context to prevent sync loops.
        """
        if self.env.context.get("chemdoc_syncing"):
            return
        FormulaLine = self.env["msds.formula.line"].with_context(
            chemdoc_syncing=True)
        for bom in self:
            product = bom.product_tmpl_id
            if not product or not product.formula_line_ids:
                continue
            base_qty = product.formula_base_qty or bom.product_qty
            bom_lines = [{"key": bl.product_id.product_tmpl_id.id,
                          "qty": bl.product_qty} for bl in bom.bom_line_ids]
            formula_lines = [{"key": line.raw_product_id.id or None,
                              "percent": line.percent, "id": line.id}
                             for line in product.formula_line_ids]
            plan = formula_sync.plan_bom_to_formula(
                bom_lines, formula_lines, base_qty)
            for item in plan["create"]:
                raw = self.env["product.template"].browse(item["key"])
                FormulaLine.create({
                    "product_tmpl_id": product.id,
                    "raw_product_id": raw.id,
                    "substance_id": raw.substance_id.id or False,
                    "percent": item["percent"],
                })
            for item in plan["update"]:
                FormulaLine.browse(item["id"]).write(
                    {"percent": item["percent"]})
            if plan["delete"]:
                FormulaLine.browse(plan["delete"]).unlink()
            # keep BOM line percent fields in step, then validate + mark
            for bl in bom.bom_line_ids:
                percent = formula_sync.qty_to_percent(bl.product_qty, base_qty)
                if bl.percent != percent:
                    bl.with_context(chemdoc_syncing=True).write(
                        {"percent": percent})
            product._chemdoc_validate_total()
            product._chemdoc_update_fingerprint()


class MrpBomLine(models.Model):
    _inherit = "mrp.bom.line"

    substance_id = fields.Many2one("chemical.substance", "Chemical Substance")
    cas_number = fields.Char("CAS Number", related="substance_id.cas", store=True)
    percent = fields.Float("Formula %", digits=(16, 4))
    cas_match_query = fields.Char("CAS Match (name or CAS)")

    @api.onchange("cas_match_query")
    def _onchange_cas_match_query(self):
        if not self.cas_match_query:
            return
        scored = self.env["chemical.substance"].search_candidates(self.cas_match_query)
        from ..services import matching
        kind, row = matching.classify_match(
            [(s, {"id": r.id}) for s, r in scored])
        if kind == "unique":
            self.substance_id = scored[0][1]
        # ambiguous / none: user clicks the match button to open the wizard

    def action_cas_match(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "CAS Match",
            "res_model": "cas.match.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_query": self.cas_match_query
                        or self.product_id.display_name,
                        "default_target_model": "mrp.bom.line",
                        "default_target_id": self.id},
        }

    # -- BOM -> formula sync triggers --------------------------------------
    def _chemdoc_after_change(self, boms):
        if self.env.context.get("chemdoc_syncing"):
            return
        boms._chemdoc_sync_to_formula()

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._chemdoc_after_change(lines.mapped("bom_id"))
        return lines

    def write(self, vals):
        res = super().write(vals)
        if {"product_qty", "product_id"} & set(vals):
            self._chemdoc_after_change(self.mapped("bom_id"))
        return res

    def unlink(self):
        boms = self.mapped("bom_id")
        res = super().unlink()
        self._chemdoc_after_change(boms)
        return res
