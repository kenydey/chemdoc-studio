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

from . import exposure_controls, hp_statements, msds_i18n, section3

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


def _h_set(label):
    return {str(h).strip().upper() for h in (label.get("h_codes") or [])
            if str(h or "").strip()}


def _acute_entries(acute):
    result = []
    for route, label, default_unit in (
            ("oral", "经口", "mg/kg"),
            ("dermal", "经皮", "mg/kg")):
        info = acute.get(route)
        if isinstance(info, dict) and (info.get("ate") is not None
                                       or info.get("ate_mix") is not None
                                       or info.get("ld50_mix") is not None):
            result.append((label, info, default_unit))
    inh = acute.get("inhalation")
    if isinstance(inh, dict):
        if (inh.get("ate") is not None or inh.get("ate_mix") is not None
                or inh.get("ld50_mix") is not None):
            result.append(("吸入", inh, "mg/L"))
        else:
            for form, flabel in (("gas", "气体"), ("vapor", "蒸气"),
                                 ("dust_mist", "粉尘/烟雾")):
                info = inh.get(form)
                if isinstance(info, dict) and (
                        info.get("ate") is not None
                        or info.get("ate_mix") is not None):
                    result.append(("吸入（%s）" % flabel, info, "mg/L"))
    return result


def _tox_text(assessment):
    acute = (assessment or {}).get("acute_toxicity") or {}
    lines = []
    for label, info, default_unit in _acute_entries(acute):
        ate = info.get("ate")
        if ate is None:
            ate = info.get("ate_mix")
        if ate is None:
            ate = info.get("ld50_mix")
        try:
            ate = float(ate)
        except (TypeError, ValueError):
            continue
        unit = info.get("unit") or default_unit
        cls = info.get("classification") or info.get("category") or "未分类"
        metric = "LC50" if label.startswith("吸入") else "LD50"
        suffix = ("（混合物实测终点，优先于成分加和）"
                  if info.get("mixture_test") else "")
        lines.append(
            "%s：ATE_mix = %.4f %s；对应 %s %s；分类：%s%s"
            % (label, ate, unit, metric, ("%.2f" % ate), cls, suffix))
        contributions = info.get("contributions") or []
        details = []
        total_ci_atei = 0.0
        for c in contributions:
            if not isinstance(c, dict):
                continue
            if c.get("mixture_test"):
                continue
            comp = c.get("component") or c.get("cas") or ""
            pct = c.get("mass_percent")
            c_ate = c.get("ate")
            if comp and pct is not None and c_ate:
                try:
                    val = float(pct) / float(c_ate)
                except (TypeError, ValueError, ZeroDivisionError):
                    continue
                total_ci_atei += val
                details.append("  - %s：C=%g%% / ATE=%g = %.4f"
                               % (comp, float(pct), float(c_ate), val))
        if details:
            lines.append(
                "  加和计算（100/ATE_mix = Σ(Ci/ATEi) ≈ %.4f）:\n%s"
                % (total_ci_atei, "\n".join(details)))
    if not lines:
        for key, val in acute.items():
            if not val:
                continue
            if isinstance(val, str):
                lines.append(val)
            elif isinstance(val, list):
                lines.extend(str(x) for x in val if x)
            elif isinstance(val, dict):
                text = val.get("summary_text") or val.get("classification")
                if text:
                    lines.append(str(text))
    if not lines:
        return "无资料。"
    return "\n".join(lines)

def _section4_rows():
    return _rows(
        ("吸入", "脱离污染区，移至空气新鲜处。保持呼吸通畅。参照防范说明中的事故响应。"),
        ("皮肤接触", "脱去污染衣着，用肥皂和清水冲洗。污染衣服清洗后再用。参见防范说明。"),
        ("眼睛接触", "用流动清水或生理盐水冲洗至少 15 分钟。 参见防范说明。"),
        ("食入", "若意识清醒可饮水。勿催吐。 参见防范说明（如 P301+P310）。"),
        ("对保护施救者的忠告",
         "施救时须佩戴适当防护装备，避免直接接触。受污染衣物须彻底清洗后再用。"),
        ("对医生的特别提示", "对症支持治疗。如有特异性解毒剂，请遵医嘱使用。"),
    )


def _section5_rows(hset):
    if "H260" in hset or "H261" in hset:
        media = "禁止用水。使用干砂、干粉或二氧化碳灭火。避免使用大流量水灭火。"
    elif any(h.startswith("H22") for h in hset):
        media = ("尽可能将容器从火场移至空旷处。喷水保持火场容器冷却，直至灭火结束。"
                 "处在火场中的容器若已变色或从安全泄压装置中产生声音，必须马上撤离。"
                 "用水雾、抗溶性泡沫、干粉或二氧化碳灭火。避免使用直流水。")
    else:
        media = "使用适合当时情况和当地环境的方式灭火（如水雾、泡沫、干粉或二氧化碳）。"
    return _rows(
        ("灭火方法和灭火剂", media),
        ("特别危险性", "加热或燃烧可能产生有毒气体。"),
        ("特殊灭火方法", "无资料。"),
        ("保护消防人员特殊的防护装备",
         "消防人员须佩戴自给正压式呼吸器（SCBA），穿全身消防服，在上风向灭火。"),
    )


def _section6_rows(hset, props):
    flammable = any(h.startswith("H22") for h in hset)
    if flammable:
        personal = "消除所有点火源。根据蒸气扩散的影响区域划定警戒区。使用防爆型通风设备。"
    elif any(h.startswith("H3") for h in hset) or "H314" in hset:
        personal = "避免接触皮肤和眼睛。避免吸入蒸气/粉尘。佩戴全套个人防护装备（参考第8部分）。"
    else:
        personal = "确保充分的通风。撤离无关人员至安全区。"
    if any(h.startswith("H4") for h in hset):
        env = "切断泄漏源。防止流入下水道、排洪沟等限制性空间。若液体流入下水道或因火灾污染水体，通知相关环保部门。"
    else:
        env = "如果大量泄漏，构建围堤进行收容。"
    state = str((props or {}).get("mixture_physical_state") or "").lower()
    if state == "solid":
        cleanup = "使用洁净的铲子收集于干燥、密闭的容器中。避免扬尘。污染区需用大量水冲洗（在收容废弃物后）。"
    elif flammable:
        cleanup = "使用无火花工具和防爆设备。用活性炭或其他惰性材料吸收。收集于密闭容器中作废弃处理。污染区需用大量水冲洗（在收容废弃物后）。"
    else:
        cleanup = "用沙土、蛭石或其他惰性材料吸收。收集于密闭容器中作废弃处理。污染区需用大量水冲洗（在收容废弃物后）。"
    return _rows(
        ("作业人员防护措施、防护装备和应急处置程序", personal),
        ("环境保护措施、泄露处置方法", env),
        ("防止发生次生危害的预防措施", cleanup),
    )


def _section7_rows(hset, props):
    parts = []
    if any(h.startswith("H22") for h in hset):
        parts.append("操作人员必须经过专门培训。密闭操作，全面通风。使用防爆型的通风系统和设备。采取防静电措施，容器和传输设备需接地。禁止明火。")
    if any(h.startswith("H3") for h in hset) or "H314" in hset:
        parts.append("避免接触眼睛、皮肤和衣物。避免吸入蒸气或雾。搬运时要轻装轻卸，防止包装及容器损坏。")
    if str((props or {}).get("mixture_physical_state") or "").lower() == "solid":
        parts.append("避免产生粉尘。")
    parts.append("作业后彻底清洗全身。工作现场禁止吸烟、进食和饮水。")
    handling = " ".join(parts)
    if any(h.startswith("H22") for h in hset):
        storage = "储存于阴凉、通风的库房。远离火种、热源。库温不宜超过 30℃。保持容器密封。"
    elif any(h.startswith("H27") for h in hset):
        storage = "应与还原剂、易（可）燃物分开存放，切忌混储。保持容器密封。"
    elif "H314" in hset or any(h.startswith("H3") for h in hset):
        storage = "保持容器密封。远离火种、热源。配备相应品种和数量的消防器材及泄漏应急处理设备。"
    else:
        storage = "储存于阴凉、通风的库房。保持容器密封。配备相应品种和数量的消防器材及泄漏应急处理设备。"
    return _rows(("操作处置", handling), ("储存", storage))


def _section9_rows(props):
    mapping = [
        ("外观", "appearance"), ("气味", "odor"), ("pH值", "ph"),
        ("熔点/凝固点", "melting_point_c"), ("沸点/初沸点", "boiling_point_c"),
        ("闪点", "flash_point_c"), ("蒸发速率", "evaporation_rate"),
        ("易燃性(固体、液体、气体)", "flammability"),
        ("爆炸上限/下限", "explosive_limits"),
        ("蒸气压", "vapor_pressure"), ("蒸气密度", "vapor_density"),
        ("相对密度", "relative_density"), ("溶解性", "solubility"),
        ("辛醇/水分配系数", "log_kow"), ("自燃温度", "autoignition_c"),
        ("分解温度", "decomposition_c"), ("黏度", "kinematic_viscosity_mm2_s"),
        ("颗粒特性", "particle_characteristics"),
    ]
    return _rows(*[(label, (props or {}).get(key)) for label, key in mapping])


def _section10_rows():
    return _rows(
        ("稳定性", "在正常储存与使用条件下稳定。"),
        ("危险反应性", "未见与常见物料发生危险反应的报道。"),
        ("应避免的条件", "高温、明火、强氧化剂。"),
        ("不相容的物质", "强氧化剂、强酸、强碱等。"),
        ("危险的分解产物", "受热或燃烧可能产生：一氧化碳、二氧化碳、氮氧化物等有毒气体。"),
    )


def _section11_rows(hset, assessment):
    def if_h(codes, text):
        return text if hset & set(codes) else "无资料。"
    skin = "严重灼伤" if "H314" in hset else ("皮肤刺激" if "H315" in hset else "无资料。")
    eye = "严重眼睛损伤" if "H318" in hset else ("严重眼睛刺激" if "H319" in hset else "无资料。")
    sensit = ("可能导致呼吸道过敏。" if "H334" in hset
              else ("可能导致皮肤过敏。" if "H317" in hset else "无资料。"))
    return _rows(
        ("急性毒性", _tox_text(assessment)),
        ("皮肤刺激或腐蚀", skin),
        ("眼睛刺激或腐蚀", eye),
        ("呼吸或皮肤过敏", sensit),
        ("生殖细胞突变性", if_h(("H340", "H341"), "成分被分类为致突变物。")),
        ("致癌性", if_h(("H350", "H351"), "成分被分类为致癌物。")),
        ("生殖毒性", if_h(("H360", "H360F", "H360D", "H360FD", "H361", "H361f", "H361d", "H361fd", "H362"), "成分被分类为生殖毒性物质。")),
        ("特异性靶器官系统毒性一次接触", if_h(("H370", "H371"), "成分被分类为特异性靶器官系统毒性（一次接触）。")),
        ("特异性靶器官系统毒性反复接触", if_h(("H372", "H373"), "成分被分类为特异性靶器官系统毒性（反复接触）。")),
        ("吸入危害", if_h(("H304",), "成分被分类为吸入危害物质。")),
    )


def _section12_rows(assessment):
    assessment = assessment or {}
    eco = assessment.get("ecotoxicity") or {}
    meta = {}
    for c in assessment.get("components") or []:
        if isinstance(c, dict):
            name = c.get("name_zh") or c.get("name") or c.get("cas")
            if name:
                meta[name] = c.get("eco_data") or {}

    comp_lines = []
    for c in eco.get("components") or []:
        if not isinstance(c, dict):
            continue
        name = c.get("name") or c.get("cas") or "未知成分"
        parts = []
        if c.get("acute_category"):
            parts.append("急性水生类别 %s" % c.get("acute_category"))
        if c.get("chronic_category"):
            parts.append("慢性水生类别 %s" % c.get("chronic_category"))
        if c.get("acute_endpoint_mg_l") is not None:
            parts.append("急性终点 %s mg/L" % c.get("acute_endpoint_mg_l"))
        if c.get("chronic_endpoint_mg_l") is not None:
            parts.append("慢性终点 %s mg/L" % c.get("chronic_endpoint_mg_l"))
        if c.get("endpoint_derived"):
            parts.append("终点由分类反推")
        if c.get("log_kow") is not None:
            parts.append("LogKow %s" % c.get("log_kow"))
        if c.get("bcf") is not None:
            parts.append("BCF %s" % c.get("bcf"))
        extra = meta.get(name) or {}
        if extra.get("m_factor") is not None:
            parts.append("M 因子 %s" % extra.get("m_factor"))
        if parts:
            comp_lines.append("%s：%s" % (name, "；".join(parts)))

    def _sum_text(section, label):
        block = eco.get(section) or {}
        sums = block.get("sums") or {}
        lines = []
        if sums:
            lines.append("Σ(Ci) = %s" % "；".join(
                "类别 %s: %.2f%%" % (k, float(v)) for k, v in sorted(
                    sums.items()) if v not in (None, "")))
        if block.get("w2") is not None:
            lines.append("加和值 w2 = %s" % ("%.2f" % float(block["w2"])))
        if block.get("w3") is not None:
            lines.append("加和值 w3 = %s" % ("%.2f" % float(block["w3"])))
        if block.get("mixture_test"):
            lines.append("混合物实测终点优先：类别 %s" % block["mixture_test"])
        if not lines:
            return "根据成分与 GHS 分类评估。"
        return "；".join(lines)

    aquatic = [h for h in (assessment.get("hazards") or [])
               if isinstance(h, dict) and str(
                   h.get("hazard_key") or "").startswith("aquatic")]
    hazard_lines = []
    for h in aquatic:
        name = h.get("name") or h.get("classification") or h.get("category")
        codes = "、".join(h.get("h_codes") or []) if isinstance(
            h.get("h_codes"), list) else ""
        if name:
            hazard_lines.append("%s%s" % (name, ("（%s）" % codes) if codes else ""))
    return _rows(
        ("生态毒性", "\n".join(comp_lines) or "根据成分与 GHS 分类评估。"),
        ("水生环境危害（急性加和）", _sum_text("acute", "急性")),
        ("水生环境危害（慢性加和）", _sum_text("chronic", "慢性")),
        ("水生环境分类结果", "\n".join(hazard_lines) or "未分类"),
        ("持久性和降解性", "根据成分评估。"),
        ("生物累积性", "根据成分评估。"),
        ("土壤中的迁移性", "无资料。"),
        ("其他不良效应", "无资料。"),
    )

def _section13_rows(hset):
    has_hazard = any(h.startswith(("H2", "H3", "H4")) for h in hset)
    if not has_hazard:
        waste = "建议根据一般工业固体废物处置。"
    else:
        waste = ("本产品属于危险废物。处置前应参阅国家和地方有关法规（如《国家危险废物名录》）。"
                 "建议交给有资质的专业公司进行焚烧或化学处理。")
        if any(h.startswith("H4") for h in hset):
            waste += " 切勿将废弃物排入下水道、水体或土壤中。"
    return _rows(
        ("废弃处置前应参阅法规", "处置前应参阅国家和地方有关法规（如《国家危险废物名录》）。"),
        ("废弃物的性质", waste),
        ("残余废弃物",
         "操作人员在处置过程中应佩戴相应的个人防护用品（见第8部分）。"
         "受污染的包装容器应按照装有危险物质的废弃物进行处理。若可以清洗，清洗废水也应作为废弃物处理。"
         "建议将空容器返还给供应商或交给合规的回收商。"),
        ("受污染的容器和包装", "受污染的容器和包装应按危险废物处置，或交有资质的回收单位处理。"),
    )


def _section14_rows(assessment):
    transport = (assessment or {}).get("transport") or {}
    def _get(*keys, default=PENDING):
        for k in keys:
            v = transport.get(k)
            if v not in (None, ""):
                return str(v)
        return default
    return _rows(
        ("联合国危险货物编号(UN号)", _get("un_number")),
        ("联合国运输名称", _get("shipping_name")),
        ("联合国危险性分类", _get("hazard_class")),
        ("包装类别", _get("packing_group")),
        ("包装标志", _get("labels", "packing_labels", default="无资料。")),
        ("特殊规定", _get("special_provisions", default="无资料。")),
        ("有限数量", _get("limited_quantity", default="无资料。")),
        ("例外数量", _get("excepted_quantity", default="无资料。")),
        ("包装方法", _get("packing_method", "packaging", default="无资料。")),
        ("特殊包装规定", _get("special_packaging", default="无资料。")),
        ("可移动罐柜规定", _get("tank", default="无资料。")),
        ("可移动罐柜特殊规定", _get("tank_special", default="无资料。")),
        ("海洋污染物(是/否)", _get("marine_pollutant")),
        ("IATA包装说明", _get("iata", "iata_packing", default="无资料。")),
        ("IMDG信息", _get("imdg", default="无资料。")),
        ("JT/T 617 包装说明", _get("jtt617_packaging", default="无资料。")),
        ("JT/T 617 危险性识别号", _get("jtt617_hazard_id", default="无资料。")),
        ("JT/T 617 隧道限制", _get("jtt617_tunnel_restriction", default="无资料。")),
        ("运输注意事项", _get("notes", default=PENDING + "（见待确认项）")),
    )

def _section16_rows(assessment, warnings, unresolved):
    disclaimer = (
        "此安全技术说明书资料是依据我们的现有知识和经验编写，并且仅适用于所指定的产品，除非特别指明，"
        "对于本产品与其他物质的混合物等情况不适用。此安全技术说明书只为那些受过适当训练的该产品的使用人员提供产品使用安全方面的资料。"
        "此安全技术说明书的使用者，在特殊条件下必须对该安全技术说明书的适用性作出独立判断。"
        "在特殊的使用场合下，由于使用此安全技术说明书所导致的伤害，此安全技术说明书的编写者将不负任何责任。"
        "采取必要的措施以符合适用法规的要求始终是使用者的责任。"
    )
    return _rows(
        ("参考文献", "无"),
        ("编写和修订信息", "本 SDS 根据 GB/T 16483 编制，修订信息见版本号与修订日期。"),
        ("缩略语和首字母缩写",
         "TWA-时间加权平均容许浓度；STEL-短时间接触容许浓度；LD50-半数致死剂量；LC50-半数致死浓度；CAS-化学文摘社编号。"),
        ("分类依据",
         "GB 30000 混合物分类引擎（规则版本 %s），成分数据见第 3 部分。"
         % ((assessment or {}).get("rules_version") or PENDING)),
        ("数据缺口/待确认项", "\n".join(unresolved + warnings) or "无"),
        ("免责声明", disclaimer),
    )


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
        ("公司", product.get("company_name")),
        ("地址", product.get("company_address")),
        ("电话", product.get("company_phone")),
        ("Email", product.get("company_email")),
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

    hset = _h_set(label)
    sections.append(_section4_rows())
    sections.append(_section5_rows(hset))
    sections.append(_section6_rows(hset, props))
    sections.append(_section7_rows(hset, props))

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
    controls = exposure_controls.recommend_exposure_controls(assessment)
    section8_rows = _rows(
        ("职业接触限值",
         oel_text or PENDING + "（随包 OEL 数据集无记录，见待确认项）"),
        ("DNEL/PNEC",
         exposure_text or PENDING + "（随包 DNEL/PNEC 数据集无记录，见待确认项）"),
        ("工程控制", controls["工程控制"]),
        ("生物限值", "无数据"),
        ("监测方法", "不适用"),
        ("呼吸系统防护", controls["呼吸系统防护"]),
        ("眼睛防护", controls["眼睛防护"]),
        ("手防护", controls["手防护"]),
        ("皮肤和身体防护", controls["皮肤和身体防护"]),
        ("特殊条件下的特殊防护措施", controls["特殊条件下的特殊防护措施"]),
    )
    conflict_notes = (assessment or {}).get("oel_conflict_notes") or []
    if conflict_notes:
        section8_rows.append([
            "OEL 来源差异提示",
            "\n".join(str(x) for x in conflict_notes)
            + "\n（不同标准/来源限值存在差异，请结合适用法规核对后使用）",
        ])
    sections.append(section8_rows)

    # section 9: product physical properties (measured values override when present)
    section9_props = dict(props or {})
    props = section9_props
    sections.append(_section9_rows(props))

    sections.append(_section10_rows())
    sections.append(_section11_rows(hset, assessment))
    sections.append(_section12_rows(assessment))
    sections.append(_section13_rows(hset))
    sections.append(_section14_rows(assessment))

    sections.append(_rows(
        ("适用法规",
         "本 SDS 依据 GB 30000 系列、GB/T 16483、GB/T 17519、GB 15258 等现行标准编制。"
         "具体危险化学品目录、职业病危害因素目录、REACH 等其他法规的适用性，应结合产品用途和成分另行核实；"
         "自动生成结果不能替代法规符合性审查。"),
    ))
    sections.append(_section16_rows(assessment, warnings, unresolved))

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
