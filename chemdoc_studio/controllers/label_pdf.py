# -*- coding: utf-8 -*-
import base64
import io

import qrcode
from odoo import http
from odoo.http import request


class ChemdocLabelPdfController(http.Controller):

    @http.route('/chemdoc_studio/label/pdf/<int:wizard_id>', type='http',
                auth='user', methods=['GET'])
    def label_pdf(self, wizard_id, **kwargs):
        wizard = request.env['ghs.label.print.wizard'].browse(wizard_id)
        if not wizard.exists():
            raise request.not_found()
        template = wizard.template_id
        paperformat = template.paperformat_id
        env = request.env(context=dict(
            request.env.context,
            chemdoc_paperformat_id=paperformat.id if paperformat else False))
        pdf, _fmt = env['ir.actions.report']._render_qweb_pdf(
            'chemdoc_studio.action_report_ghs_label_scene', [wizard.id])
        filename = "GHS_Label_%s.pdf" % wizard.id
        headers = [
            ('Content-Type', 'application/pdf'),
            ('Content-Length', str(len(pdf))),
            ('Content-Disposition', 'inline; filename="%s"' % filename),
        ]
        return request.make_response(pdf, headers=headers)


class ChemdocLabelQrController(http.Controller):

    @http.route('/chemdoc_studio/label/qr', type='http', auth='user',
                methods=['GET'], csrf=False)
    def label_qr(self, text='chemdoc', **kwargs):
        text = (text or 'chemdoc')[:1000]
        img = qrcode.make(text)
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        data = buf.getvalue()
        return request.make_response(data, headers=[
            ('Content-Type', 'image/png'),
            ('Content-Length', str(len(data))),
            ('Cache-Control', 'private, max-age=300'),
        ])


class ChemdocLabelJsonController(http.Controller):

    @http.route('/chemdoc_studio/label/record/<int:record_id>/json',
                type='http', auth='user', methods=['GET'])
    def label_record_json(self, record_id, **kwargs):
        rec = request.env['ghs.label.record'].browse(record_id)
        if not rec.exists():
            raise request.not_found()
        import json
        payload = {
            "format": "chemdoc-ghs-label-v1",
            "name": rec.name,
            "template": rec.template_id.name,
            "product": rec.product_tmpl_id.name,
            "scene": rec.get_scene(),
            "manual": rec.get_manual(),
            "version": rec.version,
            "msds_version": rec.msds_version,
        }
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode('utf-8')
        return request.make_response(data, headers=[
            ('Content-Type', 'application/json; charset=utf-8'),
            ('Content-Length', str(len(data))),
            ('Content-Disposition',
             'attachment; filename="chemdoc_label_%s_v%s.json"'
             % (rec.id, rec.version)),
        ])
