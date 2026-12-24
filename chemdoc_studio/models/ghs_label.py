import json

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..services import ghs_label as label_service
from ..services import ghs_label_scene as scene_service
from ..services import access


class GhsLabelTemplate(models.Model):
    """GHS label template (plan 13.1): size/layout/element switches/lang.

    Borrowed form, not the PySide6 drag canvas: fixed layouts + data
    auto-filled from the published MSDS. Template edits are
    technician/admin only (access rights); Sales may print.
    """
    _name = "ghs.label.template"
    _description = "GHS Label Template"
    _order = "is_default desc, name"

    name = fields.Char(required=True)
    size_preset = fields.Selection(
        [(key, "%s mm" % key.replace("x", " x "))
         for key in label_service.SIZE_PRESETS],
        default="100x150", required=True)
    width_mm = fields.Float("Width (mm)", help="Custom size; overrides "
                            "the preset when set.")
    height_mm = fields.Float("Height (mm)")
    layout = fields.Selection(
        [("standard", "Standard"), ("small", "Small label"),
         ("transport", "Transport label")],
        default="standard", required=True)
    lang = fields.Selection(
        [("zh_CN", "Chinese"), ("en_US", "English"),
         ("bilingual", "Bilingual (ZH/EN)")],
        default="zh_CN", required=True)
    font_size = fields.Selection(
        [("small", "Small"), ("medium", "Medium"), ("large", "Large")],
        default="medium", required=True)
    is_default = fields.Boolean("Default Template")
    categ_id = fields.Many2one(
        "product.category", "Product Category",
        help="Empty = applies to all products.")
    paperformat_id = fields.Many2one(
        "report.paperformat", "Paper Format",
        help="Set to the label size; seeded presets ship with the module.")
    # element switches (plan 13.1)
    show_pictograms = fields.Boolean("Pictograms", default=True)
    show_signal_word = fields.Boolean("Signal Word", default=True)
    show_h_statements = fields.Boolean("H Statements", default=True)
    show_p_statements = fields.Boolean("P Statements", default=True)
    show_components = fields.Boolean("Component Table", default=True)
    show_supplier = fields.Boolean("Supplier Info", default=True)
    show_qr_code = fields.Boolean("QR Code", default=False)
    show_logo = fields.Boolean("Logo", default=True)
    show_lot_number = fields.Boolean("Lot Number", default=True)
    show_production_date = fields.Boolean("Production Date", default=False)
    show_net_content = fields.Boolean("Net Content", default=True)
    active = fields.Boolean(default=True)
    scene_json = fields.Text(
        "标签场景 (JSON)", copy=True,
        help="所见即所得编辑器保存的画布与图元 JSON；为空时按旧模板设置生成默认场景。")

    def _as_dict(self):
        self.ensure_one()
        return {
            "layout": self.layout, "lang": self.lang,
            "font_size": self.font_size, "size_preset": self.size_preset,
            "width_mm": self.width_mm or None,
            "height_mm": self.height_mm or None,
            "elements": {
                "pictograms": self.show_pictograms,
                "signal_word": self.show_signal_word,
                "h_statements": self.show_h_statements,
                "p_statements": self.show_p_statements,
                "components": self.show_components,
                "supplier": self.show_supplier,
                "qr_code": self.show_qr_code,
                "logo": self.show_logo,
                "lot_number": self.show_lot_number,
                "production_date": self.show_production_date,
                "net_content": self.show_net_content,
            },
        }

    @api.constrains("layout", "lang", "font_size", "size_preset",
                    "width_mm", "height_mm", "show_pictograms",
                    "show_signal_word", "show_h_statements")
    def _check_template(self):
        for template in self:
            errors = label_service.validate_template(template._as_dict())
            if errors:
                raise ValidationError("; ".join(errors))

    @api.model
    def default_for_product(self, product):
        """Category-specific template wins, else the flagged default."""
        domain = [("active", "=", True)]
        categ = product.categ_id if product else False
        while categ:
            found = self.search(domain + [("categ_id", "=", categ.id)],
                                limit=1)
            if found:
                return found
            categ = categ.parent_id
        return self.search(domain + [("is_default", "=", True)], limit=1) \
            or self.search(domain, limit=1)

    # -- Stage 4: scene designer support ---------------------------------
    def _scene_size(self):
        self.ensure_one()
        return label_service.resolve_size(self._as_dict())

    def get_scene(self):
        self.ensure_one()
        width, height = self._scene_size()
        scene = None
        if self.scene_json:
            try:
                scene = json.loads(self.scene_json)
            except ValueError:
                scene = None
        return scene_service.normalize_scene(
            scene, width or 100.0, height or 150.0)

    def _ensure_paperformat(self):
        """Make sure the template paperformat matches its width/height."""
        for template in self:
            width, height = template._scene_size()
            if not width or not height:
                continue
            pf = template.paperformat_id
            if (pf and abs((pf.page_width or 0) - float(width)) < 0.01
                    and abs((pf.page_height or 0) - float(height)) < 0.01):
                fix = {}
                if not pf.disable_shrinking:
                    fix["disable_shrinking"] = True
                if (pf.dpi or 0) != 96:
                    fix["dpi"] = 96
                if fix:
                    pf.sudo().write(fix)
                continue
            orientation = "Landscape" if width > height else "Portrait"
            vals = {
                "name": "ChemDoc Label %sx%s (T%s)" % (
                    ("%g" % width), ("%g" % height), template.id or "new"),
                "format": "custom", "page_width": width,
                "page_height": height, "orientation": orientation,
                "margin_top": 0, "margin_bottom": 0,
                "margin_left": 0, "margin_right": 0,
                "header_spacing": 0, "dpi": 96,
                "disable_shrinking": True,
            }
            new_pf = self.env["report.paperformat"].sudo().create(vals)
            template.sudo().with_context(chemdoc_label_skip_sync=True).write(
                {"paperformat_id": new_pf.id})

    @api.model_create_multi
    def create(self, vals_list):
        templates = super().create(vals_list)
        for template in templates:
            if not template.scene_json:
                width, height = template._scene_size()
                scene = scene_service.default_scene(
                    width or 100.0, height or 150.0, template._as_dict())
                template.sudo().with_context(chemdoc_label_skip_sync=True).write(
                    {"scene_json": json.dumps(scene, ensure_ascii=False)})
            template._ensure_paperformat()
        return templates

    def write(self, vals):
        res = super().write(vals)
        if self.env.context.get("chemdoc_label_skip_sync"):
            return res
        if "scene_json" not in vals and any(
                k in vals for k in ("width_mm", "height_mm", "size_preset")):
            for template in self:
                width, height = template._scene_size()
                scene = template.get_scene()
                scene["canvas"] = {"width_mm": width or 100.0,
                                   "height_mm": height or 150.0}
                template.sudo().with_context(chemdoc_label_skip_sync=True).write(
                    {"scene_json": json.dumps(scene, ensure_ascii=False)})
        if any(k in vals for k in ("width_mm", "height_mm", "size_preset")):
            self._ensure_paperformat()
        return res

    def action_open_designer(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "chemdoc_label_designer",
            "name": "GHS 标签设计器",
            "params": {"template_id": self.id},
        }

    # -- RPC for OWL designer ---------------------------------------------
    @api.model
    def get_designer_data(self, product_id=None, template_id=None,
                          record_id=None, msds_id=None, manual_json=None):
        Template = self.sudo()
        record = None
        if record_id:
            record = self.env["ghs.label.record"].sudo().browse(int(record_id))
            if record.exists():
                template_id = template_id or record.template_id.id
                product_id = product_id or record.product_tmpl_id.id
        template = (Template.browse(int(template_id)) if template_id
                    else None)
        if not template or not template.exists():
            template = Template.search([], order="is_default desc, id",
                                       limit=1)
        if not template:
            raise UserError("请先创建 GHS 标签模板。")
        Product = self.env["product.template"].sudo()
        product = Product.browse(int(product_id)) if product_id else None
        if not product or not product.exists():
            product = Product.search(
                [("formula_line_ids", "!=", False)], limit=1)
        manual = {}
        scene = template.get_scene()
        if record and record.exists():
            try:
                manual = json.loads(record.manual_json or "{}") or {}
            except ValueError:
                manual = {}
            try:
                rec_scene = json.loads(record.scene_json or "{}")
                if rec_scene.get("items"):
                    width, height = template._scene_size()
                    scene = scene_service.normalize_scene(
                        rec_scene, width or 100.0, height or 150.0)
            except ValueError:
                pass
        if manual_json:
            try:
                extra = json.loads(manual_json)
                if isinstance(extra, dict):
                    manual.update(extra)
            except ValueError:
                pass
        msds = None
        msds_options = []
        if product and product.exists():
            docs = self.env["msds.document"].sudo().search(
                [("product_tmpl_id", "=", product.id)],
                order="version desc, id desc")
            msds_options = [{
                "id": d.id, "name": "%s v%s [%s]" % (
                    d.name, d.version, d.state), "state": d.state,
                "version": d.version, "lang": d.lang,
            } for d in docs]
            if msds_id:
                msds = docs.filtered(lambda d: d.id == int(msds_id))[:1]
            if not msds:
                msds = docs.filtered(lambda d: d.state == "published")[:1]
            if not msds:
                msds = docs[:1]
        roles = {}
        is_draft = True
        if product and product.exists():
            components = label_components_for_doc(msds) if msds else []
            classification = {}
            sections = []
            if msds:
                try:
                    classification = json.loads(
                        msds.classification_json or "{}")
                except ValueError:
                    classification = {}
                sections = msds.get_sections()
            company = self.env.company
            product_info = {
                "name": product.name,
                "default_code": product.default_code or "",
                "cas_number": product.cas_number or "",
                "net_content": manual.get("net_content") or "",
                "qr_content": "product:%s;msds:v%s;batch:%s;date:%s" % (
                    product.default_code or product.id,
                    msds.version if msds else "",
                    manual.get("production_batch") or "",
                    manual.get("production_date") or ""),
            }
            roles = label_service.build_label_roles(
                product_info,
                {"state": msds.state if msds else "none",
                 "version": msds.version if msds else "",
                 "lang": msds.lang if msds else "zh_CN",
                 "classification": classification,
                 "sections": sections, "components": components},
                template._as_dict(),
                lot={"name": manual.get("production_batch") or "",
                     "production_date": manual.get("production_date") or ""},
                company={
                    "name": company.name,
                    "address": company.partner_id.contact_address or "",
                    "phone": company.phone or "",
                    "email": company.email or "",
                    "emergency_phone":
                        company.chemdoc_emergency_phone or "",
                },
                manual=manual)
            is_draft = (not msds) or msds.state != "published"
        products = Product.search(
            [("formula_line_ids", "!=", False)], limit=200)
        templates = self.sudo().search([("active", "=", True)],
                                       order="is_default desc, name")
        company = self.env.company
        logo_url = ("/web/image/res.company/%s/logo?unique=%s"
                    % (company.id, company.write_date.timestamp()
                       if hasattr(company.write_date, "timestamp") else "1")
                    ) if company.logo else ""
        width, height = template._scene_size()
        return {
            "template_id": template.id,
            "template_name": template.name,
            "template_lang": template.lang,
            "templates": [{"id": t.id, "name": t.name} for t in templates],
            "scene": scene,
            "width_mm": width or 100.0, "height_mm": height or 150.0,
            "product_id": product.id if product else False,
            "product_name": product.name if product else "",
            "products": [{"id": p.id, "name": p.name} for p in products],
            "msds_options": msds_options,
            "msds_id": msds.id if msds else False,
            "msds_state": msds.state if msds else "",
            "is_draft": is_draft,
            "roles": roles,
            "manual": manual,
            "logo_url": logo_url,
            "allow_edit": access.user_can_edit(self.env, "ghs_label"),
            "can_download": access.user_access_level(
                self.env, "ghs_label") != access.ACCESS_NONE,
        }

    @api.model
    def auto_layout_designer(self, scene_json, template_id=None,
                             product_id=None, msds_id=None, manual_json=None):
        if access.user_access_level(self.env, "ghs_label") == access.ACCESS_NONE:
            raise UserError("当前账号没有 GHS 标签权限。")
        try:
            scene = json.loads(scene_json) if isinstance(scene_json, str) \
                else scene_json
        except ValueError:
            raise UserError("标签场景 JSON 格式错误。")
        template = (self.sudo().browse(int(template_id)) if template_id
                    else self.sudo().search([], order="is_default desc, id",
                                            limit=1))
        if template and template.exists():
            width, height = template._scene_size()
        else:
            canvas = scene.get("canvas") or {}
            width = canvas.get("width_mm") or 100
            height = canvas.get("height_mm") or 150
        scene = scene_service.normalize_scene(scene, width, height)
        roles = {}
        try:
            data = self.get_designer_data(
                product_id=product_id, template_id=template.id if template else None,
                msds_id=msds_id, manual_json=manual_json)
            roles = data.get("roles") or {}
        except Exception:
            roles = {}
        laid = scene_service.auto_layout(scene, roles)
        errors = scene_service.validate_scene(laid)
        if errors:
            raise UserError("智能排版结果校验失败：" + "；".join(errors))
        return {"scene": laid}

    @api.model
    def save_designer_template(self, template_id, scene_json,
                               width_mm=None, height_mm=None,
                               name=None, is_default=None):
        if not access.user_can_edit(self.env, "ghs_label"):
            raise UserError("当前账号没有编辑 GHS 标签模板的权限。")
        template = self.browse(int(template_id))
        if not template.exists():
            raise UserError("标签模板不存在。")
        try:
            scene = json.loads(scene_json) if isinstance(scene_json, str) \
                else scene_json
        except ValueError:
            raise UserError("标签场景 JSON 格式错误。")
        vals = {}
        if width_mm:
            scene.setdefault("canvas", {})["width_mm"] = float(width_mm)
            vals["width_mm"] = float(width_mm)
            vals["size_preset"] = "custom"
        if height_mm:
            scene.setdefault("canvas", {})["height_mm"] = float(height_mm)
            vals["height_mm"] = float(height_mm)
        errors = scene_service.validate_scene(scene)
        if errors:
            raise UserError("标签场景校验失败：" + "；".join(errors))
        vals["scene_json"] = json.dumps(scene, ensure_ascii=False)
        if name:
            vals["name"] = name
        if is_default is not None:
            vals["is_default"] = bool(is_default)
        template.write(vals)
        return {"template_id": template.id,
                "width_mm": template._scene_size()[0],
                "height_mm": template._scene_size()[1]}

    def action_export_template_json(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": "/chemdoc_studio/label/template/%s/json" % self.id,
            "target": "new",
        }

    @api.model
    def parse_designer_json(self, payload, template_id=None):
        """Parse an exported label/template JSON (or raw scene) for designer import."""
        if isinstance(payload, str):
            try:
                data = json.loads(payload)
            except ValueError:
                raise UserError("JSON 文件格式错误，无法解析。")
        else:
            data = payload
        if not isinstance(data, dict):
            raise UserError("JSON 内容不是标签对象。")
        scene = data.get("scene")
        if not isinstance(scene, dict) and isinstance(data.get("items"), list):
            scene = data
        if not isinstance(scene, dict) or not isinstance(scene.get("items"), list):
            raise UserError("JSON 中没有找到标签场景（scene/items）。")
        template = (self.sudo().browse(int(template_id)) if template_id
                    else self.sudo().search([], order="is_default desc, id",
                                            limit=1))
        width, height = (template._scene_size() if template and template.exists()
                         else (100.0, 150.0))
        canvas = scene.get("canvas") or {}
        width = float(canvas.get("width_mm") or data.get("width_mm")
                      or width or 100.0)
        height = float(canvas.get("height_mm") or data.get("height_mm")
                       or height or 150.0)
        scene = scene_service.normalize_scene(scene, width, height)
        errors = scene_service.validate_scene(scene)
        if errors:
            raise UserError("导入的标签场景校验失败：" + "；".join(errors))
        manual = data.get("manual")
        if not isinstance(manual, dict):
            manual = {}
        return {
            "scene": scene,
            "manual": manual,
            "name": data.get("name") or data.get("template") or "",
            "format": data.get("format") or "",
        }

    @api.model
    def save_designer_template_as(self, template_id, name, scene_json,
                                  width_mm=None, height_mm=None):
        if not access.user_can_edit(self.env, "ghs_label"):
            raise UserError("当前账号没有编辑 GHS 标签模板的权限。")
        current = self.sudo().browse(int(template_id)) if template_id else None
        if not name or not str(name).strip():
            raise UserError("请输入新模板名称。")
        try:
            scene = json.loads(scene_json) if isinstance(scene_json, str) \
                else scene_json
        except ValueError:
            raise UserError("标签场景 JSON 格式错误。")
        canvas = scene.setdefault("canvas", {})
        width = float(width_mm or canvas.get("width_mm") or 100.0)
        height = float(height_mm or canvas.get("height_mm") or 150.0)
        canvas["width_mm"] = width
        canvas["height_mm"] = height
        errors = scene_service.validate_scene(scene)
        if errors:
            raise UserError("标签场景校验失败：" + "；".join(errors))
        vals = {
            "name": str(name).strip(),
            "size_preset": "custom",
            "width_mm": width,
            "height_mm": height,
            "scene_json": json.dumps(scene, ensure_ascii=False),
        }
        if current and current.exists():
            vals.update({
                "layout": current.layout,
                "lang": current.lang,
                "font_size": current.font_size,
                "show_pictograms": current.show_pictograms,
                "show_signal_word": current.show_signal_word,
                "show_h_statements": current.show_h_statements,
                "show_p_statements": current.show_p_statements,
                "show_components": current.show_components,
                "show_supplier": current.show_supplier,
                "show_qr_code": current.show_qr_code,
                "show_logo": current.show_logo,
                "show_lot_number": current.show_lot_number,
                "show_production_date": current.show_production_date,
                "show_net_content": current.show_net_content,
            })
        new_tpl = self.sudo().create(vals)
        return {"template_id": new_tpl.id, "name": new_tpl.name}

    @api.model
    def create_label_preview(self, product_id=None, template_id=None,
                             scene_json=None, manual_json=None,
                             msds_id=None):
        template = (self.sudo().browse(int(template_id)) if template_id
                    else self.sudo().search([], limit=1))
        if not template or not template.exists():
            raise UserError("请先选择标签模板。")
        product = self.env["product.template"].sudo().browse(
            int(product_id)) if product_id else None
        if not product or not product.exists():
            raise UserError("请先选择产品。")
        width, height = template._scene_size()
        scene = scene_json
        if isinstance(scene, str):
            try:
                scene = json.loads(scene)
            except ValueError:
                scene = None
        scene = scene_service.normalize_scene(scene or template.get_scene(),
                                               width, height)
        errors = scene_service.validate_scene(scene)
        if errors:
            raise UserError("标签场景校验失败：" + "；".join(errors))
        wizard = self.env["ghs.label.print.wizard"].sudo().create({
            "template_id": template.id,
            "product_ids": [(6, 0, [product.id])],
            "copies": 1,
            "source": "wizard",
            "scene_json": json.dumps(scene, ensure_ascii=False),
            "manual_json": manual_json or "{}",
            "preview_only": True,
            "allow_draft": True,
            "msds_id": int(msds_id) if msds_id else False,
        })
        return {"wizard_id": wizard.id,
                "url": "/chemdoc_studio/label/pdf/%s" % wizard.id,
                "png_url": "/chemdoc_studio/label/png/%s" % wizard.id}


class GhsLabelPrintLog(models.Model):
    """Label print traceability (plan 13.1, after label_database)."""
    _name = "ghs.label.print.log"
    _description = "GHS Label Print Log"
    _order = "create_date desc"

    product_tmpl_id = fields.Many2one(
        "product.template", "Product", required=True, index=True)
    template_id = fields.Many2one(
        "ghs.label.template", "Label Template", required=True)
    msds_id = fields.Many2one(
        "msds.document", "Source MSDS (published)", required=True)
    msds_version = fields.Integer("MSDS Version", required=True)
    lot_id = fields.Many2one("stock.lot", "Batch / Lot")
    lot_name = fields.Char("Lot Number")
    copies = fields.Integer(default=1, required=True)
    printed_by = fields.Many2one(
        "res.users", "Printed By", default=lambda self: self.env.user,
        readonly=True)
    source = fields.Selection(
        [("product", "Product Form"), ("detail", "Product Detail (bulk)"),
         ("lot", "Stock Lot"), ("picking", "Picking Line"),
         ("wizard", "Print Wizard")],
        default="wizard", required=True)


def label_components_for_doc(doc):
    """Components for label roles; prefer new composition block."""
    if not doc:
        return []
    sections = doc.get_sections()
    out = []
    if len(sections) > 2:
        sec3 = sections[2] or {}
        block = None
        for b in sec3.get("blocks") or []:
            if b.get("type") == "composition":
                block = b
                break
        if block:
            rows = (block.get("all_rows") if doc.show_all_components
                    else block.get("rows")) or []
            for row in rows:
                out.append({
                    "name": row.get("name") or "",
                    "name_zh": row.get("name_zh") or "",
                    "name_en": row.get("name_en") or "",
                    "cas": row.get("cas") or "",
                    "percent": row.get("concentration") or "",
                })
            if out:
                return out
        for row in (sec3.get("rows") or [])[1:]:
            if len(row) >= 3:
                out.append({"name_zh": row[0], "name_en": "",
                            "cas": row[1], "percent": row[2]})
    return out


def published_msds_for(env, product, template):
    """The published MSDS a label may be sourced from, or raise."""
    lang = label_service.msds_lang_for_template(template._as_dict())
    # Label content is governed by GHS-label permission; read the source
    # MSDS with sudo so a role with label access but no MSDS access can print.
    doc = env["msds.document"].sudo().search([
        ("product_tmpl_id", "=", product.id), ("lang", "=", lang),
        ("state", "=", "published")], limit=1)
    if not doc:
        raise UserError(
            "No published MSDS (%s) for %s; GHS labels are printed only "
            "from a published MSDS. Generate, review and publish it "
            "first." % (lang, product.name))
    return doc


def label_data_for(env, product, template, lot=None, copies=1,
                   net_content="", production_date=""):
    """ORM glue: published MSDS -> pure build_label_data dict."""
    doc = published_msds_for(env, product, template)
    try:
        classification = json.loads(doc.classification_json or "{}")
    except ValueError:
        classification = {}
    components = label_components_for_doc(doc)
    company = env.company
    product_sudo = product.sudo()
    data = label_service.build_label_data(
        {"name": product_sudo.name,
         "cas_number": product_sudo.cas_number or "",
         "net_content": net_content,
         "qr_content": "product:%s;msds:v%s;lot:%s" % (
             product_sudo.default_code or product_sudo.id, doc.version,
             lot.name if lot else "")},
        {"state": doc.state, "version": doc.version, "lang": doc.lang,
         "classification": classification, "components": components},
        template._as_dict(),
        lot={"name": lot.name if lot else "",
             "production_date": production_date},
        company={"name": company.name,
                 "address": company.partner_id.contact_address or "",
                 "phone": company.phone or "",
                 "email": company.email or "",
                 "emergency_phone":
                     company.chemdoc_emergency_phone or ""},
        copies=copies)
    data["logo"] = company.logo if template.show_logo else False
    return data, doc
