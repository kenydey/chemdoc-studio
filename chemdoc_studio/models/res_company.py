from odoo import fields, models


class ResCompany(models.Model):
    """Report letterhead extras (plan sec. 7/8): logo comes from the
    standard company logo via web.external_layout; seal image and
    emergency phone are ChemDoc additions printed on MSDS/COA."""
    _inherit = "res.company"

    chemdoc_seal_image = fields.Binary(
        "ChemDoc Seal / Signature Image", attachment=True,
        help="Printed in the sign-off area of MSDS and COA reports.")
    chemdoc_emergency_phone = fields.Char(
        "ChemDoc Emergency Phone",
        help="Emergency consultation phone printed in MSDS section 1.")
