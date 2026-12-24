from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    # Retire the obsolete cross-product formula menu; model/list remains for
    # technical queries and product form formula table.
    menu = env.ref("chemdoc_studio.menu_msds_formula_line", raise_if_not_found=False)
    if menu:
        menu.sudo().unlink()
    env["chemdoc.access.role"].sudo()._sync_all()
    # Existing JSONB zh_CN translations for renamed menus remain from the
    # old source terms; enforce the new Chinese labels on both languages.
    names = {
        "menu_chemdoc_products": "产品与配方",
        "menu_product_detail": "产品目录",
        "menu_formula_version": "配方版本",
        "menu_formula_import": "导入配方 Excel/CSV",
        "menu_chemdoc_material_list": "BOM 材料清单（生产）",
        "menu_msds_management": "MSDS 管理",
        "menu_msds_document": "MSDS 文档",
        "menu_msds_review_center": "MSDS 审核/签核",
        "menu_msds_retrieval_wizard": "新建 MSDS（自动检索）",
        "menu_msds_legacy_import": "导入历史 MSDS",
        "menu_tds_management": "TDS 管理",
        "menu_tds_document": "TDS 文档",
        "menu_tds_import": "导入历史 TDS",
        "menu_ghs_labels": "GHS 标签",
        "menu_ghs_label_template": "GHS 标签模板",
        "menu_ghs_label_designer": "GHS 标签设计器",
        "menu_ghs_label_batch": "GHS 批量生成标签",
        "menu_ghs_label_library": "GHS 标签库",
        "menu_ghs_label_print_log": "GHS 标签打印记录",
        "menu_coa_delivery": "COA 与交付",
        "menu_coa_document": "COA 检验报告",
        "menu_delivery_package": "交付包",
        "menu_chemdoc_raw_docs": "原材料",
        "menu_supplier_sds": "供应商 SDS",
        "menu_supplier_sds_import": "导入供应商 SDS",
        "menu_chemdoc_base_data": "基础数据",
        "menu_chemical_substance": "化学物质",
        "menu_chemical_oel": "职业接触限值（OEL）",
        "menu_chemical_exposure": "DNEL / PNEC",
        "menu_chemical_transport": "运输条目",
        "menu_chemdoc_system": "系统管理",
        "menu_chemdoc_access_role": "权限设置",
    }
    for xmlid, label in names.items():
        m = env.ref("chemdoc_studio." + xmlid, raise_if_not_found=False)
        if m:
            m.sudo().write({"name": label})
            m.sudo().with_context(lang="zh_CN").write({"name": label})
