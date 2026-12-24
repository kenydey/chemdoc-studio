# -*- coding: utf-8 -*-
"""Build the 16 MSDS sections (GB/T 16483) from formula + classification.

Pure function, Odoo-free. Inputs are plain dicts so the ORM layer only
converts records. Data honesty rules:
- fields with no source data render as 无数据/待确认, never invented;
- generic handling/first-aid wording is standard advisory text and is
  labelled as such in section 16;
- batch 2.5 auto-retrieval (services.enrichment) fills sections
  8/11/12/14 from bundled datasets; gaps stay 待确认 + pending items.
"""
import re

from . import hp_statements, msds_i18n, section3

SECTION_TITLES = [
    "化学品及企业标识", "危险性概述", "成分/组成信息", "急救措施",
    "消防措施", "泄漏应急处理", "操作处置与储存", "接触控制和个体防护",
    "理化特性", "稳定性和反应性", "毒理学信息", "生态学信息",
    "废弃处置", "运输信息", "法规信息", "其他信息",
]

NO_DATA = "无数据"
PENDING = "待确认"


def _rows(*pairs):
    return [[k, v if v not in (None, "") else NO_DATA] for k, v in pairs]


def _group_p_lines(lines):
    """Group P statements into prevention / response / storage / disposal."""
    groups = [["预防措施", []], ["事故响应", []], ["安全储存", []], ["废弃处置", []]]
    for line in lines or []:
        text = str(line or "").strip()
        if not text:
            continue
        m = re.match(r"P(\d)", text)
        digit = m.group(1) if m else "2"
        if digit in ("1", "2"):
            idx = 0
        elif digit == "3":
            idx = 1
        elif digit == "4":
            idx = 2
        elif digit == "5":
            idx = 3
        else:
            idx = 0
        groups[idx][1].append(text)
    parts = []
    for title, entries in groups:
        if entries:
            parts.append(title + "\n" + "\n".join(entries))
    return "\n".join(parts)


def build_sections(product, components, assessment, lang="zh_CN"):
    """Return [{'number': 1, 'title': ..., 'rows': [[k, v], ...]}, ...].

    product: {name, cas_number, company_name, company_address,
              company_phone, emergency_phone, recommended_use}
    components: [{name_zh, name_en, cas, percent, function}]
    assessment: MixtureAssessment.to_dict() from services.classification
    """
    label = (assessment or {}).get("label") or {}
    hazards = (assessment or {}).get("hazards") or []
    warnings = list((assessment or {}).get("warnings") or [])
    unresolved = list((assessment or {}).get("unresolved") or [])
    props = (assessment or {}).get("physical_properties") or {}
    h_lines = hp_statements.expand_codes(label.get("h_codes"))
    p_lines = hp_statements.expand_codes(label.get("p_codes"))
    classified = bool(label.get("classifications"))

    sections = []

    sections.append(_rows(
        ("产品名称", product.get("name")),
        ("CAS 号", product.get("cas_number") or "混合物，无单一 CAS 号"),
        ("推荐用途", product.get("recommended_use")),
        ("企业名称", product.get("company_name")),
        ("企业地址", product.get("company_address")),
        ("联系电话", product.get("company_phone")),
        ("电子邮件", product.get("company_email")),
        ("应急咨询电话", product.get("emergency_phone") or PENDING),
    ))

    class_texts = [str(x).strip() for x in (label.get("classification_texts") or [])
                   if str(x or "").strip()]
    class_list = [str(x).strip() for x in (label.get("classifications") or [])
                  if str(x or "").strip()]
    signal_word = label.get("signal_word") or "无"
    if class_texts:
        class_value = "；".join(class_texts)
        overview = ("本产品/混合物根据 GHS 分类包含：%s。"
                    "请参照危险性说明与防范说明采取相应措施。"
                    % "，".join(class_texts))
        label_elements = ("信号词：%s\nGHS 危险性类别：%s"
                          % (signal_word, "，".join(class_texts)))
    elif unresolved:
        class_value = PENDING
        overview = "当前数据不足以完成混合物危险性分类，请补充成分分类、浓度及混合物试验数据。"
        label_elements = "信号词：%s" % signal_word
    else:
        class_value = "未分类（依据现有成分数据）"
        overview = "根据现有资料编制的危险性概述。请结合成分与使用条件评估风险。"
        label_elements = "信号词：%s" % signal_word
    p_lines = hp_statements.expand_codes(label.get("p_codes"))
    p_text = _group_p_lines(p_lines) or "无"
    sections.append(_rows(
        ("紧急情况概述", overview),
        ("GHS 危险性类别", class_value),
        ("信号词", signal_word),
        ("标签要素", label_elements),
        ("象形图", "、".join(label.get("pictograms") or []) or "无"),
        ("危险性说明", "\n".join(h_lines) or "无"),
        ("防范说明", p_text),
        ("其他危害", PENDING if unresolved else NO_DATA),
    ))

    comp_rows = [["成分名称", "CAS 号", "含量 %", "功能"]]
    for comp in components or []:
        comp_rows.append([
            comp.get("name_zh") or comp.get("name_en") or PENDING,
            comp.get("cas") or PENDING,
            ("%.4g" % comp["percent"]) if comp.get("percent") is not None
            else PENDING,
            comp.get("function") or "",
        ])
    sections.append(comp_rows)

    sections.append(_rows(
        ("吸入", "将患者转移到空气新鲜处，保持呼吸道通畅；如呼吸困难，给予吸氧并就医。"),
        ("皮肤接触", "脱去污染衣物，用大量流动清水冲洗；如有刺激或灼伤，就医。"),
        ("眼睛接触", "用流动清水或生理盐水冲洗至少 15 分钟，就医。"),
        ("食入", "饮足量温水催吐（腐蚀性物质禁止催吐），就医。"),
        ("最重要的症状和健康影响",
         "\n".join(h_lines) if h_lines else NO_DATA),
        ("对保护施救者的忠告", "施救时须佩戴适当防护装备，避免直接接触。受污染衣物须彻底清洗后再用。"),
        ("对医生的特别提示", "对症支持治疗。如有特异性解毒剂，请遵医嘱使用。"),
    ))

    sections.append(_rows(
        ("灭火剂", "根据周围火情选择灭火剂；易燃液体可用泡沫、干粉、二氧化碳灭火。"
         if any("Flam" in c for c in label.get("classifications") or [])
         else "根据周围火情选择灭火剂。"),
        ("特别危险性", "\n".join(h_lines) if h_lines else NO_DATA),
        ("灭火注意事项及防护措施",
         "消防人员须佩戴防毒面具和全身消防服，在上风向灭火；喷水冷却容器。"),
    ))

    sections.append(_rows(
        ("作业人员防护措施", "疏散无关人员，佩戴个人防护装备，避免吸入蒸气/粉尘。"),
        ("环境保护措施", "防止泄漏物进入下水道、地表水和地下水。"),
        ("泄漏化学品的收容、清除方法",
         "小量泄漏用砂土或其他不燃材料吸附；大量泄漏构筑围堤，用泵转移至专用容器。"),
    ))

    sections.append(_rows(
        ("操作注意事项", "密闭操作，加强通风；操作人员佩戴防护用品；远离火种、热源。"),
        ("储存注意事项", "储存于阴凉、通风库房，远离火种、热源，与不相容物质分开存放。"),
    ))

    oel_rows = (assessment or {}).get("oel_rows") or []
    exposure_rows = (assessment or {}).get("exposure_rows") or []
    oel_table_rows = (assessment or {}).get("oel_table_rows") or []
    exposure_table_rows = (assessment or {}).get("exposure_table_rows") or []
    oel_text = "\n".join(
        r.get("text") or "；".join(str(v) for v in r.values())
        for r in oel_rows if isinstance(r, dict))
    exposure_text = "\n".join(
        r.get("text") or "；".join(str(v) for v in r.values())
        for r in exposure_rows if isinstance(r, dict))
    section8_rows = _rows(
        ("职业接触限值",
         oel_text or PENDING + "（随包 OEL 数据集无记录，见待确认项）"),
        ("DNEL/PNEC",
         exposure_text or PENDING + "（随包 DNEL/PNEC 数据集无记录，见待确认项）"),
        ("工程控制", "生产过程密闭，加强通风；提供安全淋浴和洗眼设备。"),
        ("生物限值", "无数据"),
        ("监测方法", "不适用"),
        ("呼吸系统防护", "可能接触蒸气/粉尘时佩戴过滤式防毒面具。"),
        ("眼睛防护", "佩戴化学安全防护眼镜。"),
        ("手防护", "佩戴耐化学品手套。"),
        ("身体防护", "穿防化工作服，佩戴防护手套。"),
        ("特殊条件下的特殊防护措施",
         "高浓度或密闭空间作业须使用自给式呼吸器。"),
    )
    sections.append(section8_rows)

    sections.append(_rows(
        ("外观与性状", props.get("appearance")),
        ("气味", props.get("odor")),
        ("pH 值", props.get("ph")),
        ("熔点/凝固点", props.get("melting_point_c")),
        ("沸点", props.get("boiling_point_c")),
        ("闪点", props.get("flash_point_c")),
        ("相对密度", props.get("relative_density")),
        ("溶解性", props.get("solubility")),
    ))

    sections.append(_rows(
        ("稳定性", "正常储存条件下稳定。"),
        ("危险反应", NO_DATA),
        ("应避免的条件", "避免接触火种、热源及不相容物质。"),
        ("禁配物", NO_DATA),
        ("危险的分解产物", NO_DATA),
    ))

    acute = (assessment or {}).get("acute_toxicity") or {}
    sections.append(_rows(
        ("急性毒性",
         "\n".join("%s：%s" % (k, v) for k, v in acute.items() if v)
         or PENDING),
        ("皮肤刺激或腐蚀",
         "；".join(h["hazard_class"] for h in hazards
                   if "Skin" in (h.get("hazard_class") or "")) or NO_DATA),
        ("眼睛刺激或腐蚀",
         "；".join(h["hazard_class"] for h in hazards
                   if "Eye" in (h.get("hazard_class") or "")) or NO_DATA),
        ("致癌性",
         "；".join(h["hazard_class"] for h in hazards
                   if "Carc" in (h.get("hazard_class") or "")) or NO_DATA),
    ))

    eco = (assessment or {}).get("ecotoxicity") or {}
    sections.append(_rows(
        ("生态毒性",
         "\n".join("%s：%s" % (k, v) for k, v in eco.items() if v)
         or PENDING),
        ("持久性和降解性", NO_DATA),
        ("潜在的生物累积性", NO_DATA),
        ("土壤中的迁移性", NO_DATA),
    ))

    sections.append(_rows(
        ("废弃处置方法",
         "按照地方/区域/国家/国际规章处置内装物/容器；废弃物交有资质单位处理。"),
        ("废弃注意事项", "处置前参阅国家和地方有关法规。"),
    ))

    transport = (assessment or {}).get("transport") or {}
    sections.append(_rows(
        ("联合国危险货物编号（UN 号）", transport.get("un_number") or PENDING),
        ("联合国运输名称", transport.get("shipping_name") or PENDING),
        ("运输危险性类别", transport.get("hazard_class") or PENDING),
        ("包装类别", transport.get("packing_group") or PENDING),
        ("海洋污染物", transport.get("marine_pollutant") or PENDING),
        ("运输注意事项",
         transport.get("notes") or
         PENDING + "（见待确认项）"),
    ))

    sections.append(_rows(
        ("法规信息",
         "GB/T 16483 化学品安全技术说明书 内容和项目顺序；"
         "GB 30000 化学品分类和标签规范；GB 15258 化学品安全标签编写规定。"),
    ))

    other = [
        ("分类依据",
         "GB 30000 混合物分类引擎（规则版本 %s），成分数据见第 3 部分。"
         % ((assessment or {}).get("rules_version") or PENDING)),
        ("数据缺口/待确认项",
         "\n".join(unresolved + warnings) or "无"),
        ("免责声明",
         "本说明书由 ChemDoc Studio 依据配方与成分数据自动生成，"
         "经人工审核发布；急救/消防/泄漏等通用建议性文字应结合现场"
         "实际情况。使用者应核实其适用性。"),
    ]
    sections.append(_rows(*other))

    built = []
    for i, rows in enumerate(sections):
        number = i + 1
        section = {"number": number, "title": SECTION_TITLES[i], "rows": rows}
        if number == 3:
            section["blocks"] = [section3.build_composition_block(components)]
        elif number == 8:
            other_rows = [r for r in section8_rows
                          if r[0] not in ("职业接触限值", "DNEL/PNEC")]
            section["blocks"] = [
                {"type": "oel", "rows": oel_table_rows},
                {"type": "exposure", "rows": exposure_table_rows},
                {"type": "rows", "rows": other_rows},
            ]
        else:
            section["blocks"] = [{"type": "rows", "rows": rows}]
        if number == 2:
            section["pictograms"] = list(label.get("pictograms") or [])
        built.append(section)
    if lang == "en_US":
        return msds_i18n.translate_sections(built, components, assessment)
    return built
