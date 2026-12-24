import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import (auto_retrieval, consistency, enrichment,
                        external_sources, hazard_classification,
                        hp_statements, measured_data,
                        msds_sections,
                        review_reminder,
                        msds_workflow, pubchem, review_center,
                        transport_engine)
from ..services import access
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
                            help="Chinese and English templates (batch 3).")
    show_all_components = fields.Boolean(
        "显示全部成分", default=False,
        help="关闭：MSDS 第 3 部分只显示危险组分（Generator 默认）；开启：显示配方全部成分，浓度仍按范围显示。")
    transport_mode = fields.Selection(
        [("all", "全部运输方式"), ("road", "公路（ADR）"),
         ("sea", "海运（IMDG）"), ("rail", "铁路（JTT617 / GB 12268）"),
         ("air", "航空（IATA）")],
        string="运输方式", default="all")
    retrieval_options_json = fields.Text(
        "检索选项 (JSON)", readonly=True, copy=False)
    retrieval_summary_json = fields.Text(
        "检索摘要 (JSON)", readonly=True, copy=False)
    retrieval_reviewed_by = fields.Many2one(
        "res.users", string="检索确认人", readonly=True, copy=False)
    retrieval_reviewed_at = fields.Datetime(
        "检索确认时间", readonly=True, copy=False)
    sections_json = fields.Text("Sections (JSON)", readonly=True)
    classification_json = fields.Text("Classification (JSON)", readonly=True)
    unresolved_text = fields.Text(
        "Pending Items", readonly=True,
        help="Data gaps / 待确认 items from the classification engine; "
             "must be reviewed before publishing.")
    formula_fingerprint = fields.Char(readonly=True, copy=False)
    formula_version_id = fields.Many2one(
        "chemdoc.formula.version", "配方版本", readonly=True, copy=False,
        ondelete="set null",
        help="生成该 MSDS 时对应的配方版本快照。")
    review_checklist_json = fields.Text(
        "审核签核清单 (JSON)", readonly=True, copy=False)
    review_ack_json = fields.Text(
        "审核确认记录 (JSON)", readonly=True, copy=False)
    review_note = fields.Text("审核备注", copy=False)
    review_signed_by = fields.Many2one(
        "res.users", "审核签核人", readonly=True, copy=False)
    review_signed_at = fields.Datetime(
        "审核签核时间", readonly=True, copy=False)
    review_fingerprint = fields.Char(
        "审核签核指纹", readonly=True, copy=False,
        help="签核时绑定的文档指纹；内容或指纹变化后必须重新签核。")
    fingerprint = fields.Char("Sign-off Fingerprint", readonly=True,
                              copy=False)
    consistency_text = fields.Text(
        "Consistency Check", readonly=True,
        help="Batch 5 pre-publish validation result; errors block "
             "publishing.")
    generated_by = fields.Many2one("res.users", readonly=True)
    approved_by = fields.Many2one("res.users", readonly=True)
    approved_date = fields.Datetime(readonly=True)
    review_due_date = fields.Date(
        "Review Due Date", readonly=True,
        help="Approval + review interval (Settings, default 5 years); "
             "daily cron reminds technicians before it expires.")
    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company)
    legacy_import = fields.Boolean("历史文件导入", default=False, readonly=True)
    legacy_filename = fields.Char("历史文件名", readonly=True)

    @api.depends("product_tmpl_id", "version")
    def _compute_name(self):
        for doc in self:
            doc.name = "%s MSDS v%s" % (doc.product_tmpl_id.name or "",
                                        doc.version)


    # -- auto-retrieval (batch 2.5, plan 12.2 / 16.4) ----------------------
    def _source_configs(self):
        ICP = self.env["ir.config_parameter"].sudo()

        def get(name, default=""):
            return ICP.get_str("chemdoc_studio.api." + name, default)

        def as_bool(value, default):
            if value in ("", None):
                return default
            return str(value).lower() in ("1", "true", "yes")

        def as_int(value, default):
            try:
                return int(value)
            except (TypeError, ValueError):
                return default

        return [
            {"name": "pubchem",
             "enabled": as_bool(get("pubchem.enabled"), True),
             "priority": as_int(get("pubchem.priority"), 10),
             "base_url": get("pubchem.base_url")
             or pubchem.DEFAULT_BASE_URL,
             "timeout": as_int(get("pubchem.timeout"), 10)},
            {"name": "epa_ctx",
             "enabled": as_bool(get("epa_ctx.enabled"), False),
             "priority": as_int(get("epa_ctx.priority"), 20),
             "needs_key": True,
             "has_key": bool(get("epa_ctx.api_key")),
             "api_key": get("epa_ctx.api_key"),
             "base_url": get("epa_ctx.base_url")
             or external_sources.EPA_DEFAULT_BASE_URL,
             "timeout": as_int(get("epa_ctx.timeout"), 10)},
            {"name": "echa",
             "enabled": as_bool(get("echa.enabled"), False),
             "priority": as_int(get("echa.priority"), 30),
             "base_url": get("echa.base_url")
             or external_sources.ECHA_DEFAULT_BASE_URL,
             "timeout": as_int(get("echa.timeout"), 10)},
            {"name": "chemicals",
             "enabled": as_bool(get("chemicals.enabled"), True),
             "priority": as_int(get("chemicals.priority"), 40)},
        ]

    def _retrieve_component_ghs(self, substance, cas, use_cache=True):
        """Cache -> external chain -> write back substance.ghs_json.

        Returns (ghs_dict, attempts). Never raises: failures degrade
        to pending items at generation time (plan 16.4).
        """
        Cache = self.env["chemical.retrieval.cache"].sudo()
        if use_cache:
            cached = Cache.search([("cas", "=", cas),
                                   ("source", "=", "chain")], limit=1)
            if cached and cached.payload_json:
                try:
                    return json.loads(cached.payload_json), []
                except ValueError:
                    pass
        configs = self._source_configs()
        by_name = {c["name"]: c for c in configs}
        fetchers = {
            "pubchem": lambda c: pubchem.fetch_ghs_by_cas(
                c, by_name["pubchem"]["base_url"],
                by_name["pubchem"]["timeout"]),
            "epa_ctx": lambda c: external_sources.epa_fetch_by_cas(
                c, by_name["epa_ctx"]["base_url"],
                by_name["epa_ctx"]["api_key"],
                by_name["epa_ctx"]["timeout"]),
            "echa": lambda c: external_sources.echa_fetch_by_cas(
                c, by_name["echa"]["base_url"],
                by_name["echa"]["timeout"]),
            "chemicals": external_sources.chemicals_fetch_by_cas,
        }
        merged, attempts = external_sources.run_chain(cas, configs, fetchers)
        if merged:
            Cache.create({
                "cas": cas, "source": "chain",
                "payload_json": json.dumps(merged, ensure_ascii=False),
                "retrieved_date": fields.Date.today(),
            })
            if substance and not substance.ghs_json:
                substance.sudo().write({
                    "ghs_json": json.dumps(merged, ensure_ascii=False)})
        return merged, attempts

    # -- generation --------------------------------------------------------
    @api.model
    def _prepare_generation(self, product, lang="zh_CN", options=None):
        """Prepare components, classification, enrichment and sections.

        Returns a dict used both by the preview wizard and by
        generate_for_product. No document is created here.
        """
        access.check_edit(self.env, "msds")
        options = dict(options or {})
        product_sudo = product.sudo()
        if not product_sudo.formula_line_ids:
            raise UserError("Product has no formula lines; cannot generate "
                            "an MSDS.")
        product_sudo._chemdoc_validate_total()
        use_cache = options.get("use_cache", True)
        use_external = options.get("use_external_sources", True)
        ingredients, per_data, components = [], [], []
        retrieval_attempts = []
        for line in product_sudo.formula_line_ids:
            substance = (line.raw_product_id.substance_id
                         or line.substance_id)
            name_zh = (substance.name_zh if substance else "") or \
                (line.raw_product_id.name if line.raw_product_id else "")
            cas = line.cas_number or ""
            ingredients.append({
                "chinese_name": name_zh,
                "english_name": substance.name_en if substance else "",
                "cas_number": line.cas_number or "",
                "concentration": str(line.percent),
            })
            raw = (hazard_classification.parse_ghs_json(substance)
                   if substance else {})
            has_ghs = bool(substance and substance.ghs_json)
            if substance and cas and (not has_ghs or not use_cache):
                if use_external:
                    try:
                        retrieved, attempts = self._retrieve_component_ghs(
                            substance, cas, use_cache=use_cache)
                    except Exception:  # noqa: BLE001 - must not block
                        retrieved, attempts = {}, []
                    interesting = [a for a in (attempts or [])
                                   if a.get("status") not in ("disabled",
                                                              "no_key")]
                    if interesting:
                        retrieval_attempts.append(
                            "%s: %s" % (cas, ", ".join(
                                "%s=%s" % (a.get("source"), a.get("status"))
                                for a in interesting)))
                    if retrieved:
                        merged = dict(retrieved)
                        merged.update(raw)
                        raw = merged
            if (substance and substance.hazard_category
                    and not raw.get(hazard_classification.GHS_CLASS_KEY)
                    and not raw.get(hazard_classification.GHS_CLASS_LIST_KEY)):
                raw[hazard_classification.GHS_CLASS_KEY] = [
                    substance.hazard_category]
            per_data.append({"raw": raw})
            components.append({
                "name_zh": name_zh,
                "name_en": substance.name_en if substance else "",
                "cas": line.cas_number or "",
                "percent": line.percent,
                "function": line.function or "",
                "ghs": raw,
                "hazard_category": (substance.hazard_category
                                    if substance else ""),
            })
        # Ingredient hazard determination: same engine as MSDS-Generator.
        hazard_results = hazard_classification.determine_component_statuses(
            components)
        ingredient_hazards = []
        for idx, line in enumerate(product_sudo.formula_line_ids):
            if idx >= len(hazard_results):
                break
            comp = components[idx]
            result = hazard_results[idx]
            comp["hazard_status"] = result["status"]
            comp["hazard_reason"] = result.get("reason") or ""
            raw = comp.get("ghs")
            if isinstance(raw, dict):
                if result.get("classification"):
                    # Same as Generator: local table / hazard status
                    # classification feeds mixture classification input.
                    raw[hazard_classification.GHS_CLASS_KEY] = list(
                        result["classification"])
                    raw[hazard_classification.GHS_CLASS_LIST_KEY] = list(
                        result["classification"])
                per_data[idx]["raw"] = raw
            line_vals = {}
            if (line.hazard_status or "") != result["status"]:
                line_vals["hazard_status"] = result["status"]
            reason = result.get("reason") or ""
            if (line.hazard_reason or "") != reason:
                line_vals["hazard_reason"] = reason
            if line_vals:
                line.sudo().with_context(chemdoc_syncing=True).write(line_vals)
            ingredient_hazards.append({
                "name_zh": comp.get("name_zh"),
                "name_en": comp.get("name_en"),
                "cas": comp.get("cas"),
                "status": result["status"],
                "reason": reason,
                "classification": result.get("classification") or [],
            })
        measured = {f: getattr(product_sudo, f, None)
                    for f in measured_data.FIELD_MAP}
        overrides = options.get("measured_overrides") or {}
        for key, value in overrides.items():
            if key in measured_data.FIELD_MAP and value not in (None, "", False):
                measured[key] = value
        errors = measured_data.validate_measured(measured)
        if errors:
            raise UserError(" ".join(errors))
        mixture_props = measured_data.mixture_properties(measured) or None
        assessment = assess_mixture(
            ingredients, per_data,
            mixture_properties=mixture_props)
        assessment_dict = assessment.to_dict()
        assessment_dict["ingredient_hazard_status"] = ingredient_hazards
        assessment_dict["mixture_test_input"] = mixture_props or {}
        retrieval_options = dict(options)
        retrieval_options["transport_engine"] = "new"
        enriched = auto_retrieval.build_retrieval_preview(
            components, assessment_dict, options=retrieval_options)
        assessment_dict.update({
            k: v for k, v in enriched.items()
            if k != "retrieval_summary"
        })
        # Stage 3: Generator transport classification engine
        try:
            tinfo = transport_engine.build_transport_info(
                assessment, per_data, mixture_props,
                transport_mode=options.get("transport_mode") or "all")
        except Exception as exc:  # noqa: BLE001 - do not block generation
            tinfo = {"notes": "运输分类引擎异常：%s: %s"
                              % (type(exc).__name__, exc)}
        assessment_dict["transport"] = tinfo
        transport_pending = list(tinfo.get("pending_items") or [])
        if isinstance(enriched.get("retrieval_summary"), dict):
            enriched["retrieval_summary"]["has_transport"] = bool(
                tinfo.get("un_number") or tinfo.get("notes"))
        company = self.env.company
        sections = msds_sections.build_sections(
            {"name": product.name,
             "cas_number": product.cas_number or "",
             "company_name": company.name,
             "company_address": company.partner_id.contact_address or "",
             "company_phone": (company.phone
                               or company.partner_id.phone or ""),
             "company_email": (company.email
                               or company.partner_id.email or ""),
             "emergency_phone": company.chemdoc_emergency_phone or "",
             "recommended_use": ""},
            components, assessment_dict, lang=lang)
        pending = (list(assessment.unresolved)
                   + list(assessment.warnings)
                   + list(enriched.get("pending_items") or [])
                   + list(transport_pending))
        if retrieval_attempts:
            pending.append("外部检索记录：" + "；".join(retrieval_attempts))
        if not assessment.input_valid:
            pending.append("分类输入无效（成分合计/百分比问题），发布前必须修正。")
        placeholders = product_sudo.formula_line_ids.filtered(
            lambda l: not l.raw_product_id)
        if placeholders:
            pending.append(
                "%d 个配方行未关联原料产品，发布前必须关联（方案 §六.3）。"
                % len(placeholders))
        return {
            "product": product,
            "options": options,
            "components": components,
            "assessment": assessment,
            "assessment_dict": assessment_dict,
            "enriched": enriched,
            "sections": sections,
            "pending": pending,
            "retrieval_attempts": retrieval_attempts,
            "measured": measured,
        }

    @api.model
    def generate_for_product(self, product, lang="zh_CN", options=None):
        """Run GB 30000 engine on the formula, build 16 sections, draft."""
        options = dict(options or {})
        data = self._prepare_generation(product, lang=lang, options=options)
        sections = data["sections"]
        assessment_dict = data["assessment_dict"]
        pending = data["pending"]
        product_sudo = product.sudo()
        existing = self.search([("product_tmpl_id", "=", product.id),
                                ("lang", "=", lang)])
        reviewed = bool(options.get("reviewed"))
        formula_version = self.env["chemdoc.formula.version"].sudo().ensure_snapshot(
            product_sudo, source="msds_auto")
        vals = {
            "product_tmpl_id": product.id,
            "version": msds_workflow.next_version(
                existing.mapped("version")),
            "state": "draft",
            "lang": lang,
            "show_all_components": bool(options.get("show_all_components")),
            "transport_mode": options.get("transport_mode") or "all",
            "sections_json": json.dumps(sections, ensure_ascii=False),
            "classification_json": json.dumps(assessment_dict,
                                              ensure_ascii=False),
            "unresolved_text": "\n".join(pending),
            "formula_fingerprint": product_sudo.formula_fingerprint,
            "formula_version_id": formula_version.id if formula_version else False,
            "fingerprint": msds_workflow.document_fingerprint(
                sections, assessment_dict, product_sudo.formula_fingerprint),
            "generated_by": self.env.user.id,
            "retrieval_options_json": json.dumps(options, ensure_ascii=False),
            "retrieval_summary_json": json.dumps(
                data["enriched"].get("retrieval_summary") or {},
                ensure_ascii=False),
            "retrieval_reviewed_by": self.env.user.id if reviewed else False,
            "retrieval_reviewed_at": (fields.Datetime.now()
                                      if reviewed else False),
        }
        return self.create(vals)

    def get_sections(self):
        self.ensure_one()
        try:
            return json.loads(self.sections_json or "[]")
        except ValueError:
            return []

    # -- workflow ----------------------------------------------------------
    def _check_technician(self):
        access.check_edit(self.env, "msds")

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
                now = fields.Datetime.now()
                vals.update({"approved_by": self.env.user.id,
                             "approved_date": now,
                             "review_due_date":
                                 review_reminder.review_due_date(
                                     now, doc._review_years())})
                # newer published version supersedes the previous one
                previous = self.search([
                    ("product_tmpl_id", "=", doc.product_tmpl_id.id),
                    ("lang", "=", doc.lang),
                    ("state", "=", "published"), ("id", "!=", doc.id)])
                previous.sudo().with_context(chemdoc_workflow=True).write(
                    {"state": "superseded"})
                doc.product_tmpl_id.sudo().with_context(
                    chemdoc_syncing=True).write({"msds_status": "current"})
            doc.with_context(chemdoc_workflow=True).write(vals)
        return True

    # -- review center: structured sign-off + version comparison ----------
    def _review_snapshot_data(self):
        self.ensure_one()
        product = self.product_tmpl_id.sudo()
        try:
            assessment = json.loads(self.classification_json or "{}")
        except ValueError:
            assessment = {}
        if self.formula_version_id:
            lines = self.formula_version_id.get_lines_snapshot()
        else:
            lines = [{
                "raw_product_id": line.raw_product_id.id or False,
                "substance_id": line.substance_id.id or False,
                "substance_name_zh": line.substance_name_zh or "",
                "substance_name_en": line.substance_name_en or "",
                "cas_number": line.cas_number or "",
                "percent": line.percent or 0.0,
                "function": line.function or "",
            } for line in product.formula_line_ids]
        return {
            "version": self.version,
            "lang": self.lang,
            "sections": self.get_sections(),
            "assessment": assessment,
            "formula_lines": lines,
        }

    def _review_checklist_data(self):
        self.ensure_one()
        product = self.product_tmpl_id.sudo()
        try:
            assessment = json.loads(self.classification_json or "{}")
        except ValueError:
            assessment = {}
        try:
            options = json.loads(self.retrieval_options_json or "{}") or {}
        except ValueError:
            options = {}
        measured = {f: product[f] for f in measured_data.FIELD_MAP}
        measured.update(options.get("measured_overrides") or {})
        has_tests = measured_data.has_mixture_tests(measured)
        evidence_missing = (measured_data.missing_evidence(measured)
                            if has_tests else [])
        errors, warnings = self._run_consistency_check()
        pending = [line.strip() for line in (self.unresolved_text or "").splitlines()
                   if line.strip()]
        label = assessment.get("label") or {}
        transport = assessment.get("transport") or {}
        unlinked = len(product.formula_line_ids.filtered(
            lambda l: not l.raw_product_id))
        version_mismatch = bool(
            self.formula_version_id
            and self.formula_version_id.formula_fingerprint != self.formula_fingerprint)
        summary_present = bool(self.retrieval_summary_json
                               and self.retrieval_summary_json.strip()
                               not in ("{}", "[]"))
        return {
            "formula_line_count": len(product.formula_line_ids),
            "formula_unlinked_count": unlinked,
            "formula_total": product.formula_total,
            "formula_version": (self.formula_version_id.version
                                if self.formula_version_id else None),
            "formula_version_mismatch": version_mismatch,
            "input_valid": assessment.get("input_valid"),
            "consistency_errors": errors,
            "consistency_warnings": warnings,
            "pending_items": pending,
            "retrieval_summary_present": summary_present,
            "retrieval_reviewed": bool(self.retrieval_reviewed_by),
            "transport": transport,
            "has_mixture_tests": has_tests,
            "evidence_missing": evidence_missing,
            "h_codes": label.get("h_codes") or [],
            "signal_word": label.get("signal_word") or "",
            "pictograms": label.get("pictograms") or [],
        }

    def _check_review_signoff(self):
        self.ensure_one()
        if (not self.review_signed_at or not self.review_fingerprint
                or self.review_fingerprint != self.fingerprint):
            raise UserError(
                "发布前请在「审核中心」完成结构化签核：当前文档尚未签核，"
                "或文档指纹已变化，需要重新打开审核中心确认并签核。")
        fresh = review_center.build_checklist(self._review_checklist_data())
        errors = [i for i in fresh if i["status"] == "error"]
        if errors:
            raise UserError(
                "审核中心存在阻断项，无法发布："
                + "；".join(i["label"] + "：" + i["detail"] for i in errors[:3]))
        try:
            acks = json.loads(self.review_ack_json or "{}") or {}
        except ValueError:
            acks = {}
        unacked = [i for i in fresh
                   if i["status"] == "warn" and not acks.get(i["key"])]
        if unacked:
            raise UserError(
                "审核中心仍有未确认的提示项："
                + "；".join(i["label"] for i in unacked[:5])
                + "。请在审核中心勾选确认后重新签核。")

    def action_open_review_center(self):
        self.ensure_one()
        self._check_technician()
        wizard = self.env["msds.review.center.wizard"].sudo().create({
            "document_id": self.id,
            "review_note": self.review_note or "",
        })
        wizard._populate()
        return {
            "type": "ir.actions.act_window",
            "name": "MSDS 审核中心 / 版本对比",
            "res_model": "msds.review.center.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    def _check_publishable(self):
        self.ensure_one()
        product_sudo = self.product_tmpl_id.sudo()
        placeholders = product_sudo.formula_line_ids.filtered(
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
                product_sudo.formula_fingerprint:
            raise UserError("Cannot publish: formula changed since this "
                            "MSDS was generated; regenerate a new version.")
        errors, _warnings = self._run_consistency_check()
        if errors:
            raise UserError("Cannot publish: consistency check failed: "
                            + " ".join(errors))
        self._check_review_signoff()

    def _run_consistency_check(self):
        self.ensure_one()
        try:
            assessment = json.loads(self.classification_json or "{}")
        except ValueError:
            assessment = {}
        known = set()
        for code in ((assessment.get("label") or {}).get("h_codes") or []) \
                + ((assessment.get("label") or {}).get("p_codes") or []):
            for part in str(code).split("+"):
                if hp_statements.statement_text(part, self.lang):
                    known.add(part)
        return consistency.check_consistency(
            assessment, self.get_sections(), known_hp=known)

    def action_check_consistency(self):
        self._check_technician()
        for doc in self:
            errors, warnings = doc._run_consistency_check()
            lines = (["ERROR: " + e for e in errors]
                     + ["WARNING: " + w for w in warnings]
                     or ["Consistency check passed."])
            doc.with_context(chemdoc_workflow=True).write(
                {"consistency_text": "\n".join(lines)})
        return True

    def _review_years(self):
        raw = self.env["ir.config_parameter"].sudo().get_str(
            "chemdoc_studio.review_years",
            review_reminder.DEFAULT_REVIEW_YEARS)
        try:
            return max(1, int(raw))
        except (TypeError, ValueError):
            return review_reminder.DEFAULT_REVIEW_YEARS

    @api.model
    def _cron_review_reminders(self):
        """Daily: activity for published MSDS due soon / overdue.

        Assigned to the approver (fallback: first ChemDoc admin);
        skips documents that already have an open review activity.
        """
        today = fields.Date.today()
        docs = self.search([("state", "=", "published"),
                            ("review_due_date", "!=", False)])
        created = 0
        for doc in docs:
            if not review_reminder.needs_reminder(
                    doc.state, doc.review_due_date, today):
                continue
            existing = self.env["mail.activity"].search([
                ("res_model", "=", "msds.document"),
                ("res_id", "=", doc.id),
                ("summary", "ilike", "MSDS review due")], limit=1)
            if existing:
                continue
            user = doc.approved_by or self.env.ref(
                "chemdoc_studio.group_msds_admin").users[:1]
            if not user:
                continue
            doc.activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=doc.review_due_date,
                summary="MSDS review due: %s" % doc.name,
                note="Published MSDS reaches its review-due date (%s). "
                     "Review against current regulations/formula and "
                     "publish a new version if needed."
                     % doc.review_due_date,
                user_id=user.id)
            created += 1
        return created

    def get_revision_date(self):
        self.ensure_one()
        dt = self.approved_date or self.create_date
        return dt.strftime("%Y-%m-%d") if dt else ""

    def action_submit_review(self):
        return self._transition("submit_review")

    def action_reject(self):
        return self._transition("reject")

    def action_publish(self):
        return self._transition("publish")

    def action_print_msds(self):
        self.ensure_one()
        access.check_download(self.env, "msds")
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
