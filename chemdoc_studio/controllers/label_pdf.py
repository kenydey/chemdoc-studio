# -*- coding: utf-8 -*-
import base64
import io
import json
import re
import zipfile

import qrcode

try:
    import pymupdf as fitz
except ImportError:
    import fitz
from odoo import http
from odoo.http import request


def _render_wizard_pdf(env, wizard):
    paperformat = wizard.template_id.paperformat_id
    env = env(context=dict(
        env.context,
        chemdoc_paperformat_id=paperformat.id if paperformat else False))
    pdf, _fmt = env['ir.actions.report']._render_qweb_pdf(
        'chemdoc_studio.action_report_ghs_label_scene', [wizard.id])
    return pdf


def _safe_name(value, fallback='label'):
    value = re.sub(r'[^0-9A-Za-z\u4e00-\u9fff._-]+', '_', str(value or ''))
    return value.strip('_')[:60] or fallback


def _render_batch_line_pdf(env, batch, spec):
    """Render one batch line using its own template paperformat/scene."""
    template = spec['template']
    product = spec['product']
    print_wizard = env['ghs.label.print.wizard'].sudo().create({
        'template_id': template.id,
        'product_ids': [(6, 0, [product.id])],
        'copies': spec['copies'],
        'source': 'wizard',
        'scene_json': json.dumps(template.get_scene(), ensure_ascii=False),
        'manual_json': json.dumps(spec['manual'] or {}, ensure_ascii=False),
        'preview_only': bool(batch.preview_only),
        'allow_draft': bool(batch.preview_only),
        'msds_id': spec.get('msds_id') or False,
    })
    try:
        return _render_wizard_pdf(env, print_wizard)
    finally:
        print_wizard.sudo().unlink()


class ChemdocLabelPdfController(http.Controller):

    @http.route('/chemdoc_studio/label/pdf/<int:wizard_id>', type='http',
                auth='user', methods=['GET'])
    def label_pdf(self, wizard_id, **kwargs):
        wizard = request.env['ghs.label.print.wizard'].browse(wizard_id)
        if not wizard.exists():
            raise request.not_found()
        pdf = _render_wizard_pdf(request.env, wizard)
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


class ChemdocLabelPngController(http.Controller):

    @http.route('/chemdoc_studio/label/png/<int:wizard_id>', type='http',
                auth='user', methods=['GET'])
    def label_png(self, wizard_id, page=1, **kwargs):
        wizard = request.env['ghs.label.print.wizard'].browse(wizard_id)
        if not wizard.exists():
            raise request.not_found()
        pdf = _render_wizard_pdf(request.env, wizard)
        doc = fitz.open(stream=pdf, filetype='pdf')
        idx = max(0, min(len(doc) - 1, int(page or 1) - 1))
        png = doc[idx].get_pixmap(dpi=200).tobytes('png')
        filename = 'GHS_Label_%s_p%s.png' % (wizard.id, idx + 1)
        return request.make_response(png, headers=[
            ('Content-Type', 'image/png'),
            ('Content-Length', str(len(png))),
            ('Content-Disposition', 'inline; filename="%s"' % filename),
        ])

    @http.route('/chemdoc_studio/label/batch/pdf/<int:batch_id>',
                type='http', auth='user', methods=['GET'])
    def label_batch_pdf(self, batch_id, **kwargs):
        from odoo.addons.chemdoc_studio.services import access
        access.check_download(request.env, 'ghs_label')
        batch = request.env['ghs.label.batch.wizard'].sudo().browse(batch_id)
        if not batch.exists():
            raise request.not_found()
        out = fitz.open()
        for spec in batch.line_specs():
            pdf = _render_batch_line_pdf(request.env, batch, spec)
            src = fitz.open(stream=pdf, filetype='pdf')
            out.insert_pdf(src)
            src.close()
        data = out.tobytes()
        out.close()
        filename = 'GHS_Batch_Labels_%s.pdf' % batch.id
        return request.make_response(data, headers=[
            ('Content-Type', 'application/pdf'),
            ('Content-Length', str(len(data))),
            ('Content-Disposition', 'inline; filename="%s"' % filename),
        ])

    @http.route('/chemdoc_studio/label/batch/png/<int:wizard_id>',
                type='http', auth='user', methods=['GET'])
    def label_batch_png_zip(self, wizard_id, **kwargs):
        from odoo.addons.chemdoc_studio.services import access
        access.check_download(request.env, 'ghs_label')
        batch = request.env['ghs.label.batch.wizard'].sudo().browse(wizard_id)
        if not batch.exists():
            raise request.not_found()
        buf = io.BytesIO()
        counter = 0
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
            for spec in batch.line_specs():
                pdf = _render_batch_line_pdf(request.env, batch, spec)
                doc = fitz.open(stream=pdf, filetype='pdf')
                product = _safe_name(spec['product'].name, 'label')
                lot = _safe_name(spec['manual'].get('production_batch'), '')
                for idx in range(len(doc)):
                    counter += 1
                    pix = doc[idx].get_pixmap(dpi=200)
                    name = '%03d_%s%s_p%d.png' % (
                        counter, product, ('_' + lot) if lot else '', idx + 1)
                    zf.writestr(name, pix.tobytes('png'))
                doc.close()
        data = buf.getvalue()
        filename = 'GHS_Batch_Labels_%s.zip' % batch.id
        return request.make_response(data, headers=[
            ('Content-Type', 'application/zip'),
            ('Content-Length', str(len(data))),
            ('Content-Disposition',
             'attachment; filename="%s"' % filename),
        ])

class ChemdocLabelTemplateJsonController(http.Controller):

    @http.route('/chemdoc_studio/label/template/<int:template_id>/json',
                type='http', auth='user', methods=['GET'])
    def label_template_json(self, template_id, **kwargs):
        rec = request.env['ghs.label.template'].browse(template_id)
        if not rec.exists():
            raise request.not_found()
        width, height = rec._scene_size()
        payload = {
            "format": "chemdoc-ghs-template-v1",
            "name": rec.name,
            "lang": rec.lang,
            "layout": rec.layout,
            "width_mm": width, "height_mm": height,
            "scene": rec.get_scene(),
        }
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode('utf-8')
        return request.make_response(data, headers=[
            ('Content-Type', 'application/json; charset=utf-8'),
            ('Content-Length', str(len(data))),
            ('Content-Disposition',
             'attachment; filename="chemdoc_template_%s.json"' % rec.id),
        ])
