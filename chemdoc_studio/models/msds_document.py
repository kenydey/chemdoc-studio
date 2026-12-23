import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import msds_sections, msds_workflow
from ..services.classification import assess_mixture


class MsdsDocument(models.Model):
    """MSDS document with version + review/publish workflow (plan sec. 7).

    draft (auto-generated) -> review -> published (locked + fingerprint)
    -> superseded (formula change or newer published version).
    Sales sees published only (record rule); generate/publish is
    technician/admin (access rights + group check on actions).
    """
    _name = "msds.document"
    _description = "MSDS Document"
    _inherit = ["mail.thread"]
    _order = "product_tmpl_id, version desc"

    name = fields.Char(compute="_compute_name", store=True)
    product_tmpl_id = fields.Many2one(
        "product.template", "Product", required=True, ondelete="cascade",
        index=True)
    version = fields.Integer("Version", required=True, default=1)
    state = fields.Selection(
        [("draft", "Draft"), ("review", "In Review"),
         ("published", "Published"), ("superseded", "Superseded")],
        default="draft", required=True, tracking=True)
    lang = fields.Selection([("zh_CN", "Chinese"), ("en_US", "English")],
                            default="zh_CN", required=True,
                            help="English template lands in batch 3.")
    sections_json = fields.Text("Sections (JSON)", readonly=True)
    classification_json = fields.Text("Classification (JSON)", readonly=True)
    unresolved_text = fields.Text(
        "Pending Items", readonly=True,
        help="Data gaps / 待确认 items from the classification engine; "
             "must be reviewed before publishing.")
    formula_fingerprint = fields.Char(readonly=True, copy=False)
    fingerprint = fields.Char("Sign-off Fingerprint", readonly=True,
                              copy=False)
    generated_by = fields.Many2one("res.users", readonly=True)
    approved_by = fields.Many2one("res.users", readonly=True)
    approved_date = fields.Datetime(readonly=True)
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company)

    @api.depends("product_tmpl_id", "version")
    def _compute_name(self):
        for doc in self:
            doc.name = "%s MSDS v%s" % (doc.product_tmpl_id.name or "",
                                        doc.version)

    # -- generation --------------------------------------------------------
    @api.model
    def generate_for_product(self, product):
        """Run GB 30000 engine on the formula, build 16 sections, draft."""
        if not product.formula_line_ids:
            raise UserError("Product has no formula lines; cannot generate "
                            "an MSDS.")
        product._chemdoc_validate_total()
        ingredients, per_data, components = [], [], []
        for line in product.formula_line_ids:
            substance = (line.raw_product_id.substance_id
                         or line.substance_id)
            name_zh = (substance.name_zh if substance else "") or \
                (line.raw_product_id.name if line.raw_product_id else "")
            ingredients.append({
                "chinese_name": name_zh,
                "english_name": substance.name_en if substance else "",
                "cas_number": line.cas_number or "",
                "concentration": str(line.percent),
            })
            raw = {}
            if substance and substance.ghs_json:
                try:
                    raw = json.loads(substance.ghs_json)
                except ValueError:
                    raw = {}
            if not raw and substance and substance.hazard_category:
                raw = {"ghs_classification": [substance.hazard_category]}
            per_data.append({"raw": raw})
            components.append({
                "name_zh": name_zh,
                "name_en": substance.name_en if substance else "",
                "cas": line.cas_number or "",
                "percent": line.percent,
                "function": line.function or "",
            })
        assessment = assess_mixture(ingredients, per_data)
        assessment_dict = assessment.to_dict()
        company = self.env.company
        sections = msds_sections.build_sections(
            {"name": product.name,
             "cas_number": product.cas_number or "",
             "company_name": company.name,
             "company_address": company.partner_id.contact_address or "",
             "company_phone": company.phone or "",
             "emergency_phone": "",
             "recommended_use": ""},
            components, assessment_dict)
        existing = self.search([("product_tmpl_id", "=", product.id)])
        pending = list(assessment.unresolved) + list(assessment.warnings)
        if not assessment.input_valid:
            pending.append("分类输入无效（成分合计/百分比问题），发布前必须修正。")
        placeholders = product.formula_line_ids.filtered(
            lambda l: not l.raw_product_id)
        if placeholders:
            pending.append(
                "%d 个配方行未关联原料产品，发布前必须关联（方案 §六.3）。"
                % len(placeholders))
        doc = self.create({
            "product_tmpl_id": product.id,
            "version": msds_workflow.next_version(
                existing.mapped("version")),
            "state": "draft",
            "sections_json": json.dumps(sections, ensure_ascii=False),
            "classification_json": json.dumps(assessment_dict,
                                              ensure_ascii=False),
            "unresolved_text": "\n".join(pending),
            "formula_fingerprint": product.formula_fingerprint,
            "fingerprint": msds_workflow.document_fingerprint(
                sections, assessment_dict, product.formula_fingerprint),
            "generated_by": self.env.user.id,
        })
        return doc

    def get_sections(self):
        self.ensure_one()
        try:
            return json.loads(self.sections_json or "[]")
        except ValueError:
            return []

    # -- workflow ----------------------------------------------------------
    def _check_technician(self):
        if not self.env.user.has_group(
                "chemdoc_studio.group_msds_technician"):
            raise UserError("Only ChemDoc technicians/administrators may "
                            "generate, review or publish MSDS documents.")

    def _transition(self, action):
        self._check_technician()
        for doc in self:
            target = msds_workflow.next_state(doc.state, action)
            if target is None:
                raise UserError("Cannot %s an MSDS in state %s."
                                % (action, doc.state))
            vals = {"state": target}
            if action == "publish":
                doc._check_publishable()
                vals.update({"approved_by": self.env.user.id,
                             "approved_date": fields.Datetime.now()})
                # newer published version supersedes the previous one
                previous = self.search([
                    ("product_tmpl_id", "=", doc.product_tmpl_id.id),
                    ("state", "=", "published"), ("id", "!=", doc.id)])
                previous.write({"state": "superseded"})
                doc.product_tmpl_id.with_context(
                    chemdoc_syncing=True).write({"msds_status": "current"})
            doc.with_context(chemdoc_workflow=True).write(vals)
        return True

    def _check_publishable(self):
        self.ensure_one()
        placeholders = self.product_tmpl_id.formula_line_ids.filtered(
            lambda l: not l.raw_product_id)
        if placeholders:
            raise UserError(
                "Cannot publish: %d formula line(s) have no raw material "
                "product linked yet." % len(placeholders))
        try:
            assessment = json.loads(self.classification_json or "{}")
        except ValueError:
            assessment = {}
        if assessment.get("input_valid") is False:
            raise UserError("Cannot publish: classification input is "
                            "invalid; fix the formula and regenerate.")
        if self.formula_fingerprint != \
                self.product_tmpl_id.formula_fingerprint:
            raise UserError("Cannot publish: formula changed since this "
                            "MSDS was generated; regenerate a new version.")

    def action_submit_review(self):
        return self._transition("submit_review")

    def action_reject(self):
        return self._transition("reject")

    def action_publish(self):
        return self._transition("publish")

    def action_print_msds(self):
        self.ensure_one()
        return self.env.ref(
            "chemdoc_studio.action_report_msds").report_action(self)

    # -- locking -----------------------------------------------------------
    def write(self, vals):
        if not self.env.context.get("chemdoc_workflow"):
            locked = self.filtered(lambda d: msds_workflow.is_locked(d.state))
            content_keys = {"sections_json", "classification_json",
                            "product_tmpl_id", "version", "lang"}
            if locked and content_keys & set(vals):
                raise UserError("Published/superseded MSDS content is "
                                "locked; generate a new version instead.")
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda d: msds_workflow.is_locked(d.state)):
            raise UserError("Published/superseded MSDS versions are kept "
                            "for traceability and cannot be deleted.")
        return super().unlink()
