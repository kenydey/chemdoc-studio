# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError

from ..services.access import (
    ACCESS_EDIT_DOWNLOAD,
    ACCESS_NONE,
    ACCESS_READ_DOWNLOAD,
    ACCESS_READ_NO_DOWNLOAD,
    ACCESS_SELECTION,
    DOC_FIELDS,
    DOC_TYPES,
)

# Document-type -> model ACL templates.
# Each entry: (model technical name, operation subset, optional ir.access domain)
MODEL_RULES = {
    "formula": {
        "edit": [
            ("msds.formula.line", "crud", False),
            ("cas.match.wizard", "crud", False),
            ("chemdoc.formula.version", "crud", False),
            ("chemdoc.formula.version.line", "crud", False),
            ("chemdoc.formula.version.wizard", "crud", False),
            ("chemdoc.formula.import.wizard", "crud", False),
            ("chemical.substance", "r", False),
        ],
        "read": [
            ("msds.formula.line", "r", False),
            ("chemdoc.formula.version", "r", False),
            ("chemdoc.formula.version.line", "r", False),
            ("chemical.substance", "r", False),
        ],
    },
    "bom": {
        "edit": [
            ("mrp.bom", "crud", False),
            ("mrp.bom.line", "crud", False),
        ],
        "read": [
            ("mrp.bom", "r", False),
            ("mrp.bom.line", "r", False),
        ],
    },
    "msds": {
        "edit": [
            ("msds.document", "crud", False),
            ("msds.legacy.import.wizard", "crud", False),
            ("msds.review.center.wizard", "crud", False),
            ("msds.review.check.line", "crud", False),
            ("msds.review.diff.line", "crud", False),
        ],
        "read": [
            ("msds.document", "r", "[('state', '=', 'published')]"),
        ],
    },
    "raw_material": {
        "edit": [
            ("chemical.substance", "crud", False),
            ("chemical.oel", "crud", False),
            ("chemical.exposure", "crud", False),
            ("chemical.transport", "crud", False),
            ("chemical.retrieval.cache", "crud", False),
        ],
        "read": [
            ("chemical.substance", "r", False),
            ("chemical.oel", "r", False),
            ("chemical.exposure", "r", False),
            ("chemical.transport", "r", False),
        ],
    },
    "coa": {
        "edit": [
            ("coa.document", "crud", False),
            ("coa.line", "crud", False),
            ("coa.template.line", "crud", False),
        ],
        "read": [
            ("coa.document", "r", "[('state', '=', 'published')]"),
            ("coa.line", "r", "[('document_id.state', '=', 'published')]"),
        ],
    },
    "tds": {
        "edit": [
            ("tds.document", "crud", False),
            ("tds.section", "crud", False),
            ("tds.spec.line", "crud", False),
            ("tds.import.wizard", "crud", False),
        ],
        "read": [
            ("tds.document", "r", "[('state', '=', 'published')]"),
            ("tds.section", "r", "[('document_id.state', '=', 'published')]"),
            ("tds.spec.line", "r", "[('document_id.state', '=', 'published')]"),
        ],
    },
    "ghs_label": {
        "edit": [
            ("ghs.label.template", "crud", False),
            ("ghs.label.record", "crud", False),
            ("ghs.label.print.wizard", "crud", False),
            ("ghs.label.batch.wizard", "crud", False),
            ("ghs.label.batch.line", "crud", False),
            ("ghs.label.print.log", "cr", False),
        ],
        "read": [
            ("ghs.label.template", "r", False),
            ("ghs.label.record", "r", False),
            ("ghs.label.print.wizard", "crud", False),
            ("ghs.label.batch.wizard", "crud", False),
            ("ghs.label.batch.line", "crud", False),
            ("ghs.label.print.log", "cr", "[('create_uid', '=', user.id)]"),
        ],
    },
    "supplier_sds": {
        "edit": [
            ("supplier.sds.document", "crud", False),
            ("supplier.sds.import.wizard", "crud", False),
        ],
        "read": [
            ("supplier.sds.document", "r", False),
        ],
    },
    "delivery": {
        "edit": [
            ("delivery.package.wizard", "crud", False),
        ],
        "read": [
            ("delivery.package.wizard", "crud", False),
        ],
    },
}

DOC_MARKER_RULES = {
    "formula": ("group_chemdoc_formula_user", "group_chemdoc_formula_editor", None),
    "bom": ("group_chemdoc_bom_user", "group_chemdoc_bom_editor", None),
    "msds": ("group_chemdoc_msds_user", "group_chemdoc_msds_editor",
             "group_chemdoc_msds_downloader"),
    "raw_material": ("group_chemdoc_rawmat_user", "group_chemdoc_rawmat_editor", None),
    "coa": ("group_chemdoc_coa_user", "group_chemdoc_coa_editor",
            "group_chemdoc_coa_downloader"),
    "tds": ("group_chemdoc_tds_user", "group_chemdoc_tds_editor",
            "group_chemdoc_tds_downloader"),
    "ghs_label": (None, None, "group_chemdoc_ghs_downloader"),
    "supplier_sds": (None, None, None),
    "delivery": (None, None, None),
}

# menu xmlid -> (document types, predicate: any|edit|download)
MENU_RULES = [
    ("chemdoc_studio.menu_chemdoc_products",
     ["formula", "bom", "msds", "raw_material", "coa", "tds", "ghs_label", "delivery"], "any"),
    ("chemdoc_studio.menu_formula_version", ["formula"], "edit"),
    ("chemdoc_studio.menu_formula_import", ["formula"], "edit"),
    ("chemdoc_studio.menu_msds_management", ["msds"], "any"),
    ("chemdoc_studio.menu_msds_review_center", ["msds"], "edit"),
    ("chemdoc_studio.menu_msds_retrieval_wizard", ["msds"], "edit"),
    ("chemdoc_studio.menu_msds_legacy_import", ["msds"], "edit"),
    ("chemdoc_studio.menu_tds_management", ["tds"], "any"),
    ("chemdoc_studio.menu_tds_import", ["tds"], "edit"),
    ("chemdoc_studio.menu_chemdoc_raw_docs", ["supplier_sds"], "any"),
    ("chemdoc_studio.menu_chemdoc_base_data", ["formula", "raw_material"], "edit"),
    ("chemdoc_studio.menu_chemical_substance", ["formula", "raw_material"], "edit"),
    ("chemdoc_studio.menu_msds_document", ["msds"], "any"),
    ("chemdoc_studio.menu_chemdoc_material_list", ["bom"], "edit"),
    ("chemdoc_studio.menu_product_detail",
     ["formula", "bom", "msds", "raw_material", "coa", "tds"], "any"),
    ("chemdoc_studio.menu_coa_delivery", ["coa", "delivery"], "any"),
    ("chemdoc_studio.menu_coa_document", ["coa"], "any"),
    ("chemdoc_studio.menu_chemical_oel", ["raw_material"], "edit"),
    ("chemdoc_studio.menu_chemical_exposure", ["raw_material"], "edit"),
    ("chemdoc_studio.menu_chemical_transport", ["raw_material"], "edit"),
    ("chemdoc_studio.menu_ghs_labels", ["ghs_label"], "any"),
    ("chemdoc_studio.menu_ghs_label_template", ["ghs_label"], "any"),
    ("chemdoc_studio.menu_ghs_label_print_log", ["ghs_label"], "edit"),
    ("chemdoc_studio.menu_ghs_label_designer", ["ghs_label"], "edit"),
    ("chemdoc_studio.menu_ghs_label_library", ["ghs_label"], "any"),
    ("chemdoc_studio.menu_ghs_label_batch", ["ghs_label"], "edit"),
    ("chemdoc_studio.menu_tds_document", ["tds"], "any"),
    ("chemdoc_studio.menu_delivery_package", ["delivery"], "edit"),
    ("chemdoc_studio.menu_supplier_sds", ["supplier_sds"], "any"),
    ("chemdoc_studio.menu_supplier_sds_import", ["supplier_sds"], "edit"),
]

REPORT_RULES = [
    ("chemdoc_studio.action_report_msds", "msds"),
    ("chemdoc_studio.action_report_coa", "coa"),
    ("chemdoc_studio.action_report_tds", "tds"),
    ("chemdoc_studio.action_report_ghs_label", "ghs_label"),
    ("chemdoc_studio.action_report_ghs_label_scene", "ghs_label"),
]


class ChemdocAccessRole(models.Model):
    _name = "chemdoc.access.role"
    _description = "ChemDoc 权限角色"
    _order = "name, id"

    name = fields.Char("角色名称", required=True)
    group_id = fields.Many2one(
        "res.groups", "权限组", required=True, ondelete="cascade",
        readonly=True, copy=False)
    user_ids = fields.Many2many(
        "res.users", string="用户",
        compute="_compute_user_ids", inverse="_inverse_user_ids")
    is_system = fields.Boolean("系统默认角色", default=False, copy=False)
    access_formula = fields.Selection(
        ACCESS_SELECTION, string="配方表", default=ACCESS_NONE,
        required=True)
    access_bom = fields.Selection(
        ACCESS_SELECTION, string="材料清单", default=ACCESS_NONE,
        required=True)
    access_msds = fields.Selection(
        ACCESS_SELECTION, string="MSDS", default=ACCESS_NONE,
        required=True)
    access_raw_material = fields.Selection(
        ACCESS_SELECTION, string="原材料资料", default=ACCESS_NONE,
        required=True)
    access_coa = fields.Selection(
        ACCESS_SELECTION, string="COA", default=ACCESS_NONE,
        required=True)
    access_tds = fields.Selection(
        ACCESS_SELECTION, string="TDS", default=ACCESS_NONE,
        required=True)
    access_ghs_label = fields.Selection(
        ACCESS_SELECTION, string="GHS 标签", default=ACCESS_NONE,
        required=True)
    access_supplier_sds = fields.Selection(
        ACCESS_SELECTION, string="供应商 SDS", default=ACCESS_NONE,
        required=True)
    access_delivery = fields.Selection(
        ACCESS_SELECTION, string="交付包", default=ACCESS_NONE,
        required=True)
    product_category_ids = fields.Many2many(
        "product.category", string="可见产品类别",
        help="留空表示可见全部产品类别；设置后该角色只能查看所选类别及其子类别下的产品。"
             "多个角色并存时取并集；管理员角色留空即可查看全部。")

    @api.depends("group_id.user_ids")
    def _compute_user_ids(self):
        for role in self:
            role.user_ids = role.group_id.user_ids

    def _inverse_user_ids(self):
        for role in self:
            role.group_id.sudo().write({
                "user_ids": [(6, 0, role.user_ids.ids)]})
        self._sync_all()

    def _effective_levels(self):
        levels = {}
        for doc_type, field_name in DOC_FIELDS.items():
            level = getattr(self, field_name) or ACCESS_NONE
            # The delivery package is itself a download; read-only without
            # download has no useful access to it.
            if doc_type == "delivery" and level == ACCESS_READ_NO_DOWNLOAD:
                level = ACCESS_NONE
            levels[doc_type] = level
        return levels

    def _sync_all(self):
        env = self.sudo().env
        admin_group = env.ref("chemdoc_studio.group_msds_admin")
        marker_user = env.ref("chemdoc_studio.group_chemdoc_user")
        marker_editor = env.ref("chemdoc_studio.group_chemdoc_editor")
        marker_downloader = env.ref("chemdoc_studio.group_chemdoc_downloader")
        base_user = env.ref("base.group_user")
        roles = env["chemdoc.access.role"].sudo().search([])

        # Remove previously generated ACL rows; static admin rows stay.
        old_rows = env["ir.access"].sudo().search([
            ("name", "=like", "ChemDoc Role: %")])
        if old_rows:
            old_rows.unlink()

        per_type = {dt: set() for dt, _label in DOC_TYPES}
        any_groups = set()
        for role in roles:
            group = role.group_id.sudo()
            levels = role._effective_levels()
            implied = {base_user.id, marker_user.id}
            if any(v == ACCESS_EDIT_DOWNLOAD for v in levels.values()):
                implied.add(marker_editor.id)
            if any(v in (ACCESS_READ_DOWNLOAD, ACCESS_EDIT_DOWNLOAD)
                   for v in levels.values()):
                implied.add(marker_downloader.id)
            for doc_type, markers in DOC_MARKER_RULES.items():
                level = levels.get(doc_type, ACCESS_NONE)
                m_user, m_editor, m_downloader = markers
                if m_user and level != ACCESS_NONE:
                    implied.add(env.ref("chemdoc_studio." + m_user).id)
                if m_editor and level == ACCESS_EDIT_DOWNLOAD:
                    implied.add(env.ref("chemdoc_studio." + m_editor).id)
                if m_downloader and level in (
                        ACCESS_READ_DOWNLOAD, ACCESS_EDIT_DOWNLOAD):
                    implied.add(env.ref("chemdoc_studio." + m_downloader).id)
            group.write({"implied_ids": [(6, 0, sorted(implied))]})
            for doc_type, level in levels.items():
                if level == ACCESS_NONE:
                    continue
                per_type[doc_type].add(group.id)
                any_groups.add(group.id)
                kind = ("edit" if level == ACCESS_EDIT_DOWNLOAD
                        else "read")
                for model_name, operation, domain in MODEL_RULES[doc_type][kind]:
                    model = env["ir.model"].sudo()._get(model_name)
                    if not model:
                        continue
                    env["ir.access"].sudo().create({
                        "name": "ChemDoc Role: %s [%s/%s]"
                                % (group.id, doc_type, model_name),
                        "model_id": model.id,
                        "group_id": group.id,
                        "operation": operation,
                        "domain": domain or False,
                    })

        # Root menu: visible when the role has any access at all.
        root = env.ref("chemdoc_studio.menu_chemdoc_root").sudo()
        root.write({"group_ids": [(6, 0, [admin_group.id] + sorted(any_groups))]})

        for xmlid, doc_types, predicate in MENU_RULES:
            menu = env.ref(xmlid).sudo()
            ids = set()
            for role in roles:
                levels = role._effective_levels()
                matched = False
                for doc_type in doc_types:
                    level = levels.get(doc_type, ACCESS_NONE)
                    if predicate == "any" and level != ACCESS_NONE:
                        matched = True
                    elif predicate == "edit" and level == ACCESS_EDIT_DOWNLOAD:
                        matched = True
                    elif predicate == "download" and level in (
                            ACCESS_READ_DOWNLOAD, ACCESS_EDIT_DOWNLOAD):
                        matched = True
                if matched:
                    ids.add(role.group_id.id)
            menu.write({"group_ids": [(6, 0, [admin_group.id] + sorted(ids))]})

        for xmlid, doc_type in REPORT_RULES:
            report = env.ref(xmlid).sudo()
            ids = [admin_group.id]
            for role in roles:
                level = role._effective_levels().get(doc_type, ACCESS_NONE)
                if level in (ACCESS_READ_DOWNLOAD, ACCESS_EDIT_DOWNLOAD):
                    ids.append(role.group_id.id)
            report.write({"group_ids": [(6, 0, sorted(set(ids)))]})

        self._sync_category_restrictions(roles, env)

    def _sync_category_restrictions(self, roles, env):
        """Apply product-category visibility as global read restrictions.

        Odoo 20 permissions (group accesses) are OR-ed; a group-scoped
        permission cannot narrow standard product permissions.  Use a
        conditional global restriction that is TRUE for unrestricted users
        and filters `categ_id` only for users belonging to restricted
        ChemDoc roles.
        """
        Access = env["ir.access"].sudo()
        Access.search([
            ("name", "=like", "ChemDoc Category Visibility: %"),
        ]).unlink()

        user_roles = {}
        for role in roles:
            group = role.group_id.sudo()
            for user in group.user_ids:
                user_roles.setdefault(user.id, []).append(role)
        restricted = {}
        for uid, user_roles_list in user_roles.items():
            # Any role with a blank category list means "all categories".
            if any(not role.product_category_ids for role in user_roles_list):
                continue
            ids = set()
            for role in user_roles_list:
                ids.update(role.product_category_ids.ids)
            if ids:
                restricted[uid] = tuple(sorted(ids))
        if not restricted:
            return
        by_allowed = {}
        for uid, allowed_ids in restricted.items():
            by_allowed.setdefault(allowed_ids, []).append(uid)

        model_templates = [
            ("product.template", "[('categ_id', 'child_of', %r)]"),
            ("product.product", "[('categ_id', 'child_of', %r)]"),
            ("mrp.bom.line", "[('product_id.categ_id', 'child_of', %r)]"),
        ]
        for model_name, template in model_templates:
            model = env["ir.model"].sudo()._get(model_name)
            if not model:
                continue
            for allowed_ids, uids in by_allowed.items():
                domain_expr = (
                    "[(1, '=', 1)] if user.id not in %r else %s"
                    % (sorted(uids), template % (list(allowed_ids),))
                )
                Access.create({
                    "name": "ChemDoc Category Visibility: %s [%s]"
                            % (model_name, ",".join(str(x) for x in sorted(uids))),
                    "model_id": model.id,
                    "group_id": False,
                    "operation": "crud",
                    "domain": domain_expr,
                })

    @api.model
    def action_ensure_default_roles(self):
        return self._ensure_default_roles()

    @api.model
    def _ensure_default_roles(self):
        """Create default role records for the built-in Technician/Sales
        groups (idempotent), then synchronise ACLs/menus/reports."""
        Role = self.sudo().env["chemdoc.access.role"].sudo()
        # Clean legacy static ACL rows for technician/sales from <= 20.0.0.8.0;
        # admin rows keep their static full access.
        legacy = self.env["ir.model.data"].sudo().search([
            ("module", "=", "chemdoc_studio"),
            ("model", "=", "ir.access"),
        ])
        for xid in legacy:
            if xid.name.endswith("_admin"):
                continue
            access = self.env["ir.access"].sudo().browse(xid.res_id)
            if access.exists():
                access.unlink()
            xid.unlink()
        tech_group = self.env.ref("chemdoc_studio.group_msds_technician")
        sales_group = self.env.ref("chemdoc_studio.group_msds_sales")
        edit_all = {
            "access_formula": ACCESS_EDIT_DOWNLOAD,
            "access_bom": ACCESS_EDIT_DOWNLOAD,
            "access_msds": ACCESS_EDIT_DOWNLOAD,
            "access_raw_material": ACCESS_EDIT_DOWNLOAD,
            "access_coa": ACCESS_EDIT_DOWNLOAD,
            "access_tds": ACCESS_EDIT_DOWNLOAD,
            "access_ghs_label": ACCESS_EDIT_DOWNLOAD,
            "access_supplier_sds": ACCESS_EDIT_DOWNLOAD,
            "access_delivery": ACCESS_EDIT_DOWNLOAD,
        }
        if not Role.search([("group_id", "=", tech_group.id)]):
            Role.create(dict(
                name="ChemDoc 技术员", group_id=tech_group.id,
                is_system=True, **edit_all))
        if not Role.search([("group_id", "=", sales_group.id)]):
            Role.create({
                "name": "ChemDoc 销售（只读）",
                "group_id": sales_group.id,
                "is_system": True,
                "access_formula": ACCESS_READ_DOWNLOAD,
                "access_bom": ACCESS_READ_DOWNLOAD,
                "access_msds": ACCESS_READ_DOWNLOAD,
                "access_raw_material": ACCESS_READ_DOWNLOAD,
                "access_coa": ACCESS_READ_DOWNLOAD,
                "access_tds": ACCESS_READ_DOWNLOAD,
                "access_ghs_label": ACCESS_READ_DOWNLOAD,
                "access_supplier_sds": ACCESS_NONE,
                "access_delivery": ACCESS_READ_DOWNLOAD,
            })
        Role._sync_all()

    @api.model_create_multi
    def create(self, vals_list):
        Group = self.env["res.groups"].sudo()
        privilege = self.env.ref("chemdoc_studio.res_groups_privilege_chemdoc")
        for vals in vals_list:
            if not vals.get("group_id"):
                name = vals.get("name") or "ChemDoc 角色"
                group = Group.create({
                    "name": name,
                    "privilege_id": privilege.id,
                })
                vals["group_id"] = group.id
        roles = super().create(vals_list)
        roles._sync_all()
        return roles

    def write(self, vals):
        if "name" in vals:
            for role in self:
                role.group_id.sudo().write({"name": vals["name"]})
        res = super().write(vals)
        if set(vals) & ({"name", "group_id", "product_category_ids"}
                        | set(DOC_FIELDS.values())):
            self._sync_all()
        return res

    def unlink(self):
        if any(self.mapped("is_system")):
            raise UserError("系统默认角色不能删除，可以修改其文档权限。")
        groups = self.mapped("group_id").sudo()
        res = super().unlink()
        self._sync_all()
        groups.unlink()
        return res
