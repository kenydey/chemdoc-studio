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
    _description = "Formula Line"
    _order = "product_tmpl_id, sequence, id"

    product_tmpl_id = fields.Many2one(
        "product.template", "Finished Product", required=True,
        ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    raw_product_id = fields.Many2one(
        "product.template", "Raw Material Product",
        help="Archived raw material; its master data provides the CAS number.")
    substance_id = fields.Many2one("chemical.substance", "Chemical Substance")
    cas_number = fields.Char("CAS Number", compute="_compute_cas", store=True)
    percent = fields.Float("Percent %", digits=(16, 4), required=True)
    function = fields.Char("Function",
                           help="Role in the formula, e.g. solvent, resin, additive.")

    @api.depends("raw_product_id.substance_id", "substance_id")
    def _compute_cas(self):
        for line in self:
            substance = line.raw_product_id.substance_id or line.substance_id
            line.cas_number = substance.cas if substance else False

    @api.onchange("raw_product_id")
    def _onchange_raw_product(self):
        if self.raw_product_id and self.raw_product_id.substance_id:
            self.substance_id = self.raw_product_id.substance_id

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
    def _after_change(self, parents):
        if self.env.context.get("chemdoc_syncing") or \
                self.env.context.get("chemdoc_skip_formula_check"):
            return
        for parent in parents:
            parent._chemdoc_validate_and_sync()

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._after_change(lines.mapped("product_tmpl_id"))
        return lines

    def write(self, vals):
        parents = self.mapped("product_tmpl_id")
        res = super().write(vals)
        self._after_change(parents | self.mapped("product_tmpl_id"))
        return res

    def unlink(self):
        parents = self.mapped("product_tmpl_id")
        res = super().unlink()
        self._after_change(parents)
        return res
