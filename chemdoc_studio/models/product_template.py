from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    substance_id = fields.Many2one("chemical.substance", "Chemical Substance")
    cas_number = fields.Char("CAS Number", related="substance_id.cas", store=True)
    cas_match_query = fields.Char("CAS Match (name or CAS)")

    def action_cas_match(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "CAS Match",
            "res_model": "cas.match.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_query": self.cas_match_query or self.name,
                        "default_target_model": "product.template",
                        "default_target_id": self.id},
        }
