from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import coa as coa_logic


class CoaTemplateLine(models.Model):
    """Product-level COA indicator template (plan sec. 8)."""
    _name = "coa.template.line"
    _description = "COA Template Line"
    _order = "product_tmpl_id, sequence, id"

    product_tmpl_id = fields.Many2one(
        "product.template", "Product", required=True, ondelete="cascade",
        index=True)
    sequence = fields.Integer(default=10)
    item_name = fields.Char("Test Item", required=True)
    spec_range = fields.Char(
        "Specification", required=True,
        help="Numeric range (5.0-7.0, <=10, >=95%) auto-judges; "
             "text specification is judged manually.")
    unit = fields.Char("Unit")
    method = fields.Char("Test Method")


class CoaDocument(models.Model):
    """Certificate of Analysis, batch dimension via stock.lot (sec. 8).

    draft -> published (locked). A failing COA may be published (it is
    the batch record); an unjudged line blocks publishing.
    """
    _name = "coa.document"
    _description = "COA Document"
    _inherit = ["mail.thread"]
    _order = "product_tmpl_id, test_date desc, id desc"

    name = fields.Char(compute="_compute_name", store=True)
    product_tmpl_id = fields.Many2one(
        "product.template", "Product", required=True, ondelete="cascade",
        index=True)
    lot_id = fields.Many2one(
        "stock.lot", "Batch / Lot", index=True,
        domain="[('product_id.product_tmpl_id', '=', product_tmpl_id)]",
        help="Empty = product-level COA (marked as such in lists).")
    state = fields.Selection(
        [("draft", "Draft"), ("published", "Published")],
        default="draft", required=True, tracking=True)
    test_date = fields.Date(default=fields.Date.today)
    inspector_id = fields.Many2one("res.users", "Inspector",
                                   default=lambda self: self.env.user)
    line_ids = fields.One2many("coa.line", "document_id", "Test Items")
    verdict = fields.Selection(
        [("pending", "Pending"), ("pass", "Pass"), ("fail", "Fail")],
        compute="_compute_verdict", store=True)
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company)

    @api.depends("product_tmpl_id", "lot_id", "test_date")
    def _compute_name(self):
        for doc in self:
            doc.name = "%s COA %s" % (
                doc.product_tmpl_id.name or "",
                doc.lot_id.name or doc.test_date or "")

    @api.depends("line_ids.verdict")
    def _compute_verdict(self):
        for doc in self:
            doc.verdict = coa_logic.overall_verdict(
                doc.line_ids.mapped("verdict"))

    def _check_technician(self):
        if not self.env.user.has_group(
                "chemdoc_studio.group_msds_technician"):
            raise UserError("Only ChemDoc technicians/administrators may "
                            "create or publish COA documents.")

    def action_load_template(self):
        """One click: bring product COA template lines into this COA."""
        self.ensure_one()
        self._check_technician()
        if self.state != "draft":
            raise UserError("Published COA is locked.")
        template = self.product_tmpl_id.coa_template_line_ids
        if not template:
            raise UserError("Product has no COA template lines yet; "
                            "define them on the product ChemDoc page.")
        existing = set(self.line_ids.mapped("item_name"))
        self.line_ids = [(0, 0, {
            "sequence": line.sequence, "item_name": line.item_name,
            "spec_range": line.spec_range, "unit": line.unit,
            "method": line.method,
        }) for line in template if line.item_name not in existing]
        return True

    def action_publish(self):
        self._check_technician()
        for doc in self:
            if doc.state != "draft":
                raise UserError("Only a draft COA can be published.")
            if not coa_logic.publishable(doc.line_ids.mapped("verdict")):
                raise UserError(
                    "Cannot publish: every test item must be judged "
                    "(fill results; text specifications need a manual "
                    "verdict).")
            doc.with_context(chemdoc_workflow=True).write(
                {"state": "published"})
        return True

    def action_print_coa(self):
        self.ensure_one()
        return self.env.ref(
            "chemdoc_studio.action_report_coa").report_action(self)

    def write(self, vals):
        if not self.env.context.get("chemdoc_workflow"):
            locked = self.filtered(lambda d: d.state == "published")
            if locked and set(vals) - {"message_follower_ids"}:
                raise UserError("Published COA is locked; create a new "
                                "COA for corrections.")
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda d: d.state == "published"):
            raise UserError("Published COA documents are kept for batch "
                            "traceability and cannot be deleted.")
        return super().unlink()


class CoaLine(models.Model):
    _name = "coa.line"
    _description = "COA Test Item"
    _order = "document_id, sequence, id"

    document_id = fields.Many2one(
        "coa.document", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    item_name = fields.Char("Test Item", required=True)
    spec_range = fields.Char("Specification", required=True)
    result = fields.Char("Result")
    unit = fields.Char("Unit")
    method = fields.Char("Test Method")
    manual_verdict = fields.Selection(
        [("pass", "Pass"), ("fail", "Fail")], "Manual Verdict",
        help="For text specifications that cannot auto-judge.")
    verdict = fields.Selection(
        [("pending", "Pending"), ("pass", "Pass"), ("fail", "Fail")],
        compute="_compute_verdict", store=True)

    @api.depends("spec_range", "result", "manual_verdict")
    def _compute_verdict(self):
        for line in self:
            line.verdict = coa_logic.judge_line(
                line.spec_range, line.result, line.manual_verdict or None)
