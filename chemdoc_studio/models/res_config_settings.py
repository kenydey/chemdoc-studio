from odoo import fields, models

from ..services import pubchem


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    chemdoc_pubchem_enabled = fields.Boolean(
        "Enable PubChem Fallback", default=True,
        config_parameter="chemdoc_studio.api.pubchem.enabled")
    chemdoc_pubchem_base_url = fields.Char(
        "PubChem Base URL", default=pubchem.DEFAULT_BASE_URL,
        config_parameter="chemdoc_studio.api.pubchem.base_url")
    chemdoc_pubchem_timeout = fields.Integer(
        "PubChem Timeout (s)", default=10,
        config_parameter="chemdoc_studio.api.pubchem.timeout")
    # Reserved for later batches (EPA CTX / ECHA): key fields are masked.
    chemdoc_epa_ctx_enabled = fields.Boolean(
        "Enable EPA CTX", default=False,
        config_parameter="chemdoc_studio.api.epa_ctx.enabled")
    chemdoc_epa_ctx_api_key = fields.Char(
        "EPA CTX API Key",
        config_parameter="chemdoc_studio.api.epa_ctx.api_key")
    chemdoc_cache_days = fields.Integer(
        "External Cache Expiry (days)", default=180,
        config_parameter="chemdoc_studio.cache_days")

    def action_test_pubchem(self):
        self.ensure_one()
        result = pubchem.probe(self.chemdoc_pubchem_base_url or pubchem.DEFAULT_BASE_URL,
                               self.chemdoc_pubchem_timeout or 10)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"title": "PubChem",
                       "message": "%s (%s)" % (result["status"], result["detail"]),
                       "type": "success" if result["status"] == "ok" else "danger",
                       "sticky": False},
        }
