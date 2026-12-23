from odoo import fields, models
from odoo.exceptions import AccessError

from ..services import external_sources, pubchem


def _notify(title, result):
    return {
        "type": "ir.actions.client",
        "tag": "display_notification",
        "params": {"title": title,
                   "message": "%s (%s)" % (result["status"],
                                           result["detail"]),
                   "type": "success" if result["status"] == "ok"
                   else "danger",
                   "sticky": False},
    }


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # -- PubChem (batch 0) -------------------------------------------------
    chemdoc_pubchem_enabled = fields.Boolean(
        "Enable PubChem Fallback", default=True,
        config_parameter="chemdoc_studio.api.pubchem.enabled")
    chemdoc_pubchem_base_url = fields.Char(
        "PubChem Base URL", default=pubchem.DEFAULT_BASE_URL,
        config_parameter="chemdoc_studio.api.pubchem.base_url")
    chemdoc_pubchem_timeout = fields.Integer(
        "PubChem Timeout (s)", default=10,
        config_parameter="chemdoc_studio.api.pubchem.timeout")
    chemdoc_pubchem_priority = fields.Integer(
        "PubChem Priority", default=10,
        config_parameter="chemdoc_studio.api.pubchem.priority")
    # -- EPA CTX (batch 2.5) -----------------------------------------------
    chemdoc_epa_ctx_enabled = fields.Boolean(
        "Enable EPA CTX", default=False,
        config_parameter="chemdoc_studio.api.epa_ctx.enabled")
    chemdoc_epa_ctx_api_key = fields.Char(
        "EPA CTX API Key",
        config_parameter="chemdoc_studio.api.epa_ctx.api_key")
    chemdoc_epa_ctx_base_url = fields.Char(
        "EPA CTX Base URL", default=external_sources.EPA_DEFAULT_BASE_URL,
        config_parameter="chemdoc_studio.api.epa_ctx.base_url")
    chemdoc_epa_ctx_timeout = fields.Integer(
        "EPA CTX Timeout (s)", default=10,
        config_parameter="chemdoc_studio.api.epa_ctx.timeout")
    chemdoc_epa_ctx_priority = fields.Integer(
        "EPA CTX Priority", default=20,
        config_parameter="chemdoc_studio.api.epa_ctx.priority")
    # -- ECHA CLP (batch 2.5) ----------------------------------------------
    chemdoc_echa_enabled = fields.Boolean(
        "Enable ECHA CLP", default=False,
        config_parameter="chemdoc_studio.api.echa.enabled")
    chemdoc_echa_base_url = fields.Char(
        "ECHA Base URL", default=external_sources.ECHA_DEFAULT_BASE_URL,
        config_parameter="chemdoc_studio.api.echa.base_url")
    chemdoc_echa_timeout = fields.Integer(
        "ECHA Timeout (s)", default=10,
        config_parameter="chemdoc_studio.api.echa.timeout")
    chemdoc_echa_priority = fields.Integer(
        "ECHA Priority", default=30,
        config_parameter="chemdoc_studio.api.echa.priority")
    # -- chemicals local library (batch 2.5) -------------------------------
    chemdoc_chemicals_enabled = fields.Boolean(
        "Enable chemicals Library Fallback", default=True,
        config_parameter="chemdoc_studio.api.chemicals.enabled")
    chemdoc_chemicals_priority = fields.Integer(
        "chemicals Priority", default=40,
        config_parameter="chemdoc_studio.api.chemicals.priority")
    # -- retrieval behaviour -----------------------------------------------
    chemdoc_review_years = fields.Integer(
        "MSDS Review Interval (years)", default=5,
        config_parameter="chemdoc_studio.review_years",
        help="Published MSDS review-due date = approval + this many "
             "years; daily cron creates reminder activities.")
    chemdoc_cache_days = fields.Integer(
        "External Cache Expiry (days)", default=180,
        config_parameter="chemdoc_studio.cache_days")

    # -- connectivity probes (plan 16.5) -----------------------------------
    def _chemdoc_check_admin(self):
        if not self.env.user.has_group(
                "chemdoc_studio.group_msds_admin"):
            raise AccessError(
                "ChemDoc Studio settings are administrator-only.")

    def action_test_pubchem(self):
        self.ensure_one()
        self._chemdoc_check_admin()
        return _notify("PubChem", pubchem.probe(
            self.chemdoc_pubchem_base_url or pubchem.DEFAULT_BASE_URL,
            self.chemdoc_pubchem_timeout or 10))

    def action_test_epa_ctx(self):
        self.ensure_one()
        self._chemdoc_check_admin()
        return _notify("EPA CTX", external_sources.epa_probe(
            self.chemdoc_epa_ctx_base_url
            or external_sources.EPA_DEFAULT_BASE_URL,
            self.chemdoc_epa_ctx_api_key or "",
            self.chemdoc_epa_ctx_timeout or 10))

    def action_test_echa(self):
        self.ensure_one()
        self._chemdoc_check_admin()
        return _notify("ECHA CLP", external_sources.echa_probe(
            self.chemdoc_echa_base_url
            or external_sources.ECHA_DEFAULT_BASE_URL,
            self.chemdoc_echa_timeout or 10))

    def action_test_chemicals(self):
        self.ensure_one()
        self._chemdoc_check_admin()
        return _notify("chemicals", external_sources.chemicals_probe())

    def action_test_all_sources(self):
        self.ensure_one()
        self._chemdoc_check_admin()
        results = [
            ("PubChem", pubchem.probe(
                self.chemdoc_pubchem_base_url or pubchem.DEFAULT_BASE_URL,
                self.chemdoc_pubchem_timeout or 10)),
            ("EPA CTX", external_sources.epa_probe(
                self.chemdoc_epa_ctx_base_url
                or external_sources.EPA_DEFAULT_BASE_URL,
                self.chemdoc_epa_ctx_api_key or "",
                self.chemdoc_epa_ctx_timeout or 10)),
            ("ECHA CLP", external_sources.echa_probe(
                self.chemdoc_echa_base_url
                or external_sources.ECHA_DEFAULT_BASE_URL,
                self.chemdoc_echa_timeout or 10)),
            ("chemicals", external_sources.chemicals_probe()),
        ]
        message = "; ".join("%s: %s" % (name, r["status"])
                            for name, r in results)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"title": "ChemDoc external sources",
                       "message": message,
                       "type": "success" if all(
                           r["status"] == "ok" for _n, r in results)
                       else "warning",
                       "sticky": True},
        }
