from odoo import api, fields, models

from ..services import formula_sync


class MrpBom(models.Model):
    _inherit = "mrp.bom"

    # Formula -> BOM synchronisation is one-way (see
    # product.template._chemdoc_sync_to_bom). BOM edits never write back to
    # the ChemDoc formula table or invalidate MSDS revisions.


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

    def _chemdoc_refresh_percent(self):
        """Keep the BOM-line Formula % display in step with its own quantity.

        One-way contract: this only updates the BOM line, never the formula
        table. Formula % = BOM qty / formula base qty x 100.
        """
        if self.env.context.get("chemdoc_syncing"):
            return
        for line in self:
            product = line.bom_id.sudo().product_tmpl_id
            base = (product.formula_base_qty
                    or line.bom_id.product_qty
                    or formula_sync.DEFAULT_BASE_QTY)
            percent = formula_sync.qty_to_percent(line.product_qty, base)
            if abs((line.percent or 0.0) - percent) > 1e-9:
                line.with_context(chemdoc_syncing=True).write(
                    {"percent": percent})

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._chemdoc_refresh_percent()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if {"product_qty", "product_id", "bom_id"} & set(vals):
            self._chemdoc_refresh_percent()
        return res
