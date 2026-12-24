# -*- coding: utf-8 -*-
from odoo import models
from odoo.exceptions import UserError

from ..services import access

REPORT_DOC_TYPES = {
    "chemdoc_studio.action_report_msds": "msds",
    "chemdoc_studio.action_report_coa": "coa",
    "chemdoc_studio.action_report_tds": "tds",
    "chemdoc_studio.action_report_ghs_label": "ghs_label",
    "chemdoc_studio.action_report_ghs_label_scene": "ghs_label",
    "chemdoc_studio.report_ghs_label_scene": "ghs_label",
    "chemdoc_studio.report_msds_document": "msds",
    "chemdoc_studio.report_coa_document": "coa",
    "chemdoc_studio.report_tds_document": "tds",
    "chemdoc_studio.report_ghs_label": "ghs_label",
}


class IrActionsReport(models.Model):
    _inherit = "ir.actions.report"

    def get_paperformat(self):
        pf_id = self.env.context.get("chemdoc_paperformat_id")
        if pf_id:
            return self.env["report.paperformat"].sudo().browse(int(pf_id))
        return super().get_paperformat()

    def _chemdoc_check_report_download(self, report_ref):
        report = self._get_report(report_ref)
        xmlid = report.get_external_id().get(report.id) or ""
        doc_type = REPORT_DOC_TYPES.get(xmlid)
        if not doc_type and report.report_name:
            doc_type = REPORT_DOC_TYPES.get(report.report_name)
        if doc_type:
            access.check_download(self.env, doc_type)

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        self._chemdoc_check_report_download(report_ref)
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)

    def _render_qweb_html(self, report_ref, docids, data=None):
        self._chemdoc_check_report_download(report_ref)
        return super()._render_qweb_html(report_ref, docids, data=data)
