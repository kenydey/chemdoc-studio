# -*- coding: utf-8 -*-
"""MSDS review-center pure logic: version diff + structured sign-off checklist."""
from __future__ import annotations

from typing import Any, Dict, List, Optional


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "；".join(str(x) for x in value if str(x or "").strip())
    if isinstance(value, dict):
        return "；".join("%s: %s" % (k, v) for k, v in value.items())
    return str(value)


def _row_label(row: Any) -> str:
    if isinstance(row, (list, tuple)) and len(row) >= 2:
        return _text(row[0])
    if isinstance(row, dict):
        return _text(row.get("label") or row.get("name"))
    return ""


def _row_value(row: Any) -> Any:
    if isinstance(row, (list, tuple)) and len(row) >= 2:
        return row[1]
    if isinstance(row, dict):
        return row.get("value")
    return row


def flatten_sections(sections: Any) -> Dict[str, Dict[str, Any]]:
    """Flatten 16-section JSON into ordered {key: {label, value}}."""
    out: Dict[str, Dict[str, Any]] = {}
    if not isinstance(sections, list):
        return out
    for idx, sec in enumerate(sections):
        if not isinstance(sec, dict):
            continue
        number = sec.get("number") or (idx + 1)
        title = _text(sec.get("title"))
        base = "%02d %s" % (int(number), title)
        rows = sec.get("rows") or []
        for r_idx, row in enumerate(rows):
            label = _row_label(row)
            value = _text(_row_value(row))
            if not label and not value:
                continue
            key = "%s|rows|%s|%s" % (base, label or r_idx, r_idx)
            out[key] = {"section": base, "field": label or ("行 %d" % (r_idx + 1)),
                        "value": value}
        for b_idx, block in enumerate(sec.get("blocks") or []):
            if not isinstance(block, dict):
                continue
            btype = block.get("type") or "block"
            for r_idx, row in enumerate(block.get("rows") or []):
                label = _row_label(row)
                value = _text(_row_value(row))
                if not label and not value:
                    continue
                key = "%s|%s|%s|%s" % (base, btype, label or r_idx, r_idx)
                out[key] = {"section": base,
                            "field": "%s / %s" % (btype, label or ("行 %d" % (r_idx + 1))),
                            "value": value}
    return out


def _label_summary(assessment: Any) -> Dict[str, str]:
    assessment = assessment or {}
    label = assessment.get("label") or {}
    classes = label.get("classifications") or label.get("classification_texts")
    if not classes:
        classes = [h.get("name") for h in assessment.get("hazards") or []
                   if isinstance(h, dict) and h.get("name")]
    return {
        "GHS 分类": _text(classes),
        "信号词": _text(label.get("signal_word")),
        "H 语句": _text(label.get("h_codes")),
        "P 语句": _text(label.get("p_codes")),
        "象形图": _text(label.get("pictograms")),
    }


def _transport_summary(assessment: Any) -> Dict[str, str]:
    t = (assessment or {}).get("transport") or {}
    return {
        "UN 编号": _text(t.get("un_number")),
        "运输品名": _text(t.get("shipping_name")),
        "运输类别": _text(t.get("hazard_class")),
        "包装类别": _text(t.get("packing_group")),
        "运输状态": _text(t.get("status")),
    }


def compare_documents(old: Dict[str, Any], new: Dict[str, Any]) -> List[Dict[str, str]]:
    """Compare two MSDS snapshots (sections, assessment, formula lines).

    old/new: {sections, assessment, formula_lines, version}
    """
    changes: List[Dict[str, str]] = []

    def add(section, field, old_val, new_val, kind):
        changes.append({
            "section": section, "field": field,
            "old": _text(old_val), "new": _text(new_val), "kind": kind,
        })

    old_flat = flatten_sections((old or {}).get("sections"))
    new_flat = flatten_sections((new or {}).get("sections"))
    keys = list(old_flat.keys()) + [k for k in new_flat if k not in old_flat]
    for key in keys:
        ov = old_flat.get(key)
        nv = new_flat.get(key)
        if ov and nv:
            if ov["value"] != nv["value"]:
                add(nv["section"], nv["field"], ov["value"], nv["value"], "changed")
        elif nv:
            add(nv["section"], nv["field"], "", nv["value"], "added")
        else:
            add(ov["section"], ov["field"], ov["value"], "", "removed")

    old_a = _label_summary((old or {}).get("assessment"))
    new_a = _label_summary((new or {}).get("assessment"))
    for field, new_val in new_a.items():
        old_val = old_a.get(field, "")
        if old_val != new_val:
            add("分类与标签要素", field, old_val, new_val, "changed")
    old_t = _transport_summary((old or {}).get("assessment"))
    new_t = _transport_summary((new or {}).get("assessment"))
    for field, new_val in new_t.items():
        old_val = old_t.get(field, "")
        if old_val != new_val:
            add("运输信息", field, old_val, new_val, "changed")

    def _lines_map(lines):
        out = {}
        for idx, line in enumerate(lines or []):
            if not isinstance(line, dict):
                continue
            key = (line.get("cas_number") or line.get("substance_name_zh")
                   or line.get("raw_product_id") or idx)
            out[str(key)] = "；".join(str(x) for x in (
                line.get("substance_name_zh") or line.get("substance_name_en") or "",
                line.get("cas_number") or "",
                ("%g%%" % float(line.get("percent") or 0)),) if str(x).strip())
        return out

    old_f = _lines_map((old or {}).get("formula_lines"))
    new_f = _lines_map((new or {}).get("formula_lines"))
    for key in list(old_f.keys()) + [k for k in new_f if k not in old_f]:
        ov = old_f.get(key)
        nv = new_f.get(key)
        if ov and nv:
            if ov != nv:
                add("配方成分", nv.split("；")[0], ov, nv, "changed")
        elif nv:
            add("配方成分", nv.split("；")[0], "", nv, "added")
        else:
            add("配方成分", ov.split("；")[0], ov, "", "removed")
    return changes


def build_checklist(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Structured sign-off checklist from MSDS data (pure logic).

    status: ok | warn | error. error blocks sign-off; warn needs ack.
    """
    data = data or {}
    items: List[Dict[str, Any]] = []

    def add(key, label, status, detail):
        items.append({"key": key, "label": label, "status": status,
                      "detail": detail or ""})

    # 1 formula completeness
    formula_count = int(data.get("formula_line_count") or 0)
    unlinked = int(data.get("formula_unlinked_count") or 0)
    total = data.get("formula_total")
    try:
        total_ok = abs(float(total) - 100.0) <= 0.1
    except (TypeError, ValueError):
        total_ok = False
    if formula_count == 0:
        add("formula", "配方完整性", "error", "没有配方行，无法判定成分与百分比。")
    elif unlinked:
        add("formula", "配方原料关联", "error",
            "%d 个配方行尚未关联原料产品，发布前必须关联。" % unlinked)
    elif not total_ok:
        add("formula", "配方百分比合计", "error",
            "配方合计为 %s%%，应为 100%%（允许 ±0.1%%）。" % total)
    else:
        add("formula", "配方完整性", "ok",
            "配方 %d 行，合计 100%%，原料产品均已关联。" % formula_count)

    # 2 formula version snapshot
    if data.get("formula_version"):
        detail = "已关联配方版本 %s。" % data.get("formula_version")
        if data.get("formula_version_mismatch"):
            add("formula_version", "配方版本快照", "warn",
                detail + "当前配方指纹与快照不一致，请先保存新配方版本。")
        else:
            add("formula_version", "配方版本快照", "ok", detail)
    else:
        add("formula_version", "配方版本快照", "warn",
            "该 MSDS 没有关联配方版本快照；建议重新生成或补保存配方版本以便追溯。")

    # 3 classification input
    if data.get("input_valid") is False:
        add("classification_input", "分类输入有效性", "error",
            "分类输入无效（成分百分比/合计问题），请修正配方后重新生成。")
    else:
        add("classification_input", "分类输入有效性", "ok",
            "分类输入有效，GHS 引擎已生成分类结果。")

    # 4 consistency check
    errors = list(data.get("consistency_errors") or [])
    warnings = list(data.get("consistency_warnings") or [])
    if errors:
        add("consistency", "一致性检查", "error",
            "存在 %d 个阻断错误：%s" % (len(errors), "；".join(errors[:3])))
    elif warnings:
        add("consistency", "一致性检查", "warn",
            "存在 %d 个警告：%s" % (len(warnings), "；".join(warnings[:3])))
    else:
        add("consistency", "一致性检查", "ok",
            "分类、标签要素、运输与章节一致性检查通过。")

    # 5 pending items
    pending = list(data.get("pending_items") or [])
    if pending:
        add("pending", "待确认项", "warn",
            "有 %d 项待确认/数据缺口：%s"
            % (len(pending), "；".join(str(x) for x in pending[:3])))
    else:
        add("pending", "待确认项", "ok", "无待确认项。")

    # 6 retrieval review
    if data.get("retrieval_summary_present") and not data.get("retrieval_reviewed"):
        add("retrieval_review", "自动检索结果确认", "warn",
            "自动检索结果尚未确认；请在自动检索向导中勾选核对，或在此确认。")
    else:
        add("retrieval_review", "自动检索结果确认", "ok",
            "自动检索结果已确认或本次生成未依赖自动检索结果。")

    # 7 transport status
    transport = data.get("transport") or {}
    transport_pending = list(transport.get("pending_items") or [])
    t_status = str(transport.get("status") or "").strip()
    t_note = str(transport.get("notes") or "").strip()
    if transport_pending or ("待确认" in t_status) or ("待人工" in t_status):
        add("transport", "运输分类状态", "warn",
            "运输分类存在待确认项：%s"
            % "；".join(str(x) for x in transport_pending[:3] or [t_status or t_note])[:300])
    elif not transport.get("un_number") and not transport.get("hazard_class"):
        add("transport", "运输分类状态", "ok",
            "当前未给出运输危险类别（按非危险或信息不足处理，发布前请确认）。")
    else:
        add("transport", "运输分类状态", "ok",
            "运输信息：%s / %s / %s"
            % (transport.get("un_number") or "-",
               transport.get("hazard_class") or "-",
               transport.get("packing_group") or "-"))

    # 8 measured-data evidence
    if data.get("has_mixture_tests"):
        missing = list(data.get("evidence_missing") or [])
        if missing:
            add("evidence", "混合物试验证据链", "warn",
                "使用了混合物实测/试验数据，但缺少证据字段：%s" % "、".join(missing))
        else:
            add("evidence", "混合物试验证据链", "ok",
                "已记录试验数据来源、方法、日期和报告编号。")
    else:
        add("evidence", "混合物试验证据链", "ok",
            "未填写混合物实测/试验数据，分类按成分数据和规则推定。")

    # 9 H/P / label elements
    if data.get("h_codes") and not data.get("signal_word"):
        add("label_elements", "标签要素完整性", "error",
            "存在 H 语句但缺少信号词。")
    elif data.get("h_codes") and not data.get("pictograms"):
        add("label_elements", "标签要素完整性", "warn",
            "存在 H 语句但没有象形图，请确认是否适用。")
    else:
        add("label_elements", "标签要素完整性", "ok",
            "信号词、H/P 说明和象形图要素已生成。")

    for seq, item in enumerate(items, start=1):
        item["sequence"] = seq * 10
    return items


def checklist_summary(items: List[Dict[str, Any]]) -> Dict[str, int]:
    out = {"ok": 0, "warn": 0, "error": 0}
    for item in items or []:
        status = item.get("status")
        if status in out:
            out[status] += 1
    return out
