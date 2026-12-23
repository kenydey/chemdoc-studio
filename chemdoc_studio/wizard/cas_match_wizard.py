from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import pubchem


class CasMatchWizard(models.TransientModel):
    _name = "cas.match.wizard"
    _description = "CAS Match Candidates"

    query = fields.Char("Name or CAS", required=True)
    target_model = fields.Char(required=True)
    target_id = fields.Integer(required=True)
    candidate_ids = fields.Many2many("chemical.substance", string="Candidates")
    selected_id = fields.Many2one("chemical.substance", "Selected")
    message = fields.Char(readonly=True)

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        query = vals.get("query") or self.env.context.get("default_query", "")
        scored = self.env["chemical.substance"].search_candidates(query)
        vals["candidate_ids"] = [(6, 0, [r.id for _s, r in scored])]
        if scored:
            vals["selected_id"] = scored[0][1].id
            vals["message"] = "%d local candidate(s)" % len(scored)
        else:
            vals["message"] = "No local hit. Use external search (PubChem)."
        return vals

    def action_search_local(self):
        self.ensure_one()
        scored = self.env["chemical.substance"].search_candidates(self.query)
        self.candidate_ids = [(6, 0, [r.id for _s, r in scored])]
        self.selected_id = scored[0][1].id if scored else False
        self.message = "%d local candidate(s)" % len(scored)
        return self._reopen()

    def action_search_pubchem(self):
        self.ensure_one()
        params = self.env["ir.config_parameter"].sudo()
        if params.get_param("chemdoc_studio.api.pubchem.enabled", "True") != "True":
            raise UserError("PubChem fallback is disabled in ChemDoc Studio settings.")
        base_url = params.get_param("chemdoc_studio.api.pubchem.base_url",
                                    pubchem.DEFAULT_BASE_URL)
        timeout = int(params.get_param("chemdoc_studio.api.pubchem.timeout", "10"))
        try:
            results = pubchem.search_by_name(self.query, base_url, timeout)
        except Exception as exc:  # noqa: BLE001
            raise UserError("PubChem query failed: %s" % exc) from exc
        Substance = self.env["chemical.substance"].sudo()
        created = self.env["chemical.substance"]
        for res in results:
            if not res.get("cas"):
                continue
            rec = Substance.search([("cas", "=", res["cas"])], limit=1)
            if not rec:
                rec = Substance.create({k: res[k] for k in
                                        ("cas", "name_zh", "name_en", "mf",
                                         "aliases", "hazard_category", "source")})
            created |= rec
        self.candidate_ids = [(6, 0, created.ids)]
        self.selected_id = created[:1].id
        self.message = "PubChem: %d result(s) cached locally" % len(created)
        return self._reopen()

    def action_confirm(self):
        self.ensure_one()
        if not self.selected_id:
            raise UserError("Select a candidate first.")
        target = self.env[self.target_model].browse(self.target_id)
        target.substance_id = self.selected_id
        return {"type": "ir.actions.act_window_close"}

    def _reopen(self):
        return {"type": "ir.actions.act_window", "res_model": self._name,
                "res_id": self.id, "view_mode": "form", "target": "new"}
