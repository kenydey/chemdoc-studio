# -*- coding: utf-8 -*-
"""Central ChemDoc document permission evaluation.

A ChemDoc role is an Odoo group configured in ChemDoc -> 权限设置.
Each role has one access level per document type:
  none              no access
  read_no_download  read-only, no download/print
  read_download     read-only, may download/print
  edit_download     create/edit + download/print
"""
from odoo.exceptions import UserError

ACCESS_NONE = "none"
ACCESS_READ_NO_DOWNLOAD = "read_no_download"
ACCESS_READ_DOWNLOAD = "read_download"
ACCESS_EDIT_DOWNLOAD = "edit_download"

ACCESS_SELECTION = [
    (ACCESS_NONE, "无访问"),
    (ACCESS_READ_NO_DOWNLOAD, "只读（不可下载）"),
    (ACCESS_READ_DOWNLOAD, "只读（可下载）"),
    (ACCESS_EDIT_DOWNLOAD, "可编辑（可下载）"),
]
ACCESS_RANK = {
    ACCESS_NONE: 0,
    ACCESS_READ_NO_DOWNLOAD: 1,
    ACCESS_READ_DOWNLOAD: 2,
    ACCESS_EDIT_DOWNLOAD: 3,
}

DOC_TYPES = [
    ("formula", "配方表"),
    ("bom", "材料清单"),
    ("msds", "MSDS"),
    ("raw_material", "原材料资料"),
    ("coa", "COA"),
    ("tds", "TDS"),
    ("ghs_label", "GHS 标签"),
    ("supplier_sds", "供应商 SDS"),
    ("delivery", "交付包"),
]
DOC_FIELDS = {
    "formula": "access_formula",
    "bom": "access_bom",
    "msds": "access_msds",
    "raw_material": "access_raw_material",
    "coa": "access_coa",
    "tds": "access_tds",
    "ghs_label": "access_ghs_label",
    "supplier_sds": "access_supplier_sds",
    "delivery": "access_delivery",
}
ADMIN_GROUP_XMLID = "chemdoc_studio.group_msds_admin"


def _is_admin(env, user):
    if user.id == 1:
        return True
    try:
        if user.has_group(ADMIN_GROUP_XMLID):
            return True
    except Exception:  # noqa: BLE001
        pass
    # Internal superuser operations (e.g. sudo cron) are allowed only when
    # evaluating the superuser itself, never when checking another user.
    return bool(env.su and env.user.id == user.id)


def user_access_level(env, doc_type, user=None):
    """Highest access level for ``doc_type`` granted by the user's roles."""
    user = user or env.user
    if doc_type not in DOC_FIELDS:
        return ACCESS_NONE
    if _is_admin(env, user):
        return ACCESS_EDIT_DOWNLOAD
    # all_group_ids includes groups implied through markers/admin groups.
    group_ids = set(user.all_group_ids.ids)
    best = ACCESS_NONE
    roles = env["chemdoc.access.role"].sudo().search([])
    field = DOC_FIELDS[doc_type]
    for role in roles:
        if role.group_id.id in group_ids:
            level = getattr(role, field) or ACCESS_NONE
            if ACCESS_RANK.get(level, 0) > ACCESS_RANK.get(best, 0):
                best = level
    return best


def user_can_access(env, doc_type, user=None):
    return user_access_level(env, doc_type, user) != ACCESS_NONE


def user_can_edit(env, doc_type, user=None):
    return user_access_level(env, doc_type, user) == ACCESS_EDIT_DOWNLOAD


def user_can_download(env, doc_type, user=None):
    return user_access_level(env, doc_type, user) in (
        ACCESS_READ_DOWNLOAD, ACCESS_EDIT_DOWNLOAD)


def check_edit(env, doc_type):
    if not user_can_edit(env, doc_type):
        raise UserError("当前账号角色没有编辑此文档的权限，请联系管理员在 ChemDoc 权限设置中调整。")


def check_download(env, doc_type):
    if not user_can_download(env, doc_type):
        raise UserError("当前账号角色没有下载或打印此文档的权限，请联系管理员在 ChemDoc 权限设置中调整。")
