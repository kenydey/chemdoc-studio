# -*- coding: utf-8 -*-
"""English rendering of the 16 MSDS sections (batch 3, plan sec. 7).

The Chinese builder (msds_sections) stays the single source of section
structure; this layer translates titles, row labels and the fixed
advisory texts, swaps H/P lines for the bundled English statements and
component names for English names where available. Dynamic data with
no English source (classification texts, retrieval rows, pending
items) is kept verbatim and marked, never silently machine-guessed.
"""
from . import hp_statements

SECTION_TITLES_EN = [
    "Identification", "Hazard Identification",
    "Composition / Information on Ingredients", "First-Aid Measures",
    "Fire-Fighting Measures", "Accidental Release Measures",
    "Handling and Storage", "Exposure Controls / Personal Protection",
    "Physical and Chemical Properties", "Stability and Reactivity",
    "Toxicological Information", "Ecological Information",
    "Disposal Considerations", "Transport Information",
    "Regulatory Information", "Other Information",
]

TEXT_EN = {
    "公司": "Company", "地址": "Address", "电话": "Telephone",
    "Email": "Email",
    "灭火方法和灭火剂": "Extinguishing Media and Agents",
    "特殊灭火方法": "Special Fire-Fighting Methods",
    "保护消防人员特殊的防护装备":
        "Special Protective Equipment for Fire-Fighters",
    "作业人员防护措施、防护装备和应急处置程序":
        "Personal Precautions, Protective Equipment and Emergency Procedures",
    "环境保护措施、泄露处置方法":
        "Environmental Precautions and Spill Clean-Up Methods",
    "防止发生次生危害的预防措施":
        "Preventive Measures against Secondary Hazards",
    "操作处置": "Handling", "储存": "Storage",
    "皮肤和身体防护": "Skin and Body Protection",
    "外观": "Appearance", "pH值": "pH",
    "沸点/初沸点": "Boiling Point / Initial Boiling Point",
    "蒸发速率": "Evaporation Rate",
    "易燃性(固体、液体、气体)": "Flammability (solid, gas, liquid)",
    "爆炸上限/下限": "Upper / Lower Explosive Limits",
    "蒸气压": "Vapour Pressure", "蒸气密度": "Vapour Density",
    "辛醇/水分配系数": "Octanol/Water Partition Coefficient",
    "自燃温度": "Auto-Ignition Temperature",
    "分解温度": "Decomposition Temperature",
    "黏度": "Viscosity", "颗粒特性": "Particle Characteristics",
    "危险反应性": "Hazardous Reactivity",
    "不相容的物质": "Incompatible Materials",
    "呼吸或皮肤过敏": "Respiratory or Skin Sensitisation",
    "生殖细胞突变性": "Germ Cell Mutagenicity",
    "生殖毒性": "Reproductive Toxicity",
    "特异性靶器官系统毒性一次接触": "STOT – Single Exposure",
    "特异性靶器官系统毒性反复接触": "STOT – Repeated Exposure",
    "吸入危害": "Aspiration Hazard",
    "生物累积性": "Bioaccumulation",
    "废弃处置前应参阅法规": "Consult Regulations before Disposal",
    "废弃物的性质": "Properties of Waste",
    "残余废弃物": "Residual Waste",
    "受污染的容器和包装": "Contaminated Containers and Packaging",
    "联合国危险货物编号(UN号)": "UN Number",
    "联合国危险性分类": "UN Hazard Classification",
    "包装标志": "Packaging Labels", "包装方法": "Packing Method",
    "海洋污染物(是/否)": "Marine Pollutant (Yes/No)",
    "IATA包装说明": "IATA Packing Instruction",
    "IMDG信息": "IMDG Information",
    "适用法规": "Applicable Regulations",
    "参考文献": "References",
    "编写和修订信息": "Revision Information",
    "缩略语和首字母缩写": "Abbreviations",
    "产品名称": "Product Name", "CAS 号": "CAS Number",
    "混合物，无单一 CAS 号": "Mixture; no single CAS number",
    "推荐用途": "Recommended Use", "企业名称": "Company Name",
    "企业地址": "Company Address", "联系电话": "Telephone",
    "应急咨询电话": "Emergency Telephone",
    "电子邮件": "Email",
    "紧急情况概述": "Emergency Overview",
    "标签要素": "Label Elements",
    "对医生的特别提示": "Special Advice for Doctors",
    "对症支持治疗。如有特异性解毒剂，请遵医嘱使用。":
        "Treat symptomatically. Use specific antidotes if available "
        "under medical advice.",
    "生物限值": "Biological Limit Values",
    "监测方法": "Monitoring Methods",
    "特殊条件下的特殊防护措施":
        "Special Protection under Special Conditions",
    "高浓度或密闭空间作业须使用自给式呼吸器。":
        "Use self-contained breathing apparatus for high concentrations "
        "or confined-space work.",
    "不适用": "Not applicable",
    "DNEL/PNEC": "DNEL / PNEC",
    "GHS 危险性类别": "GHS Hazard Classes", "信号词": "Signal Word",
    "象形图": "Pictograms", "危险性说明": "Hazard Statements",
    "防范说明": "Precautionary Statements", "其他危害": "Other Hazards",
    "未分类（依据现有成分数据）":
        "Not classified (based on available ingredient data)",
    "成分名称": "Ingredient", "含量 %": "Content %", "功能": "Function",
    "吸入": "Inhalation", "皮肤接触": "Skin Contact",
    "眼睛接触": "Eye Contact", "食入": "Ingestion",
    "最重要的症状和健康影响":
        "Most Important Symptoms and Health Effects",
    "对保护施救者的忠告": "Advice for First-Aiders",
    "将患者转移到空气新鲜处，保持呼吸道通畅；如呼吸困难，给予吸氧并就医。":
        "Move the person to fresh air and keep at rest in a position "
        "comfortable for breathing; if breathing is difficult, give "
        "oxygen and seek medical advice.",
    "脱去污染衣物，用大量流动清水冲洗；如有刺激或灼伤，就医。":
        "Remove contaminated clothing and rinse skin with plenty of "
        "running water; seek medical advice if irritation or burns occur.",
    "用流动清水或生理盐水冲洗至少 15 分钟，就医。":
        "Rinse cautiously with running water or saline for at least "
        "15 minutes; seek medical advice.",
    "饮足量温水催吐（腐蚀性物质禁止催吐），就医。":
        "Drink plenty of warm water and induce vomiting (never for "
        "corrosive substances); seek medical advice.",
    "施救者应佩戴适当的个人防护装备，避免直接接触。":
        "First-aiders should wear appropriate personal protective "
        "equipment and avoid direct contact.",
    "灭火剂": "Extinguishing Media", "特别危险性": "Specific Hazards",
    "灭火注意事项及防护措施": "Fire-Fighting Precautions",
    "根据周围火情选择灭火剂。":
        "Select extinguishing media suitable for the surrounding fire.",
    "根据周围火情选择灭火剂；易燃液体可用泡沫、干粉、二氧化碳灭火。":
        "Select extinguishing media suitable for the surrounding fire; "
        "for flammable liquids use foam, dry powder or carbon dioxide.",
    "消防人员须佩戴防毒面具和全身消防服，在上风向灭火；喷水冷却容器。":
        "Fire-fighters must wear breathing apparatus and full protective "
        "clothing, fight the fire upwind, and cool containers with water spray.",
    "作业人员防护措施": "Personal Precautions",
    "环境保护措施": "Environmental Precautions",
    "泄漏化学品的收容、清除方法": "Containment and Clean-Up",
    "疏散无关人员，佩戴个人防护装备，避免吸入蒸气/粉尘。":
        "Evacuate unnecessary personnel, wear personal protective "
        "equipment and avoid breathing vapours/dust.",
    "防止泄漏物进入下水道、地表水和地下水。":
        "Prevent spilled material from entering drains, surface water "
        "and groundwater.",
    "小量泄漏用砂土或其他不燃材料吸附；大量泄漏构筑围堤，用泵转移至专用容器。":
        "Small spills: absorb with sand or other non-combustible material. "
        "Large spills: build a dike and pump into dedicated containers.",
    "操作注意事项": "Handling Precautions",
    "储存注意事项": "Storage Precautions",
    "密闭操作，加强通风；操作人员佩戴防护用品；远离火种、热源。":
        "Keep containers tightly closed, ensure good ventilation, wear "
        "protective equipment and keep away from ignition sources and heat.",
    "储存于阴凉、通风库房，远离火种、热源，与不相容物质分开存放。":
        "Store in a cool, well-ventilated place, away from ignition "
        "sources and heat, separated from incompatible materials.",
    "职业接触限值": "Occupational Exposure Limits",
    "工程控制": "Engineering Controls",
    "呼吸系统防护": "Respiratory Protection",
    "眼睛防护": "Eye Protection", "身体防护": "Body Protection",
    "手防护": "Hand Protection",
    "生产过程密闭，加强通风；提供安全淋浴和洗眼设备。":
        "Enclosed process with good ventilation; provide safety shower "
        "and eyewash facilities.",
    "可能接触蒸气/粉尘时佩戴过滤式防毒面具。":
        "Wear a filtering respirator where vapours/dust may be present.",
    "佩戴化学安全防护眼镜。": "Wear chemical safety goggles.",
    "穿防化工作服，佩戴防护手套。":
        "Wear chemical-resistant clothing and protective gloves.",
    "佩戴耐化学品手套。": "Wear chemical-resistant gloves.",
    "外观与性状": "Appearance", "气味": "Odour", "pH 值": "pH",
    "熔点/凝固点": "Melting / Freezing Point", "沸点": "Boiling Point",
    "闪点": "Flash Point", "相对密度": "Relative Density",
    "溶解性": "Solubility",
    "稳定性": "Stability", "危险反应": "Hazardous Reactions",
    "应避免的条件": "Conditions to Avoid",
    "禁配物": "Incompatible Materials",
    "危险的分解产物": "Hazardous Decomposition Products",
    "正常储存条件下稳定。": "Stable under normal storage conditions.",
    "避免接触火种、热源及不相容物质。":
        "Avoid ignition sources, heat and incompatible materials.",
    "急性毒性": "Acute Toxicity",
    "皮肤刺激或腐蚀": "Skin Irritation / Corrosion",
    "眼睛刺激或腐蚀": "Eye Irritation / Corrosion",
    "致癌性": "Carcinogenicity",
    "生态毒性": "Ecotoxicity",
    "水生环境危害（急性加和）": "Aquatic Hazard (Acute Additivity)",
    "水生环境危害（慢性加和）": "Aquatic Hazard (Chronic Additivity)",
    "水生环境分类结果": "Aquatic Hazard Classification Result",
    "其他不良效应": "Other Adverse Effects",
    "特殊规定": "Special Provisions",
    "有限数量": "Limited Quantities",
    "例外数量": "Excepted Quantities",
    "特殊包装规定": "Special Packaging Provisions",
    "可移动罐柜规定": "Portable Tank Instructions",
    "可移动罐柜特殊规定": "Portable Tank Special Provisions",
    "JT/T 617 包装说明": "JT/T 617 Packing Instructions",
    "JT/T 617 危险性识别号": "JT/T 617 Hazard Identification Number",
    "JT/T 617 隧道限制": "JT/T 617 Tunnel Restriction",
    "运输注意事项": "Transport Precautions",
    "持久性和降解性": "Persistence and Degradability",
    "潜在的生物累积性": "Bioaccumulative Potential",
    "土壤中的迁移性": "Mobility in Soil",
    "废弃处置方法": "Disposal Methods",
    "废弃注意事项": "Disposal Precautions",
    "按照地方/区域/国家/国际规章处置内装物/容器；废弃物交有资质单位处理。":
        "Dispose of contents/container in accordance with local, regional, "
        "national and international regulations; hand waste to a "
        "licensed contractor.",
    "处置前参阅国家和地方有关法规。":
        "Consult national and local regulations before disposal.",
    "联合国危险货物编号（UN 号）": "UN Number",
    "联合国运输名称": "UN Proper Shipping Name",
    "运输危险性类别": "Transport Hazard Class",
    "包装类别": "Packing Group", "海洋污染物": "Marine Pollutant",
    "运输注意事项": "Transport Precautions",
    "法规信息": "Regulatory Information",
    "GB/T 16483 化学品安全技术说明书 内容和项目顺序；"
    "GB 30000 化学品分类和标签规范；GB 15258 化学品安全标签编写规定。":
        "GB/T 16483 (SDS content and order); GB 30000 (classification "
        "and labelling); GB 15258 (safety label preparation).",
    "分类依据": "Classification Basis",
    "数据缺口/待确认项": "Data Gaps / Pending Items",
    "免责声明": "Disclaimer",
    "本说明书由 ChemDoc Studio 依据配方与成分数据自动生成，"
    "经人工审核发布；急救/消防/泄漏等通用建议性文字应结合现场"
    "实际情况。使用者应核实其适用性。":
        "This SDS was generated by ChemDoc Studio from formula and "
        "ingredient data and published after manual review; generic "
        "advisory wording (first aid / fire-fighting / spills) must be "
        "applied to the actual situation. Users should verify its "
        "applicability.",
    "无数据": "No data", "待确认": "To be confirmed", "无": "None",
    "危险": "Danger", "警告": "Warning",
    "待确认（随包 OEL 数据集无记录，见待确认项）":
        "To be confirmed (no record in bundled OEL dataset; see pending items)",
    "待确认（随包 DNEL/PNEC 数据集无记录，见待确认项）":
        "To be confirmed (no record in bundled DNEL/PNEC dataset; "
        "see pending items)",
    "待确认（见待确认项）": "To be confirmed (see pending items)",
}


def _translate_value(value):
    if not isinstance(value, str):
        return value
    if value in TEXT_EN:
        return TEXT_EN[value]
    # classification-basis sentence carries a rules version
    if value.startswith("GB 30000 混合物分类引擎（规则版本 ") \
            and value.endswith("），成分数据见第 3 部分。"):
        version = value[len("GB 30000 混合物分类引擎（规则版本 "):
                        -len("），成分数据见第 3 部分。")]
        return ("GB 30000 mixture classification engine (rules version %s); "
                "ingredient data in Section 3." % version)
    return value


def translate_sections(sections, components=None, assessment=None):
    """Return English sections from the Chinese builder output."""
    label = (assessment or {}).get("label") or {}
    h_en = "\n".join(hp_statements.expand_codes(
        label.get("h_codes"), lang="en_US")) or "None"
    p_en = "\n".join(hp_statements.expand_codes(
        label.get("p_codes"), lang="en_US")) or "None"
    out = []
    for section in sections:
        number = section["number"]
        rows = []
        for idx, row in enumerate(section["rows"]):
            new_row = [_translate_value(cell) for cell in row]
            if number == 2 and len(row) == 2:
                if row[0] == "GHS 危险性类别" and label.get("classifications"):
                    new_row[1] = "; ".join(label["classifications"])
                elif row[0] == "危险性说明":
                    new_row[1] = h_en
                elif row[0] == "防范说明":
                    new_row[1] = p_en
            if number == 3 and idx > 0 and components \
                    and idx - 1 < len(components):
                name_en = components[idx - 1].get("name_en")
                if name_en:
                    new_row[0] = name_en
            rows.append(new_row)
        blocks = []
        for block in section.get("blocks") or [{"type": "rows", "rows": rows}]:
            b = dict(block)
            if b.get("type") == "rows":
                brows = []
                for row in b.get("rows") or []:
                    new_row = [_translate_value(cell) for cell in row]
                    if number == 2 and len(row) == 2:
                        if row[0] == "危险性说明":
                            new_row[1] = h_en
                        elif row[0] == "防范说明":
                            new_row[1] = p_en
                        elif row[0] == "紧急情况概述":
                            new_row[1] = (
                                "This product/mixture is classified under GHS as: %s. "
                                "Follow the hazard and precautionary statements."
                                % "; ".join(label.get("classification_texts") or label.get("classifications") or [])
                                if (label.get("classification_texts") or label.get("classifications"))
                                else "Based on available information.")
                        elif row[0] == "标签要素":
                            new_row[1] = (
                                "Signal word: %s\nGHS hazard classes: %s"
                                % (_translate_value(label.get("signal_word") or "无"),
                                   "; ".join(label.get("classification_texts") or label.get("classifications") or []) or "None"))
                    brows.append(new_row)
                b["rows"] = brows
            blocks.append(b)
        entry = {"number": number,
                 "title": SECTION_TITLES_EN[number - 1],
                 "rows": rows, "blocks": blocks}
        if number == 2:
            entry["pictograms"] = section.get("pictograms") or []
        out.append(entry)
    return out
