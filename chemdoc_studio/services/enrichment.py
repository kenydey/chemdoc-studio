# -*- coding: utf-8 -*-
"""Generation-time enrichment (plan 12.2): fill MSDS sections 2/8/11/12/14
from bundled datasets + component GHS data. Pure, Odoo-free.

Honesty rules: every value carries its source; missing data becomes a
pending item (待确认), never silently blank or invented. Transport for a
mixture is only asserted when components agree on a UN entry or one
component is (near-)pure; otherwise component entries are listed and
the mixture entry is marked 待确认 for human determination.
"""
from . import oel_conflicts, retrieval_data

PENDING = "待确认"


MODE_LABELS = {
    "all": "全部运输方式",
    "road": "公路（ADR）",
    "rail": "铁路（JTT617 / GB 12268）",
    "sea": "海运（IMDG）",
    "air": "航空（IATA）",
}
MODE_FILTER = {
    "road": {"ADR"},
    "rail": {"JTT617", "GB12268"},
    "sea": {"IMDG"},
    "air": set(),
}


def enrich_components(components, assessment, options=None):
    """components: [{name_zh, name_en, cas, percent, ghs: {...}}]
    assessment: classification dict (label/hazards/...).
    Returns dict merged into assessment for msds_sections:
    {oel_rows, exposure_rows, acute_toxicity, ecotoxicity, transport,
     pending_items}
    """
    options = options or {}
    oel_mode = options.get("oel_source_mode") or "all"
    oel_custom = options.get("oel_custom_sources") or ""
    transport_mode = options.get("transport_mode") or "all"
    oel_lines, exposure_lines, pending = [], [], []
    oel_conflict_lines = []
    oel_table_rows, exposure_table_rows = [], []
    acute_lines, eco_lines = [], []
    for comp in components or []:
        name = comp.get("name_zh") or comp.get("name_en") or PENDING
        cas = (comp.get("cas") or "").strip()
        if not cas:
            pending.append("%s：无 CAS 号，OEL/DNEL/PNEC 无法检索" % name)
            continue
        oel_all = retrieval_data.oel_for_cas(cas)
        oel = retrieval_data.filter_oel_rows(
            oel_all, mode=oel_mode, custom=oel_custom)
        if oel:
            oel_lines.extend(retrieval_data.format_oel_rows(name, cas, oel))
            oel_table_rows.extend(
                retrieval_data.format_oel_table_rows(name, cas, oel))
            for note in oel_conflicts.conflict_notes(cas, oel):
                oel_conflict_lines.append("%s：%s" % (name, note))
        elif oel_all:
            pending.append("%s（CAS %s）：OEL 数据存在，但被来源筛选条件排除，"
                           "第 8 部分无记录" % (name, cas))
        else:
            pending.append("%s（CAS %s）：随包 OEL 数据集无记录，"
                           "第 8 部分待确认" % (name, cas))
        exposure = retrieval_data.exposure_for_cas(cas)
        if exposure:
            exposure_lines.extend(
                retrieval_data.format_exposure_rows(name, cas, exposure))
            exposure_table_rows.extend(
                retrieval_data.format_exposure_table_rows(
                    name, cas, exposure))
        ghs = comp.get("ghs") or {}
        for key, label in (("ld50_oral", "急性经口 LD50"),
                           ("ld50_dermal", "急性经皮 LD50"),
                           ("lc50_inhalation", "急性吸入 LC50")):
            if ghs.get(key):
                acute_lines.append("%s（CAS %s）%s：%s（来源 %s）" % (
                    name, cas, label, ghs[key], ghs.get("source") or "成分数据"))
        for key, label in (("ec50_aquatic", "水生急性 EC50/LC50"),
                           ("noec_chronic", "水生慢性 NOEC")):
            if ghs.get(key):
                eco_lines.append("%s（CAS %s）%s：%s（来源 %s）" % (
                    name, cas, label, ghs[key], ghs.get("source") or "成分数据"))
        if ghs.get("m_factor"):
            eco_lines.append("%s（CAS %s）M 因子：%s" % (name, cas,
                                                          ghs["m_factor"]))
        elif ghs.get("ec50_aquatic"):
            m = retrieval_data.m_factor_acute(ghs["ec50_aquatic"])
            if m:
                eco_lines.append("%s（CAS %s）M 因子（由 EC50 推定）：%s"
                                 % (name, cas, m))
    if options.get("transport_engine") == "new":
        transport, transport_pending = {}, []
    else:
        transport, transport_pending = _transport(
            components, assessment, transport_mode=transport_mode)
    pending.extend(transport_pending)
    return {
        "oel_rows": [{"text": line} for line in oel_lines],
        "exposure_rows": [{"text": line} for line in exposure_lines],
        "oel_table_rows": oel_table_rows,
        "exposure_table_rows": exposure_table_rows,
        "oel_conflict_notes": oel_conflict_lines,
        "acute_toxicity": {"成分急性毒性": "\n".join(acute_lines)}
        if acute_lines else {},
        "ecotoxicity": {"成分生态毒性": "\n".join(eco_lines)}
        if eco_lines else {},
        "transport": transport,
        "pending_items": pending,
    }


def _component_un(comp):
    ghs = comp.get("ghs") or {}
    un = str(ghs.get("un_number") or "").strip()
    return un.zfill(4) if un.isdigit() else ""


def _transport(components, assessment, transport_mode="all"):
    label = (assessment or {}).get("label") or {}
    classifications = label.get("classifications") or []
    aquatic = any("Aquatic" in c for c in classifications)
    uns = {}
    for comp in components or []:
        un = _component_un(comp)
        if un:
            uns.setdefault(un, []).append(comp)
    if transport_mode and transport_mode != "all" and not uns and classifications:
        mode_label = MODE_LABELS.get(transport_mode, MODE_LABELS["all"])
        return ({"notes": "所选运输方式：%s 无随包条目数据，运输分类待人工判定"
                          % mode_label},
                ["运输方式：%s 无随包运输条目，第 14 部分待人工判定"
                 % mode_label])
    if len(uns) == 1:
        un = next(iter(uns))
        rows = retrieval_data.transport_for_un(un)
        mode_rows = rows
        mode_label = MODE_LABELS.get(transport_mode, MODE_LABELS["all"])
        if transport_mode and transport_mode != "all":
            allowed = MODE_FILTER.get(transport_mode, set())
            mode_rows = [r for r in rows if r["mode"] in allowed]
            if not mode_rows:
                return ({"notes": "所选运输方式：%s 无随包条目数据，运输分类待人工判定"
                                  % mode_label},
                        ["运输方式：%s 无随包运输条目，第 14 部分待人工判定"
                         % mode_label])
        gb = [r for r in rows if r["mode"] == "GB12268"]
        imdg = [r for r in rows if r["mode"] == "IMDG"]
        adr = [r for r in rows if r["mode"] == "ADR"]
        base = (gb or adr or imdg or [{}])[0]
        marine = any(r["marine_pollutant"] for r in rows) or aquatic
        modes = "；".join(
            "%s：%s 类，包装类别 %s" % (r["mode"], r["hazard_class"],
                                         r["packing_group"] or "-")
            for r in (gb[:1] + adr[:1] + imdg[:1]))
        if transport_mode and transport_mode != "all":
            modes = "运输方式：%s；%s" % (mode_label, modes)
        return {
            "un_number": "UN" + un,
            "shipping_name": base.get("name_cn") or base.get("name_en"),
            "hazard_class": base.get("hazard_class"),
            "packing_group": base.get("packing_group") or "无",
            "marine_pollutant": "是" if marine else "否",
            "notes": modes + "（成分 UN 条目一致；混合物运输分类"
                             "发布前人工复核）",
        }, []
    if len(uns) > 1:
        listing = "；".join(
            "%s：UN%s" % (c.get("name_zh") or c.get("cas"), un)
            for un, comps in sorted(uns.items()) for c in comps)
        return {"notes": "各成分 UN 条目不一致（%s），混合物运输分类"
                         "待人工判定" % listing}, \
            ["运输分类：成分 UN 条目不一致，混合物 UN 号/类别/包装类别"
             "待人工判定（第 14 部分）"]
    if classifications:
        return {"notes": "已分类混合物但成分无 UN 条目数据，运输分类"
                         "待人工判定"}, \
            ["运输分类：成分无 UN 条目，混合物运输分类待人工判定"
             "（第 14 部分）"]
    return {"un_number": "不适用（依据现有分类未列入危险货物）",
            "shipping_name": "不适用", "hazard_class": "不适用",
            "packing_group": "不适用",
            "marine_pollutant": "是" if aquatic else "否",
            "notes": "依据现有成分分类判定；发布前人工复核"}, []
