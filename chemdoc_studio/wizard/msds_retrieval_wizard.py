# -*- coding: utf-8 -*-
"""MSDS-Generator style auto-retrieval preview wizard.

Workflow:
1. choose product / language / retrieval options + optional measured overrides
2. "刷新检索预览" runs the same preparation pipeline as generation without
   creating any record, and shows structured OEL / DNEL / physical / transport
   / pending preview
3. review and "确认生成 MSDS" creates a draft msds.document with audit fields
   (retrieval options, summary, reviewer and review time); then the normal
   review -> publish workflow applies.
"""
import json

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..services import measured_data


class MsdsRetrievalWizard(models.TransientModel):
    _name = "msds.retrieval.wizard"
    _description = "自动检索并生成 MSDS"

    product_id = fields.Many2one(
        "product.template", string="产品", required=True,
        domain="[('formula_line_ids', '!=', False)]")
    lang = fields.Selection(
        [("zh_CN", "中文"), ("en_US", "English")],
        string="语言", default="zh_CN", required=True)
    show_all_components = fields.Boolean(
        "显示全部成分", default=False,
        help="关闭：第 3 部分只显示危险组分；开启：显示全部成分。")

    use_cache = fields.Boolean(
        "使用检索缓存", default=True,
        help="优先使用原料已有的 GHS 缓存与检索缓存；取消勾选会尝试重新调用外部数据源。")
    use_external_sources = fields.Boolean(
        "使用外部数据源", default=True,
        help="成分缺少 GHS 数据或刷新缓存时，按系统设置调用 PubChem / EPA CTX / ECHA / chemicals 外部数据源。")
    oel_source_mode = fields.Selection(
        [("all", "全部来源（中国标准优先）"),
         ("cn", "仅中国标准（GBZ / GB）"),
         ("foreign", "仅国外标准"),
         ("custom", "自定义来源（包含匹配）")],
        string="OEL 来源筛选", default="all", required=True)
    oel_custom_sources = fields.Char(
        "自定义 OEL 来源", help="用逗号分隔，匹配来源或地区，例如：EH40, NIOSH")
    transport_mode = fields.Selection(
        [("all", "全部运输方式"), ("road", "公路（ADR）"),
         ("sea", "海运（IMDG）"),
         ("rail", "铁路（JTT617 / GB 12268）"),
         ("air", "航空（IATA）")],
        string="运输方式", default="all", required=True)

    # Optional measured-data overrides, used for this generation only.
    measured_appearance = fields.Char("外观")
    measured_odor = fields.Char("气味")
    measured_ph = fields.Float("pH")
    measured_flash_point_c = fields.Float("闪点 (℃)")
    measured_boiling_point_c = fields.Float("沸点 (℃)")
    measured_relative_density = fields.Float("相对密度")
    measured_solubility = fields.Char("溶解性")
    measured_physical_state = fields.Selection(
        [("liquid", "液体"), ("solid", "固体"), ("gas", "气体")],
        string="物理状态")
    measured_mixture_skin_corr = fields.Selection(
        [("1A", "类别 1A"), ("1B", "类别 1B"), ("1C", "类别 1C")],
        string="混合物皮肤腐蚀试验")
    measured_mixture_skin_irrit = fields.Selection(
        [("2", "类别 2")], string="混合物皮肤刺激试验")
    measured_mixture_eye_dam = fields.Selection(
        [("1", "类别 1")], string="混合物严重眼损伤试验")
    measured_mixture_eye_irrit = fields.Selection(
        [("2", "类别 2")], string="混合物眼刺激试验")
    measured_mixture_ld50_oral = fields.Float("混合物经口 LD50 (mg/kg)")
    measured_mixture_ld50_dermal = fields.Float("混合物经皮 LD50 (mg/kg)")
    measured_mixture_lc50_inhalation = fields.Float("混合物吸入 LC50 (mg/L)")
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
        [("1", "类别 1"), ("2", "类别 2")], string="混合物易燃固体试验")
    measured_self_heating_category = fields.Selection(
        [("1", "类别 1"), ("2", "类别 2")], string="混合物自热试验")
    measured_water_reactive_category = fields.Selection(
        [("1", "类别 1"), ("2", "类别 2"), ("3", "类别 3")],
        string="混合物遇水反应试验")

    preview_done = fields.Boolean("已预览", readonly=True, copy=False)
    preview_summary = fields.Text("检索摘要", readonly=True, copy=False)
    preview_oel = fields.Text("OEL 预览", readonly=True, copy=False)
    preview_exposure = fields.Text("DNEL/PNEC 预览", readonly=True, copy=False)
    preview_physical = fields.Text("理化特性预览", readonly=True, copy=False)
    preview_transport = fields.Text("运输信息预览", readonly=True, copy=False)
    preview_pending = fields.Text("待确认/数据缺口", readonly=True, copy=False)
    preview_classification = fields.Text("GHS 分类预览", readonly=True, copy=False)

    @api.onchange("product_id")
    def _onchange_product_id(self):
        product = self.product_id
        if product:
            self.measured_appearance = product.measured_appearance or ""
            self.measured_odor = product.measured_odor or ""
            self.measured_ph = product.measured_ph or 0.0
            self.measured_flash_point_c = product.measured_flash_point_c or 0.0
            self.measured_boiling_point_c = product.measured_boiling_point_c or 0.0
            self.measured_relative_density = product.measured_relative_density or 0.0
            self.measured_solubility = product.measured_solubility or ""
            self.measured_physical_state = product.measured_physical_state or False
            for name in (
                "measured_mixture_skin_corr", "measured_mixture_skin_irrit",
                "measured_mixture_eye_dam", "measured_mixture_eye_irrit",
                "measured_mixture_inhalation_form",
                "measured_oxidizing_category", "measured_oxidizing_form",
                "measured_flammable_solid_category",
                "measured_self_heating_category",
                "measured_water_reactive_category"):
                self[name] = product[name] or False
            for name in (
                "measured_mixture_ld50_oral", "measured_mixture_ld50_dermal",
                "measured_mixture_lc50_inhalation"):
                self[name] = product[name] or 0.0
            self.measured_corrosive_to_metals = (
                product.measured_corrosive_to_metals or False)
        self._clear_preview()

    @api.onchange("lang", "show_all_components", "use_cache",
                  "use_external_sources", "oel_source_mode",
                  "oel_custom_sources", "transport_mode",
                  "measured_appearance", "measured_odor", "measured_ph",
                  "measured_flash_point_c", "measured_boiling_point_c",
                  "measured_relative_density", "measured_solubility",
                  "measured_physical_state",
                  "measured_mixture_skin_corr", "measured_mixture_skin_irrit",
                  "measured_mixture_eye_dam", "measured_mixture_eye_irrit",
                  "measured_mixture_ld50_oral", "measured_mixture_ld50_dermal",
                  "measured_mixture_lc50_inhalation",
                  "measured_mixture_inhalation_form",
                  "measured_oxidizing_category", "measured_oxidizing_form",
                  "measured_corrosive_to_metals",
                  "measured_flammable_solid_category",
                  "measured_self_heating_category",
                  "measured_water_reactive_category")
    def _onchange_options(self):
        self._clear_preview()

    def _clear_preview(self):
        self.preview_done = False
        self.preview_summary = False
        self.preview_oel = False
        self.preview_exposure = False
        self.preview_physical = False
        self.preview_transport = False
        self.preview_pending = False
        self.preview_classification = False

    def _build_options(self, reviewed=False):
        self.ensure_one()
        overrides = {}
        for field_name in measured_data.FIELD_MAP:
            value = getattr(self, field_name, None)
            if isinstance(value, float):
                if value:
                    overrides[field_name] = value
            elif value not in (None, "", False):
                overrides[field_name] = value
        return {
            "use_cache": bool(self.use_cache),
            "use_external_sources": bool(self.use_external_sources),
            "oel_source_mode": self.oel_source_mode,
            "oel_custom_sources": (self.oel_custom_sources or "").strip(),
            "transport_mode": self.transport_mode,
            "show_all_components": bool(self.show_all_components),
            "measured_overrides": overrides,
            "reviewed": bool(reviewed),
        }

    def _reopen(self):
        return {
            "type": "ir.actions.act_window",
            "name": "自动检索并生成 MSDS",
            "res_model": "msds.retrieval.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_preview(self):
        self.ensure_one()
        if not self.product_id:
            raise UserError("请先选择产品。")
        self.product_id._chemdoc_check_technician()
        options = self._build_options(reviewed=False)
        data = self.env["msds.document"]._prepare_generation(
            self.product_id, lang=self.lang, options=options)
        sections = data["sections"]
        assessment = data["assessment_dict"]
        enriched = data["enriched"]
        comp_block = (sections[2].get("blocks") or [{}])[0]
        haz_count = len(comp_block.get("rows") or [])
        all_count = len(comp_block.get("all_rows") or [])
        oel_rows = enriched.get("oel_table_rows") or []
        exposure_rows = enriched.get("exposure_table_rows") or []
        summary = enriched.get("retrieval_summary") or {}
        transport = assessment.get("transport") or {}
        pending = data["pending"]
        lines = [
            "产品：%s" % self.product_id.name,
            "配方成分：%d 项（危险组分 %d 项，全部成分 %d 项）"
            % (all_count, haz_count, all_count),
            "OEL 表格行：%d 行；DNEL/PNEC 表格行：%d 行"
            % (summary.get("oel_row_count", len(oel_rows)),
               summary.get("exposure_row_count", len(exposure_rows))),
            "OEL 来源筛选：%s" % dict(self._fields["oel_source_mode"].selection).get(self.oel_source_mode, self.oel_source_mode),
            "运输方式：%s" % dict(self._fields["transport_mode"].selection).get(self.transport_mode, self.transport_mode),
            "使用缓存：%s；外部数据源：%s"
            % ("是" if self.use_cache else "否",
               "启用" if self.use_external_sources else "禁用"),
            "待确认/数据缺口：%d 项" % len(pending),
        ]
        sec2 = sections[1]["rows"] if len(sections) > 1 else []
        sec2_map = {r[0]: r[1] for r in sec2 if len(r) > 1}
        class_preview = "\n".join([
            "GHS 危险性类别：%s" % sec2_map.get("GHS 危险性类别", "无数据"),
            "信号词：%s" % sec2_map.get("信号词", "无"),
            "危险性说明：%s" % str(sec2_map.get("危险性说明", "无")).replace("\n", "；")[:600],
            "其他危害：%s" % sec2_map.get("其他危害", "无数据"),
            "成分危险判定：%s" % "；".join(
                "%s=%s" % (h.get("name_zh") or h.get("cas"),
                          "危险" if h.get("status") == "hazardous" else ("非危" if h.get("status") == "non_hazardous" else "未知"))
                for h in (assessment.get("ingredient_hazard_status") or [])),
        ])
        self.write({
            "preview_summary": "\n".join(lines),
            "preview_classification": class_preview,
            "preview_oel": self._format_rows(
                ["组分", "CAS", "限值", "类型", "备注"],
                [[r.get("component"), r.get("cas"), r.get("limit"),
                  r.get("type"), r.get("note")] for r in oel_rows]) or "无有效 OEL 记录",
            "preview_exposure": self._format_rows(
                ["组分", "CAS", "类型", "终点", "数值", "来源"],
                [[r.get("component"), r.get("cas"), r.get("kind"),
                  r.get("detail"), r.get("value"), r.get("source")]
                 for r in exposure_rows]) or "无 DNEL/PNEC 记录",
            "preview_physical": self._physical_preview(sections),
            "preview_transport": self._transport_preview(transport),
            "preview_pending": "\n".join(pending) or "无",
            "preview_done": True,
        })
        return self._reopen()

    @staticmethod
    def _format_rows(headers, rows):
        if not rows:
            return ""
        out = [" | ".join(headers)]
        for row in rows:
            out.append(" | ".join("" if c is None else str(c) for c in row))
        return "\n".join(out)

    def _physical_preview(self, sections):
        try:
            rows = sections[8]["rows"]
        except (IndexError, KeyError):
            return ""
        shown = []
        empty = 0
        for row in rows:
            if row[0] in ("职业接触限值", "DNEL/PNEC"):
                continue
            if row[1] in ("无数据", "待确认", "", None):
                empty += 1
            else:
                shown.append("%s：%s" % (row[0], row[1]))
        if shown:
            shown.append("（其余 %d 项无数据，可在上方补充实测值）" % empty)
            return "\n".join(shown)
        return "暂无实测理化数据（共 %d 项无数据）；可在上方补充或等待外部/实测数据。" % empty

    def _transport_preview(self, transport):
        if not transport:
            return "无运输数据"
        keys = [
            ("un_number", "UN号"), ("shipping_name", "运输名称"),
            ("hazard_class", "危险性分类"), ("packing_group", "包装类别"),
            ("marine_pollutant", "海洋污染物"), ("notes", "运输注意事项"),
        ]
        return "\n".join("%s：%s" % (label, transport[key])
                         for key, label in keys if transport.get(key)) or "无运输数据"

    def action_confirm_generate(self):
        self.ensure_one()
        if not self.preview_done:
            raise UserError("请先点击「刷新检索预览」，核对检索结果后再确认生成。")
        if not self.product_id:
            raise UserError("请先选择产品。")
        self.product_id._chemdoc_check_technician()
        options = self._build_options(reviewed=True)
        doc = self.env["msds.document"].generate_for_product(
            self.product_id, lang=self.lang, options=options)
        return {
            "type": "ir.actions.act_window",
            "name": "MSDS",
            "res_model": "msds.document",
            "res_id": doc.id,
            "view_mode": "form",
            "target": "current",
        }
