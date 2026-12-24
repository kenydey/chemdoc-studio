import base64
import json

from odoo import fields, models
from odoo.exceptions import UserError

from ..services import delivery as delivery_logic
from ..services import access


class DeliveryPackageWizard(models.TransientModel):
    """One-click customer delivery package (batch 5, plan sec. 14):
    latest published MSDS+COA+TDS+GHS label per product, zipped.
    Only published documents are ever included, so Sales can use it
    without seeing drafts (record rules enforce the same)."""
    _name = "delivery.package.wizard"
    _description = "Delivery Package"

    product_ids = fields.Many2many(
        "product.template", string="Products",
        help="为空 = 所有拥有 MSDS/TDS/COA 的产品")
    lang = fields.Selection([("zh_CN", "Chinese"), ("en_US", "English")],
                            default="zh_CN", required=True)
    include_msds = fields.Boolean("MSDS", default=True)
    include_coa = fields.Boolean("COA", default=True)
    include_tds = fields.Boolean("TDS", default=True)
    include_label = fields.Boolean("GHS Label", default=True)
    require_complete = fields.Boolean(
        "Require Complete Package",
        help="Refuse to build when any requested document is missing; "
             "otherwise missing items are listed in MANIFEST.txt / PDF.")
    latest_only = fields.Boolean(
        "每个类型仅导出最新已发布版本", default=True,
        help="取消勾选后按日期筛选范围导出所有已发布版本。")
    date_from = fields.Date("发布日期从")
    date_to = fields.Date("发布日期到")
    include_manifest_pdf = fields.Boolean("生成 PDF 清单", default=True)
    manifest_rows_json = fields.Text(readonly=True)
    lot_id = fields.Many2one(
        "stock.lot", "Batch / Lot (COA + label)",
        help="When set, the COA for this lot is preferred and the lot "
             "number is printed on the label.")
    package_file = fields.Binary("Package (zip)", readonly=True)
    package_filename = fields.Char(readonly=True)
    missing_text = fields.Text("Missing Documents", readonly=True)

    def _include_set(self):
        self.ensure_one()
        out = set()
        for dtype in delivery_logic.DOC_TYPES:
            if getattr(self, "include_" + dtype):
                out.add(dtype)
        return out

    def _in_date_range(self, dt):
        if not self.date_from and not self.date_to:
            return True
        if not dt:
            return False
        date_txt = str(dt)[:10]
        if self.date_from and date_txt < str(self.date_from):
            return False
        if self.date_to and date_txt > str(self.date_to):
            return False
        return True

    def _product_docs(self, product):
        def rows(records, key, date_attr):
            out = []
            for r in records:
                dt = getattr(r, date_attr, False) or getattr(
                    r, "approved_date", False) or r.create_date
                dt_txt = str(dt)[:10] if dt else ""
                if not self._in_date_range(dt):
                    continue
                out.append({
                    "id": r.id, "state": r.state,
                    "version": getattr(r, "version", None),
                    "date": dt_txt,
                    "sort_key": "%s|%s|%s" % (
                        getattr(r, key, "") or "", dt_txt, r.id),
                })
            return out
        prod = product.sudo()
        coas = prod.coa_ids
        if self.lot_id:
            lot_coas = coas.filtered(lambda c: c.lot_id == self.lot_id)
            if lot_coas:
                coas = lot_coas
        return {
            "msds": rows(prod.msds_ids.filtered(
                lambda d: d.lang == self.lang), "version", "approved_date"),
            "coa": rows(coas, "test_date", "test_date"),
            "tds": rows(prod.tds_ids.filtered(
                lambda d: d.lang == self.lang), "version", "approved_date"),
        }

    def _render_pdf(self, report_xmlid, res_ids, context=None):
        report = self.env.ref(report_xmlid)
        if context:
            report = report.with_context(**context)
        content, _fmt = report._render_qweb_pdf(
            report.report_name, res_ids)
        return content

    def action_build(self):
        self.ensure_one()
        access.check_download(self.env, "delivery")
        include = self._include_set()
        if not include:
            raise UserError("Select at least one document type.")
        blocked = []
        for dtype in sorted(include):
            access_dtype = "ghs_label" if dtype == "label" else dtype
            if not access.user_can_download(self.env, access_dtype):
                blocked.append(access_dtype)
        if blocked:
            raise UserError(
                "当前账号角色没有以下文档的下载权限，无法生成交付包：%s"
                % ", ".join(sorted(blocked)))
        target_products = self.product_ids
        if not target_products:
            target_products = self.env["product.template"].sudo().search([
                "|", "|",
                ("msds_ids", "!=", False),
                ("tds_ids", "!=", False),
                ("coa_ids", "!=", False),
            ])
        if not target_products:
            raise UserError("没有可导出的产品。")
        products = [{"name": p.name, "record": p,
                     "docs": self._product_docs(p)}
                    for p in target_products]
        entries, missing = delivery_logic.plan_package(
            products, include, latest_only=self.latest_only)
        if missing and self.require_complete:
            raise UserError("Package incomplete:\n" + "\n".join(missing))
        if not entries:
            raise UserError("Nothing to package:\n" + "\n".join(missing))
        by_name = {p["name"]: p["record"] for p in products}
        report_of = {"msds": "chemdoc_studio.action_report_msds",
                     "coa": "chemdoc_studio.action_report_coa",
                     "tds": "chemdoc_studio.action_report_tds"}
        files = {}
        for entry in entries:
            if entry["type"] == "label":
                files[entry["filename"]] = self._render_label(
                    by_name[entry["product"]])
            else:
                files[entry["filename"]] = self._render_pdf(
                    report_of[entry["type"]], [entry["doc"]["id"]])
        manifest_rows = []
        for seq, entry in enumerate(entries, start=1):
            doc = entry.get("doc") or {}
            manifest_rows.append({
                "seq": seq, "product": entry.get("product") or "",
                "type": entry.get("type", "").upper(),
                "version": doc.get("version") or "",
                "date": doc.get("date") or "",
                "filename": entry.get("filename") or "",
                "status": "已包含",
            })
        for item in missing:
            manifest_rows.append({
                "seq": "", "product": "", "type": "", "version": "",
                "date": "", "filename": item, "status": "缺失",
            })
        files["MANIFEST.txt"] = delivery_logic.manifest_text(
            entries, missing).encode("utf-8")
        self.write({
            "manifest_rows_json": json.dumps(
                manifest_rows, ensure_ascii=False),
            "missing_text": "\n".join(missing) or False,
        })
        if self.include_manifest_pdf:
            try:
                files["MANIFEST.pdf"] = self._render_pdf(
                    "chemdoc_studio.action_report_delivery_manifest", [self.id])
            except Exception:
                # keep TXT manifest even if PDF renderer is unavailable
                pass
        self.write({
            "package_file": base64.b64encode(
                delivery_logic.build_zip(files)).decode("ascii"),
            "package_filename": "chemdoc_delivery_package.zip",
        })
        return {"type": "ir.actions.act_window",
                "name": "Delivery Package",
                "res_model": self._name, "res_id": self.id,
                "view_mode": "form", "target": "new"}

    def get_manifest_rows(self):
        self.ensure_one()
        try:
            rows = json.loads(self.manifest_rows_json or "[]")
        except ValueError:
            rows = []
        return rows if isinstance(rows, list) else []

    def _render_label(self, product):
        template = self.env["ghs.label.template"].search(
            [("is_default", "=", True)], limit=1) or \
            self.env["ghs.label.template"].search([], limit=1)
        if not template:
            raise UserError("No GHS label template configured.")
        manual = {}
        if self.lot_id:
            manual["production_batch"] = self.lot_id.name or ""
        wizard = self.env["ghs.label.print.wizard"].create({
            "template_id": template.id,
            "product_ids": [(6, 0, product.ids)],
            "lot_id": self.lot_id.id or False,
            "copies": 1, "source": "wizard",
            "scene_json": json.dumps(template.get_scene(), ensure_ascii=False),
            "manual_json": json.dumps(manual, ensure_ascii=False),
        })
        pf = template.paperformat_id
        return self._render_pdf(
            "chemdoc_studio.action_report_ghs_label_scene", wizard.ids,
            context={"chemdoc_paperformat_id": pf.id if pf else False})
