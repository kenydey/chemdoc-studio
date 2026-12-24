from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..services import formula_sync
from ..services import access


class ProductTemplate(models.Model):
    _inherit = "product.template"

    substance_id = fields.Many2one("chemical.substance", "Chemical Substance")
    cas_number = fields.Char("CAS Number", related="substance_id.cas", store=True)
    cas_match_query = fields.Char("CAS Match (name or CAS)")

    # -- formula (batch 1): master data, BOM is the production view -------
    formula_line_ids = fields.One2many(
        "msds.formula.line", "product_tmpl_id", "Formula Lines")
    formula_base_qty = fields.Float(
        "Formula Base Qty (kg)", default=formula_sync.DEFAULT_BASE_QTY,
        help="BOM component qty = percent x base qty / 100.")
    formula_total = fields.Float(
        "Formula Total %", compute="_compute_formula_total", digits=(16, 4))
    formula_fingerprint = fields.Char("Formula Fingerprint", readonly=True,
                                      copy=False)
    formula_version_ids = fields.One2many(
        "chemdoc.formula.version", "product_tmpl_id", "Formula Versions")
    formula_version_count = fields.Integer(
        "Formula Version Count",
        compute="_compute_formula_version_count")
    formula_latest_version_id = fields.Many2one(
        "chemdoc.formula.version", "Latest Formula Version",
        compute="_compute_formula_version_count")
    msds_status = fields.Selection(
        [("none", "No MSDS"), ("current", "Current"),
         ("needs_update", "Needs Update")],
        string="MSDS Status", default="none", copy=False,
        help="Set to Needs Update automatically when the formula changes "
             "after an MSDS was published (document model lands in batch 2).")

    msds_ids = fields.One2many("msds.document", "product_tmpl_id",
                               "MSDS Documents")

    # -- COA + product detail page (batch 3, plan sec. 8) -----------------
    coa_template_line_ids = fields.One2many(
        "coa.template.line", "product_tmpl_id", "COA Template")
    coa_ids = fields.One2many("coa.document", "product_tmpl_id",
                              "COA Documents")
    coa_status = fields.Selection(
        [("none", "No COA"), ("draft", "Draft Only"),
         ("published", "Published"), ("fail", "Latest Published: Fail")],
        compute="_compute_coa_status", string="COA Status")
    # -- measured data (batch 5): overrides derived classification ----
    measured_flash_point_c = fields.Float("Measured Flash Point (C)")
    measured_boiling_point_c = fields.Float(
        "Measured Initial Boiling Point (C)")
    measured_ph = fields.Float("Measured pH")
    measured_viscosity_mm2_s = fields.Float(
        "Measured Kinematic Viscosity (mm2/s)")
    measured_relative_density = fields.Float("Measured Relative Density")
    measured_appearance = fields.Char("Appearance")
    measured_odor = fields.Char("Odor")
    measured_solubility = fields.Char("Solubility")
    measured_physical_state = fields.Selection(
        [("liquid", "Liquid"), ("solid", "Solid"), ("gas", "Gas")],
        "Physical State")
    measured_test_date = fields.Date("Measured Data Test Date")
    measured_test_method = fields.Char("Measured Data Test Method")
    # Mixture test data (Stage 3): direct evidence overrides additivity
    measured_mixture_skin_corr = fields.Selection(
        [("1A", "类别 1A"), ("1B", "类别 1B"), ("1C", "类别 1C")],
        string="混合物皮肤腐蚀试验")
    measured_mixture_skin_irrit = fields.Selection(
        [("2", "类别 2")], string="混合物皮肤刺激试验")
    measured_mixture_eye_dam = fields.Selection(
        [("1", "类别 1")], string="混合物严重眼损伤试验")
    measured_mixture_eye_irrit = fields.Selection(
        [("2", "类别 2")], string="混合物眼刺激试验")
    measured_mixture_ld50_oral = fields.Float(
        "混合物经口 LD50 (mg/kg)")
    measured_mixture_ld50_dermal = fields.Float(
        "混合物经皮 LD50 (mg/kg)")
    measured_mixture_lc50_inhalation = fields.Float(
        "混合物吸入 LC50 (mg/L)")
    measured_mixture_inhalation_form = fields.Selection(
        [("gas", "气体"), ("vapor", "蒸气"), ("dust_mist", "粉尘/烟雾")],
        string="混合物吸入形态")
    measured_oxidizing_category = fields.Selection(
        [("1", "类别 1"), ("2", "类别 2"), ("3", "类别 3")],
        string="混合物氧化性试验")
    measured_oxidizing_form = fields.Selection(
        [("gas", "气体"), ("liquid", "液体"), ("solid", "固体")],
        string="氧化性试验形态")
    measured_corrosive_to_metals = fields.Boolean("混合物金属腐蚀性试验")
    measured_flammable_solid_category = fields.Selection(
        [("1", "类别 1"), ("2", "类别 2")],
        string="混合物易燃固体试验")
    measured_self_heating_category = fields.Selection(
        [("1", "类别 1"), ("2", "类别 2")],
        string="混合物自热试验")
    measured_water_reactive_category = fields.Selection(
        [("1", "类别 1"), ("2", "类别 2"), ("3", "类别 3")],
        string="混合物遇水反应试验")
    measured_flammable_gas_category = fields.Selection(
        [("1", "类别 1"), ("2", "类别 2")], string="易燃气体类别")
    measured_lower_flame_limit = fields.Float("爆炸下限 LFL (%)")
    measured_upper_flame_limit = fields.Float("爆炸上限 UFL (%)")
    measured_aerosol_category = fields.Selection(
        [("1", "类别 1"), ("2", "类别 2"), ("3", "类别 3")],
        string="气溶胶类别")
    measured_gas_under_pressure = fields.Selection(
        [("compressed", "压缩气体"), ("liquefied", "液化气体"),
         ("dissolved", "溶解气体"), ("refrigerated", "冷冻液化气体")],
        string="加压气体状态")
    measured_explosive_division = fields.Selection(
        [("unstable", "不稳定爆炸物"), ("1.1", "1.1"), ("1.2", "1.2"),
         ("1.3", "1.3"), ("1.4", "1.4"), ("1.5", "1.5"), ("1.6", "1.6")],
        string="爆炸物项别")
    measured_explosive_compatibility_group = fields.Char(
        "爆炸物配装组", help="A–G；可选。")
    measured_desensitized_explosive_category = fields.Selection(
        [("1", "类别 1"), ("2", "类别 2"), ("3", "类别 3"), ("4", "类别 4")],
        string="退敏爆炸物类别")
    measured_self_reactive_category = fields.Selection(
        [(x, "%s 型" % x) for x in ("A", "B", "C", "D", "E", "F", "G")],
        string="自反应物质类别")
    measured_organic_peroxide_category = fields.Selection(
        [(x, "%s 型" % x) for x in ("A", "B", "C", "D", "E", "F", "G")],
        string="有机过氧化物类别")
    measured_pyrophoric_liquid = fields.Boolean("自燃液体")
    measured_pyrophoric_solid = fields.Boolean("自燃固体")
    measured_mixture_stot_se_category = fields.Selection(
        [("1", "类别 1"), ("2", "类别 2"), ("3", "类别 3")],
        string="混合物 STOT SE 类别")
    measured_mixture_stot_re_category = fields.Selection(
        [("1", "类别 1"), ("2", "类别 2")], string="混合物 STOT RE 类别")
    measured_mixture_skin_sens_category = fields.Selection(
        [("1", "类别 1"), ("1A", "类别 1A"), ("1B", "类别 1B")],
        string="混合物皮肤致敏类别")
    measured_mixture_resp_sens_category = fields.Selection(
        [("1", "类别 1"), ("1A", "类别 1A"), ("1B", "类别 1B")],
        string="混合物呼吸致敏类别")
    measured_mixture_carc_category = fields.Selection(
        [("1A", "类别 1A"), ("1B", "类别 1B"), ("2", "类别 2")],
        string="混合物致癌性类别")
    measured_mixture_muta_category = fields.Selection(
        [("1A", "类别 1A"), ("1B", "类别 1B"), ("2", "类别 2")],
        string="混合物致突变性类别")
    measured_mixture_repr_category = fields.Selection(
        [("1A", "类别 1A"), ("1B", "类别 1B"), ("2", "类别 2")],
        string="混合物生殖毒性类别")
    measured_mixture_aspiration_category = fields.Selection(
        [("1", "类别 1")], string="混合物吸入危害类别")
    measured_mixture_ec50_acute = fields.Float(
        "混合物急性水生 EC50 (mg/L)")
    measured_mixture_noec_chronic = fields.Float(
        "混合物慢性水生 NOEC (mg/L)")
    # -- mixture test evidence metadata --------------------------------
    measured_data_source = fields.Char("数据来源（试验报告/实验室）")
    measured_test_report_no = fields.Char("试验报告编号")
    measured_lab = fields.Char("实验室/检测机构")
    measured_report_attachment = fields.Binary("试验报告附件", attachment=True)
    measured_report_filename = fields.Char("试验报告文件名")
    measured_notes = fields.Text("试验备注")
    tds_ids = fields.One2many("tds.document", "product_tmpl_id",
                              "TDS Documents")
    msds_current_version = fields.Integer(
        "Current MSDS Version", compute="_compute_msds_current_version")

    @api.depends("coa_ids.state", "coa_ids.verdict")
    def _compute_coa_status(self):
        can_coa = access.user_access_level(self.env, "coa") != access.ACCESS_NONE
        can_edit = access.user_can_edit(self.env, "coa")
        Coa = self.env["coa.document"].sudo()
        for product in self:
            if not can_coa:
                product.coa_status = "none"
                continue
            docs = Coa.search([("product_tmpl_id", "=", product.id)])
            published = docs.filtered(lambda d: d.state == "published")
            if published:
                latest = published.sorted(
                    key=lambda d: (d.test_date or fields.Date.today(),
                                   d.id), reverse=True)[0]
                product.coa_status = ("fail" if latest.verdict == "fail"
                                      else "published")
            elif docs and can_edit:
                product.coa_status = "draft"
            else:
                product.coa_status = "none"

    def _compute_formula_version_count(self):
        Version = self.env["chemdoc.formula.version"].sudo()
        for product in self:
            versions = Version.search(
                [("product_tmpl_id", "=", product.id)],
                order="version desc, id desc")
            product.formula_version_count = len(versions)
            product.formula_latest_version_id = versions[:1].id or False

    def action_open_formula_import(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "导入配方 Excel/CSV",
            "res_model": "chemdoc.formula.import.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_product_id": self.id},
        }

    def action_create_formula_version_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "保存配方版本",
            "res_model": "chemdoc.formula.version.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_product_id": self.id},
        }

    def action_open_formula_versions(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "配方版本",
            "res_model": "chemdoc.formula.version",
            "view_mode": "list,form",
            "domain": [("product_tmpl_id", "=", self.id)],
            "context": {"default_product_tmpl_id": self.id},
        }

    @api.depends("msds_ids.state", "msds_ids.version")
    def _compute_msds_current_version(self):
        can_msds = access.user_access_level(self.env, "msds") != access.ACCESS_NONE
        Msds = self.env["msds.document"].sudo()
        for product in self:
            if not can_msds:
                product.msds_current_version = 0
                continue
            docs = Msds.search([
                ("product_tmpl_id", "=", product.id),
                ("state", "=", "published")])
            product.msds_current_version = max(
                docs.mapped("version"), default=0)

    def _chemdoc_check_technician(self):
        access.check_edit(self.env, "msds")

    def action_open_msds(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": "MSDS",
                "res_model": "msds.document", "view_mode": "list,form",
                "domain": [("product_tmpl_id", "=", self.id)],
                "context": {"default_product_tmpl_id": self.id}}

    def action_open_coa(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": "COA",
                "res_model": "coa.document", "view_mode": "list,form",
                "domain": [("product_tmpl_id", "=", self.id)],
                "context": {"default_product_tmpl_id": self.id}}

    def action_open_tds(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": "TDS",
                "res_model": "tds.document", "view_mode": "list,form",
                "domain": [("product_tmpl_id", "=", self.id)],
                "context": {"default_product_tmpl_id": self.id}}

    def action_generate_tds(self):
        self.ensure_one()
        access.check_edit(self.env, "tds")
        doc = self.env["tds.document"].generate_for_product(self)
        return {"type": "ir.actions.act_window", "name": "TDS",
                "res_model": "tds.document", "res_id": doc.id,
                "view_mode": "form", "target": "current"}

    def action_generate_msds_en(self):
        self.ensure_one()
        self._chemdoc_check_technician()
        doc = self.env["msds.document"].generate_for_product(
            self, lang="en_US")
        return {"type": "ir.actions.act_window", "name": "MSDS (EN)",
                "res_model": "msds.document", "res_id": doc.id,
                "view_mode": "form", "target": "current"}

    def action_generate_msds(self):
        self.ensure_one()
        self._chemdoc_check_technician()
        doc = self.env["msds.document"].generate_for_product(self)
        return {"type": "ir.actions.act_window", "name": "MSDS",
                "res_model": "msds.document", "res_id": doc.id,
                "view_mode": "form", "target": "current"}

    def action_open_msds_retrieval_wizard(self):
        self.ensure_one()
        self._chemdoc_check_technician()
        return {
            "type": "ir.actions.act_window",
            "name": "自动检索并生成 MSDS",
            "res_model": "msds.retrieval.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_product_id": self.id, "default_lang": "zh_CN"},
        }

    @api.depends("formula_line_ids.percent")
    def _compute_formula_total(self):
        for product in self:
            product.formula_total = sum(
                product.sudo().formula_line_ids.mapped("percent"))

    def action_cas_match(self):
        self.ensure_one()
        if not (access.user_can_edit(self.env, "formula")
                or access.user_can_edit(self.env, "raw_material")):
            raise AccessError("当前账号角色没有编辑配方表或原材料资料的权限。")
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

    # -- validation + formula -> BOM sync ---------------------------------
    def _chemdoc_validate_total(self):
        for product in self:
            if not product.formula_line_ids:
                continue
            ok, total, diff = formula_sync.validate_total(
                product.formula_line_ids.mapped("percent"))
            if not ok:
                raise UserError(
                    "Formula percent total is %.4f%% (diff %+.4f%%); it must "
                    "be 100%% within +/-%.1f%%." % (total, diff,
                                                    formula_sync.TOTAL_TOLERANCE))

    def _chemdoc_update_fingerprint(self):
        for product in self:
            fingerprint = formula_sync.formula_fingerprint(
                [(line.raw_product_id.id or line.cas_number or line.id,
                  line.percent) for line in product.formula_line_ids])
            if fingerprint != product.formula_fingerprint:
                vals = {"formula_fingerprint": fingerprint}
                if product.msds_status == "current":
                    vals["msds_status"] = "needs_update"
                product.sudo().with_context(chemdoc_syncing=True).write(vals)
                # plan sec. 6.4: formula change supersedes published MSDS
                published = product.sudo().msds_ids.filtered(
                    lambda d: d.state == "published"
                    and d.formula_fingerprint != fingerprint)
                if published:
                    published.sudo().with_context(chemdoc_workflow=True).write(
                        {"state": "superseded"})

    def _chemdoc_sync_to_bom(self):
        """Generate/update the mrp.bom production view from the formula."""
        # Formula editors may synchronise the BOM without having generic
        # BOM edit permission; BOM edit permission still governs direct edits.
        Bom = self.env["mrp.bom"].sudo().with_context(chemdoc_syncing=True)
        for product in self:
            lines = product.formula_line_ids
            if not lines:
                continue
            bom = Bom.search([("product_tmpl_id", "=", product.id),
                              ("type", "=", "normal")], limit=1)
            if not bom:
                bom = Bom.create({
                    "product_tmpl_id": product.id,
                    "product_qty": product.formula_base_qty,
                    "type": "normal",
                })
            elif bom.product_qty != product.formula_base_qty:
                bom.write({"product_qty": product.formula_base_qty})
            formula = [{"key": line.raw_product_id.id, "percent": line.percent}
                       for line in lines if line.raw_product_id]
            # substance-only placeholders cannot be BOM components yet
            placeholders = len(lines) - len(formula)
            bom_lines = [{"key": bl.product_id.product_tmpl_id.id,
                          "qty": bl.product_qty, "id": bl.id}
                         for bl in bom.bom_line_ids]
            plan = formula_sync.plan_formula_to_bom(
                formula, bom_lines, product.formula_base_qty)
            BomLine = self.env["mrp.bom.line"].sudo().with_context(chemdoc_syncing=True)
            for item in plan["create"]:
                raw = self.env["product.template"].sudo().browse(item["key"])
                variant = raw.product_variant_ids[:1]
                if not variant:
                    continue
                BomLine.create({
                    "bom_id": bom.id, "product_id": variant.id,
                    "product_qty": item["qty"], "percent": item["percent"],
                    "substance_id": raw.substance_id.id or False,
                })
            for item in plan["update"]:
                BomLine.browse(item["id"]).write(
                    {"product_qty": item["qty"], "percent": item["percent"]})
            if plan["delete"]:
                BomLine.browse(plan["delete"]).unlink()
            if placeholders:
                product.message_post(body=(
                    "ChemDoc: %d formula line(s) have no raw material product "
                    "yet and were not synced to the BOM." % placeholders))

    def _chemdoc_validate_and_sync(self):
        if not self.env.context.get("chemdoc_syncing"):
            access.check_edit(self.env, "formula")
        self._chemdoc_validate_total()
        self._chemdoc_update_fingerprint()
        self._chemdoc_sync_to_bom()
        if not self.env.context.get("chemdoc_recomputing_hazard"):
            self.env["msds.formula.line"].sudo().with_context(
                chemdoc_recomputing_hazard=True
            )._chemdoc_recompute_hazard_status(self)

    def action_sync_formula_to_bom(self):
        self._chemdoc_validate_and_sync()
        return {"type": "ir.actions.client", "tag": "display_notification",
                "params": {"type": "success",
                           "message": "Formula synced to BOM."}}

    @api.model_create_multi
    def create(self, vals_list):
        products = super().create(vals_list)
        if not self.env.context.get("chemdoc_skip_formula_check"):
            touched = products.filtered(lambda p: p.formula_line_ids)
            touched._chemdoc_validate_and_sync()
        return products

    def write(self, vals):
        formula_keys = {
            "formula_line_ids", "formula_base_qty",
        }
        material_keys = {"substance_id", "cas_match_query"}
        measured_keys = {name for name in self._fields
                         if name.startswith("measured_")}
        if (set(vals) & (formula_keys | material_keys | measured_keys)
                and not self.env.context.get("chemdoc_syncing")
                and not self.env.context.get("chemdoc_skip_formula_check")):
            if (set(vals) & formula_keys
                    and not access.user_can_edit(self.env, "formula")):
                raise AccessError("当前账号角色没有编辑配方表的权限。")
            if (set(vals) & material_keys
                    and not (access.user_can_edit(self.env, "formula")
                             or access.user_can_edit(self.env, "raw_material"))):
                raise AccessError("当前账号角色没有编辑原材料资料的权限。")
            if (set(vals) & measured_keys
                    and not (access.user_can_edit(self.env, "formula")
                             or access.user_can_edit(self.env, "msds"))):
                raise AccessError("当前账号角色没有编辑配方表或 MSDS 的权限。")
        if ("coa_template_line_ids" in vals
                and not access.user_can_edit(self.env, "coa")):
            raise AccessError("当前账号角色没有编辑 COA 的权限。")
        res = super().write(vals)
        if "formula_line_ids" in vals and not self.env.context.get(
                "chemdoc_syncing") and not self.env.context.get(
                "chemdoc_skip_formula_check"):
            self._chemdoc_validate_and_sync()
        return res
