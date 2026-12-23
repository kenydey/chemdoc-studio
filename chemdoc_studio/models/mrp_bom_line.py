from odoo import api, fields, models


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
