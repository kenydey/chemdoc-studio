# -*- coding: utf-8 -*-
"""Transport classification service aligned with MSDS-Generator.

Uses the ported Generator transport_classification rule engine
(class 3/8/6.1/9 + rule candidates + physical test candidates) and
ChemDoc's bundled transport dataset for UN entry names/classes.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import gb6944_precedence, jtt617_rules, retrieval_data
from .transport_classification import classify_transport
from .transport_decision import (estimate_transport_inputs,
                                 missing_transport_inputs)

MODE_LABELS = {"road": "道路（ADR）", "rail": "铁路", "sea": "海运（IMDG）",
               "air": "空运（IATA）", "all": "全部运输方式"}
MODE_ROW = {"road": "ADR", "rail": "JTT617", "sea": "IMDG", "air": "IATA"}


def _pg_rank(pg):
    return {"I": 1, "II": 2, "III": 3}.get(str(pg or "").upper(), 9)


def _pick_mode_row(rows, mode, pg=""):
    candidates = [r for r in rows if r.get("mode") == mode]
    if pg:
        matched = [r for r in candidates
                   if str(r.get("packing_group") or "").upper()
                   == str(pg).upper()]
        if matched:
            return matched[0]
    return candidates[0] if candidates else {}


def _lookup_un(un_no: str, pg: str = "") -> Dict[str, Any]:
    raw = str(un_no or "").replace("UN", "").strip()
    if not raw:
        return {}
    rows = retrieval_data.transport_for_un(raw.zfill(4))
    if not rows:
        return {}
    # Prefer GB 12268 Chinese entry, then ADR / IMDG
    for mode in ("GB12268", "ADR", "IMDG", "JTT617"):
        row = _pick_mode_row(rows, mode, pg)
        if row:
            return row
    return rows[0]


def _mode_summary(rows, mode="all", pg=""):
    keys = ("GB12268", "ADR", "IMDG", "JTT617") if mode == "all" else (
        {"road": ("ADR",), "rail": ("JTT617",), "sea": ("IMDG",),
         "air": ()}.get(mode, ("GB12268", "ADR", "IMDG", "JTT617")))
    by_mode = {}
    for row in rows or []:
        m = row.get("mode")
        if m not in keys:
            continue
        if pg and str(row.get("packing_group") or "").upper() != str(pg).upper():
            continue
        by_mode.setdefault(m, row)
    parts = []
    for m in ("GB12268", "ADR", "IMDG", "JTT617"):
        row = by_mode.get(m)
        if row:
            parts.append("%s：%s 类，包装类别 %s" % (
                m, row.get("hazard_class") or "-",
                row.get("packing_group") or "-"))
    return "；".join(parts)


def _generic_un(primary_class: str, others: List[str], pg: str,
                state8: str) -> Dict[str, str]:
    solid = state8 == "solid"
    if primary_class == "3" and "8" in others:
        un = "UN 2924"
        return {"un_number": un, "shipping_name":
                "FLAMMABLE LIQUID, CORROSIVE, N.O.S.",
                "hazard_class": "3", "sub_risk": "8", "packing_group": pg}
    if primary_class == "8" and "3" in others:
        return {"un_number": "UN 2921" if solid else "UN 2920",
                "shipping_name": "CORROSIVE SOLID, FLAMMABLE, N.O.S." if solid
                else "CORROSIVE LIQUID, FLAMMABLE, N.O.S.",
                "hazard_class": "8", "sub_risk": "3",
                "packing_group": pg}
    if primary_class == "8" and "6.1" in others:
        return {"un_number": "UN 2923" if solid else "UN 2922",
                "shipping_name": "CORROSIVE SOLID, TOXIC, N.O.S." if solid
                else "CORROSIVE LIQUID, TOXIC, N.O.S.",
                "hazard_class": "8", "sub_risk": "6.1",
                "packing_group": pg}
    if primary_class == "6.1" and "8" in others:
        return {"un_number": "UN 2928" if solid else "UN 2927",
                "shipping_name": "TOXIC SOLID, CORROSIVE, ORGANIC, N.O.S."
                if solid else "TOXIC LIQUID, CORROSIVE, ORGANIC, N.O.S.",
                "hazard_class": "6.1", "sub_risk": "8",
                "packing_group": pg}
    if primary_class == "6.1" and "3" in others:
        return {"un_number": "UN 2930" if solid else "UN 2929",
                "shipping_name": "TOXIC SOLID, FLAMMABLE, ORGANIC, N.O.S."
                if solid else "TOXIC LIQUID, FLAMMABLE, ORGANIC, N.O.S.",
                "hazard_class": "6.1", "sub_risk": "3",
                "packing_group": pg}
    if primary_class == "3" and "6.1" in others:
        return {"un_number": "UN 1992",
                "shipping_name": "FLAMMABLE LIQUID, TOXIC, N.O.S.",
                "hazard_class": "3", "sub_risk": "6.1",
                "packing_group": pg}
    if primary_class == "3":
        return {"un_number": "UN 1993",
                "shipping_name": "FLAMMABLE LIQUID, N.O.S.",
                "hazard_class": "3", "sub_risk": "", "packing_group": pg}
    if primary_class == "8":
        return {"un_number": "UN 1759" if solid else "UN 1760",
                "shipping_name": "CORROSIVE SOLID, N.O.S." if solid
                else "CORROSIVE LIQUID, N.O.S.",
                "hazard_class": "8", "sub_risk": "", "packing_group": pg}
    if primary_class == "6.1":
        return {"un_number": "UN 2811" if solid else "UN 2810",
                "shipping_name": "TOXIC SOLID, ORGANIC, N.O.S." if solid
                else "TOXIC LIQUID, ORGANIC, N.O.S.",
                "hazard_class": "6.1", "sub_risk": "",
                "packing_group": pg}
    return {}


def build_transport_info(assessment, per_ingredient_data=None,
                         mixture_properties=None, transport_mode="all"):
    """Return dict merged into assessment for section 14 and preview."""
    mode = "road" if transport_mode in (None, "", "all") else transport_mode
    props, est_fields, est_notes = estimate_transport_inputs(
        assessment, mixture_properties)
    classification = classify_transport(assessment, per_ingredient_data, props)
    pg3, fp, bp, fp_est = classification.class3
    pg8, pg8_est = classification.class8
    pg61, routes61 = classification.class61
    state8 = "solid" if any(
        str(getattr(c, "physical_state", "") or "").lower() in ("solid", "固体")
        for c in assessment.components) and not any(
        str(getattr(c, "physical_state", "") or "").lower() in ("liquid", "液体")
        for c in assessment.components) else "liquid"
    basis, assumptions = [], list(est_notes or [])
    if fp is not None:
        basis.append("闪点 %g℃%s" % (fp, "（由组分最低值估计）" if fp_est else "（混合物实测）"))
    if bp is not None:
        basis.append("初始沸点 %g℃" % bp)
    if pg3:
        basis.append("Class 3 易燃液体 PG %s" % pg3)
    if pg8:
        basis.append("Class 8 腐蚀性%s PG %s" % (
            "固体" if state8 == "solid" else "液体", pg8))
    if pg61:
        basis.append("Class 6.1 急性毒性 PG %s（%s）" %
                     (pg61, "/".join(routes61 or [])))
    if classification.environmental:
        basis.append("具有水生环境危害，按环境危害评估")
    if pg8_est:
        assumptions.append("皮肤腐蚀无 1A/1B/1C 子类，Class 8 PG 暂按 II，需按运输暴露时间确认")
    if fp_est:
        assumptions.append("闪点/沸点由组分最低值估计，需混合物实测确认")

    physical = classification.physical or {}
    rule_candidates = list(getattr(classification, "candidates", []) or [])
    candidates = []
    if pg3:
        candidates.append(("3", pg3))
    if pg8:
        candidates.append(("8", pg8))
    if pg61:
        candidates.append(("6.1", pg61))

    un_no = psn = main_class = sub_risk = pg = ""
    status = "confirmed"
    if candidates:
        if pg8_est or fp_est:
            status = "provisional"
        candidates.sort(key=lambda x: (_pg_rank(x[1]),
                                       {"3": 0, "8": 1, "6.1": 2}.get(x[0], 9)))
        primary_class, primary_pg = candidates[0]
        others = [c for c, _ in candidates[1:]]
        pg = primary_pg
        solid = state8 == "solid"

        def _routes():
            if isinstance(routes61, (list, tuple)):
                vals = [str(x) for x in routes61 if x]
                return vals or ["oral", "dermal", "inhalation"]
            if routes61:
                return [str(routes61)]
            return ["oral", "dermal", "inhalation"]

        def _resolve_61_8():
            for route in _routes():
                winner = gb6944_precedence.resolve_precedence(
                    "6.1", pg61, "8", pg8, route=route, state=state8)
                if winner:
                    basis.append(
                        "GB 6944-2025 表1 判定 Class 6.1/8 优先类别为 %s" % winner)
                    return winner
            return None

        def _resolve_3_61():
            for route in _routes():
                winner = gb6944_precedence.resolve_precedence(
                    "3", pg3, "6.1", pg61, route=route)
                if winner:
                    basis.append(
                        "GB 6944-2025 表1 判定 Class 3/6.1 优先类别为 %s"
                        % winner)
                    return winner
            return None

        if primary_class == "3" and "8" in others:
            if "6.1" in others:
                un_no = "UN 2924"
                main_class, sub_risk = "3", "8"
                psn = "FLAMMABLE LIQUID, CORROSIVE, N.O.S."
                status = "provisional"
                assumptions.append(
                    "同时具有 Class 3/8/6.1 危险时需按 GB 12268/GB 6944 专项确认")
            else:
                winner = gb6944_precedence.resolve_precedence(
                    "3", pg3, "8", pg8, state=state8)
                if winner:
                    basis.append(
                        "GB 6944-2025 表1 判定 Class 3/8 优先类别为 %s" % winner)
                if winner == "8" or (winner is None and
                                     _pg_rank(pg8) < _pg_rank(pg3)):
                    un_no = "UN 2920"
                    main_class, sub_risk = "8", "3"
                    psn = "CORROSIVE LIQUID, FLAMMABLE, N.O.S."
                    pg = pg8
                else:
                    un_no = "UN 2924"
                    main_class, sub_risk = "3", "8"
                    psn = "FLAMMABLE LIQUID, CORROSIVE, N.O.S."
                    pg = pg3
        elif primary_class == "8" and "3" in others:
            un_no = "UN 2921" if solid else "UN 2920"
            main_class, sub_risk = "8", "3"
            psn = ("CORROSIVE SOLID, FLAMMABLE, N.O.S." if solid
                   else "CORROSIVE LIQUID, FLAMMABLE, N.O.S.")
            pg = pg8
            if "6.1" in others:
                status = "provisional"
                assumptions.append(
                    "同时具有 Class 8/3/6.1 危险时需按 GB 12268/GB 6944 专项确认")
        elif primary_class == "8" and "6.1" in others:
            winner = _resolve_61_8()
            if winner == "6.1":
                un_no = "UN 2928" if solid else "UN 2927"
                main_class, sub_risk = "6.1", "8"
                psn = ("TOXIC SOLID, CORROSIVE, ORGANIC, N.O.S." if solid
                       else "TOXIC LIQUID, CORROSIVE, ORGANIC, N.O.S.")
                pg = pg61
            else:
                un_no = "UN 2923" if solid else "UN 2922"
                main_class, sub_risk = "8", "6.1"
                psn = ("CORROSIVE SOLID, TOXIC, N.O.S." if solid
                       else "CORROSIVE LIQUID, TOXIC, N.O.S.")
                pg = pg8
            status = "provisional"
        elif primary_class == "6.1" and "3" in others:
            un_no = "UN 2930" if solid else "UN 2929"
            main_class, sub_risk = "6.1", "3"
            psn = ("TOXIC SOLID, FLAMMABLE, ORGANIC, N.O.S." if solid
                   else "TOXIC LIQUID, FLAMMABLE, ORGANIC, N.O.S.")
            pg = pg61
            status = "provisional"
        elif primary_class == "6.1" and "8" in others:
            winner = _resolve_61_8()
            if winner == "8":
                un_no = "UN 2923" if solid else "UN 2922"
                main_class, sub_risk = "8", "6.1"
                psn = ("CORROSIVE SOLID, TOXIC, N.O.S." if solid
                       else "CORROSIVE LIQUID, TOXIC, N.O.S.")
                pg = pg8
            else:
                un_no = "UN 2928" if solid else "UN 2927"
                main_class, sub_risk = "6.1", "8"
                psn = ("TOXIC SOLID, CORROSIVE, ORGANIC, N.O.S." if solid
                       else "TOXIC LIQUID, CORROSIVE, ORGANIC, N.O.S.")
                pg = pg61
            status = "provisional"
        elif primary_class == "3" and "6.1" in others:
            winner = _resolve_3_61()
            if winner == "6.1":
                un_no = "UN 2930" if solid else "UN 2929"
                main_class, sub_risk = "6.1", "3"
                psn = ("TOXIC SOLID, FLAMMABLE, ORGANIC, N.O.S." if solid
                       else "TOXIC LIQUID, FLAMMABLE, ORGANIC, N.O.S.")
                pg = pg61
            else:
                un_no = "UN 1992"
                main_class, sub_risk = "3", "6.1"
                psn = "FLAMMABLE LIQUID, TOXIC, N.O.S."
                pg = pg3
        elif primary_class == "3":
            un_no = "UN 1993"
            main_class = "3"
            psn = "FLAMMABLE LIQUID, N.O.S."
        elif primary_class == "8":
            un_no = "UN 1759" if solid else "UN 1760"
            main_class = "8"
            psn = "CORROSIVE SOLID, N.O.S." if solid else "CORROSIVE LIQUID, N.O.S."
        elif primary_class == "6.1":
            un_no = "UN 2811" if solid else "UN 2810"
            main_class = "6.1"
            psn = "TOXIC SOLID, ORGANIC, N.O.S." if solid else "TOXIC LIQUID, ORGANIC, N.O.S."
    elif physical.get("un"):
        un_no = str(physical.get("un") or "")
        psn = str(physical.get("psn") or "")
        main_class = str(physical.get("class") or "")
        pg = str(physical.get("pg") or "")
        status = str(physical.get("status") or "provisional")
        if physical.get("basis"):
            basis.append(str(physical["basis"]))
        if physical.get("assumption"):
            assumptions.append(str(physical["assumption"]))
    elif rule_candidates:
        status_order = {"confirmed": 0, "provisional": 1, "not_determinable": 2}
        best = sorted(rule_candidates, key=lambda c: (
            status_order.get(str(c.status), 3), 0 if c.un else 1,
            _pg_rank(c.pg), str(c.rule_id)))[0]
        un_no, psn = str(best.un or ""), str(best.psn or "")
        main_class, pg = str(best.hazard_class or ""), str(best.pg or "")
        status = str(best.status or "provisional")
        if best.basis:
            basis.append(str(best.basis))
        assumptions.extend(str(x) for x in (best.assumptions or []))
    elif classification.environmental:
        un_no = "UN 3077" if state8 == "solid" else "UN 3082"
        main_class, pg = "9", "III"
        psn = ("ENVIRONMENTALLY HAZARDOUS SUBSTANCE, SOLID, N.O.S."
               if state8 == "solid" else
               "ENVIRONMENTALLY HAZARDOUS SUBSTANCE, LIQUID, N.O.S.")
        status = "provisional"
    else:
        missing = missing_transport_inputs(assessment, props)
        has_evidence = any(c.classifications or c.h_codes
                           for c in assessment.components) or fp is not None
        if missing or not has_evidence:
            if not missing:
                missing = ["成分GHS分类与理化数据"]
            notes = ("待补充混合物试验数据：" + "、".join(missing)
                     + "；补充后重新计算，不会把未判定当作正式运输结论")
            return {"notes": notes, "status": "requires_input",
                    "packing_group": "待补充",
                    "pending_items": ["运输分类：" + notes],
                    "basis": basis, "assumptions": assumptions}
        notes = "已评估 Class 3/8/6.1/9 及现有物理危险性输入，未发现触发运输危险货物分类的判据"
        return {"un_number": "不适用（非危险货物）",
                "shipping_name": "不适用（非危险货物）",
                "hazard_class": "不适用", "packing_group": "不适用",
                "marine_pollutant": "否", "notes": notes,
                "status": "not_regulated", "basis": basis,
                "assumptions": assumptions}

    # Resolve table entry (Chinese name/class/PG) from bundled transport dataset
    table = _lookup_un(un_no, pg)
    if table:
        psn = table.get("name_cn") or psn or table.get("name_en") or ""
        if not main_class:
            main_class = table.get("hazard_class") or ""
        if not pg:
            pg = table.get("packing_group") or ""
    rows = retrieval_data.transport_for_un(str(un_no).replace("UN", "").strip().zfill(4))
    mode_info = _mode_summary(rows, transport_mode or "all", pg=pg)
    imdg_rows = [r for r in rows if r.get("mode") == "IMDG"
                 and (not pg or str(r.get("packing_group") or "").upper() == str(pg).upper())]
    if not imdg_rows:
        imdg_rows = [r for r in rows if r.get("mode") == "IMDG"]
    imdg_info = ("IMDG：%s 类，包装类别 %s" % (
        imdg_rows[0].get("hazard_class") or "-",
        imdg_rows[0].get("packing_group") or "-")) if imdg_rows else ""
    marine = "是" if classification.environmental or any(
        r.get("marine_pollutant") for r in rows) else "否"
    gb_row = _pick_mode_row(rows, "GB12268", pg)
    jt_row = _pick_mode_row(rows, "JTT617", pg)
    jt_pack_code = str(jt_row.get("packaging") or "").strip()
    jt_pack_text = jtt617_rules.packaging_instruction(jt_pack_code) or jt_pack_code
    if len(jt_pack_text) > 420:
        jt_pack_text = jt_pack_text[:420] + "…"
    if jt_pack_code and jt_pack_text and not jt_pack_text.upper().startswith(
            jt_pack_code.upper()):
        jt_pack_text = "%s；%s" % (jt_pack_code, jt_pack_text)
    jt_hazard_code = str(jt_row.get("hazard_id") or "").strip()
    jt_hazard_text = jtt617_rules.hazard_id_meaning(jt_hazard_code)
    jt_hazard_display = ("%s（%s）" % (jt_hazard_code, jt_hazard_text)
                         if jt_hazard_code and jt_hazard_text
                         else jt_hazard_code)
    jt_tunnel_code = str(jt_row.get("transport_category") or "").strip()
    jt_tunnel_text = jtt617_rules.tunnel_restriction(jt_tunnel_code)
    jt_tunnel_display = ("%s（%s）" % (jt_tunnel_code, jt_tunnel_text)
                         if jt_tunnel_code and jt_tunnel_text
                         else jt_tunnel_code)
    notes_parts = []
    if transport_mode and transport_mode != "all":
        notes_parts.append("运输方式：%s" % MODE_LABELS.get(
            transport_mode, transport_mode))
    if basis:
        notes_parts.append("；".join(basis))
    if assumptions:
        notes_parts.append("假设/待确认：" + "；".join(assumptions))
    if mode_info:
        notes_parts.append("条目信息：" + mode_info)
    if status != "confirmed":
        notes_parts.append("状态：%s（发布前人工复核）" % status)
    return {
        "un_number": un_no,
        "shipping_name": psn,
        "hazard_class": main_class,
        "sub_risk": sub_risk,
        "packing_group": pg or "无",
        "marine_pollutant": marine,
        "imdg": imdg_info,
        "notes": "；".join(p for p in notes_parts if p),
        "status": status,
        "basis": basis,
        "assumptions": assumptions,
        "pending_items": (["运输分类：" + "；".join(assumptions)]
                          if assumptions and status == "provisional" else []),
        "special_provisions": str(gb_row.get("special_provisions") or ""),
        "limited_quantity": str(gb_row.get("limited_quantity") or ""),
        "excepted_quantity": str(gb_row.get("excepted_quantity") or ""),
        "packaging": str(gb_row.get("packaging") or ""),
        "packing_method": str(gb_row.get("packaging") or ""),
        "special_packaging": str(gb_row.get("special_packaging") or ""),
        "tank": str(gb_row.get("tank") or ""),
        "tank_special": str(gb_row.get("tank_special") or ""),
        "jtt617_packaging": jt_pack_text,
        "jtt617_hazard_id": jt_hazard_display,
        "jtt617_tunnel_restriction": jt_tunnel_display,
    }
