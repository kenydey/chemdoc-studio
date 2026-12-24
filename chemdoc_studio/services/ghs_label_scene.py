# -*- coding: utf-8 -*-
"""GHS label scene model (ported design from MSDS-Generator label_designer).

Pure service: default GB 15258 style layout, scene validation, role resolution.
Scene JSON is shared by the Odoo web designer and QWeb PDF rendering.
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

ROLE_LABELS = {
    "product_name": "产品名称",
    "signal_word": "信号词",
    "h_statement": "危险性说明(H)",
    "p_statement": "防范说明(P)",
    "storage": "储存",
    "disposal": "废弃处置",
    "supplier_info": "供应商信息",
    "ingredient_info": "成分信息",
    "net_weight": "净重",
    "gross_weight": "毛重",
    "production_date": "生产日期",
    "production_batch": "生产批号",
    "shelf_life": "保质期",
    "net_content": "净含量",
    "qr_content": "二维码",
    "free_text": "自由文本",
}

H_CODE_SEVERITY = {
    "H200": 4, "H201": 4, "H202": 4, "H203": 4, "H204": 3, "H205": 4,
    "H220": 4, "H221": 3, "H222": 4, "H223": 3, "H224": 4, "H225": 3,
    "H226": 2, "H228": 3, "H229": 3, "H240": 4, "H241": 4, "H242": 3,
    "H250": 4, "H251": 3, "H252": 2, "H260": 4, "H261": 3, "H270": 4,
    "H271": 4, "H272": 3, "H280": 3, "H281": 3, "H290": 2, "H300": 4,
    "H301": 3, "H302": 2, "H304": 4, "H310": 4, "H311": 3, "H312": 2,
    "H314": 4, "H315": 2, "H317": 3, "H318": 4, "H319": 2, "H330": 4,
    "H331": 3, "H332": 2, "H334": 3, "H335": 2, "H336": 2, "H340": 4,
    "H341": 3, "H350": 4, "H350i": 4, "H351": 3, "H360": 4, "H361": 3,
    "H370": 4, "H371": 3, "H372": 3, "H373": 2, "H400": 3, "H410": 3,
    "H411": 2, "H412": 2, "H413": 1, "H420": 2,
}

ITEM_TYPES = ("text", "pictogram", "logo", "qr", "image", "divider", "border")


def _item(typ: str, **kwargs) -> Dict[str, Any]:
    base = {
        "id": kwargs.pop("id", "item_%s" % abs(hash((typ, str(kwargs))))),
        "type": typ,
        "x_mm": 0.0, "y_mm": 0.0, "width_mm": 10.0, "height_mm": 10.0,
        "visible": True, "z": 10,
    }
    if typ == "text":
        base.update({
            "role": "", "text": "", "custom_content": None,
            "font_family": "Noto Sans CJK SC", "font_size_pt": 9,
            "bold": False, "color": "#000000", "align": "left",
            "show_role_label": False, "white_space": "pre-wrap",
        })
    elif typ == "pictogram":
        base.update({"role": "pictograms", "gap_mm": 1.5})
    elif typ == "qr":
        base.update({"qr_text": "", "role": "qr_content"})
    elif typ == "logo":
        base.update({"role": "logo"})
    elif typ == "image":
        base.update({"src": ""})
    elif typ == "divider":
        base.update({"orientation": "horizontal", "thickness_mm": 0.4,
                     "color": "#000000"})
    elif typ == "border":
        base.update({"border_width_mm": 0.8, "color": "#000000",
                     "line_style": "solid"})
    base.update(kwargs)
    return base


def default_scene(width_mm: float, height_mm: float,
                  template: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Build a sensible GB 15258 style default scene for legacy templates."""
    template = template or {}
    elements = template.get("elements") or {}
    layout = template.get("layout") or "standard"
    width = float(width_mm or 100.0)
    height = float(height_mm or 150.0)
    compact = width < 90 or height < 70
    pad = 3.0 if compact else 4.0
    content_w = max(10.0, width - 2 * pad)
    items: List[Dict[str, Any]] = []
    seq = [0]

    def add(typ, **kw):
        seq[0] += 1
        kw.setdefault("id", "item_%d" % seq[0])
        items.append(_item(typ, **kw))

    add("border", x_mm=0, y_mm=0, width_mm=width, height_mm=height,
        z=0, border_width_mm=0.8)
    y = pad
    logo_on = elements.get("logo", True) and not compact
    add("text", role="product_name", x_mm=pad, y_mm=y,
        width_mm=content_w - (24 if logo_on else 0), height_mm=9,
        font_size_pt=13 if not compact else 10, bold=True, z=10)
    if logo_on:
        add("logo", x_mm=width - pad - 22, y_mm=y, width_mm=22,
            height_mm=12, z=10)
    y += 10

    if elements.get("signal_word", True):
        add("text", role="signal_word", x_mm=pad, y_mm=y,
            width_mm=content_w, height_mm=8,
            font_size_pt=16 if not compact else 11, bold=True, z=10)
        y += 8
    if elements.get("pictograms", True):
        pic_h = 16.0 if compact else 20.0
        add("pictogram", x_mm=pad, y_mm=y,
            width_mm=content_w, height_mm=pic_h, z=10)
        y += pic_h + 1
    if layout == "transport":
        add("text", role="transport_info", x_mm=pad, y_mm=y,
            width_mm=content_w, height_mm=16, font_size_pt=8, z=10)
        y += 17
    if elements.get("h_statements", True):
        h = 16.0 if compact else 27.0
        add("text", role="h_statement", x_mm=pad, y_mm=y,
            width_mm=content_w, height_mm=h,
            font_size_pt=7 if compact else 8.5, z=10)
        y += h + 0.5
    if elements.get("p_statements", True):
        h = 14.0 if compact else 37.0
        add("text", role="p_statement", x_mm=pad, y_mm=y,
            width_mm=content_w, height_mm=h,
            font_size_pt=6.5 if compact else 8, z=10)
        y += h + 0.5
    if elements.get("components", True) and not compact:
        add("text", role="ingredient_info", x_mm=pad, y_mm=y,
            width_mm=content_w, height_mm=12, font_size_pt=7.5, z=10)
        y += 12
    if elements.get("supplier", True):
        h = 12.0 if not compact else 9.0
        add("text", role="supplier_info", x_mm=pad, y_mm=y,
            width_mm=content_w - 20, height_mm=h,
            font_size_pt=7.5 if not compact else 6.5, z=10)
        y += h
    if elements.get("qr_code", True):
        add("qr", x_mm=width - pad - 16, y_mm=height - pad - 16,
            width_mm=16, height_mm=16, z=10)
    manual_y = max(y, height - pad - 14)
    if elements.get("lot_number", True):
        add("text", role="production_batch", x_mm=pad, y_mm=manual_y,
            width_mm=content_w * 0.55, height_mm=4.5, font_size_pt=7, z=10)
        manual_y += 4.5
    if elements.get("production_date", True):
        add("text", role="production_date", x_mm=pad, y_mm=manual_y,
            width_mm=content_w * 0.55, height_mm=4.5, font_size_pt=7, z=10)
        manual_y += 4.5
    if elements.get("net_content", True):
        add("text", role="net_content", x_mm=pad, y_mm=manual_y,
            width_mm=content_w * 0.55, height_mm=4.5, font_size_pt=7, z=10)
    return {"version": 1, "canvas": {"width_mm": width, "height_mm": height},
            "items": items}


def validate_scene(scene: Dict[str, Any]) -> List[str]:
    errors = []
    if not isinstance(scene, dict):
        return ["scene is not a JSON object"]
    canvas = scene.get("canvas") or {}
    w = canvas.get("width_mm") or 0
    h = canvas.get("height_mm") or 0
    if not (20 <= float(w or 0) <= 320):
        errors.append("canvas width must be 20..320 mm")
    if not (15 <= float(h or 0) <= 450):
        errors.append("canvas height must be 15..450 mm")
    items = scene.get("items")
    if not isinstance(items, list) or not items:
        errors.append("scene must contain items")
        return errors
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append("item %d is not an object" % idx)
            continue
        if item.get("type") not in ITEM_TYPES:
            errors.append("item %d has unknown type %s"
                          % (idx, item.get("type")))
        for key in ("x_mm", "y_mm", "width_mm", "height_mm"):
            try:
                float(item.get(key) or 0)
            except (TypeError, ValueError):
                errors.append("item %d invalid %s" % (idx, key))
    return errors


def normalize_scene(scene: Optional[Dict[str, Any]],
                    width_mm: float, height_mm: float) -> Dict[str, Any]:
    if not isinstance(scene, dict) or not scene.get("items"):
        return default_scene(width_mm, height_mm)
    out = copy.deepcopy(scene)
    out.setdefault("version", 1)
    out["canvas"] = {"width_mm": float(width_mm or 100),
                     "height_mm": float(height_mm or 150)}
    for idx, item in enumerate(out.get("items") or []):
        item.setdefault("id", "item_%d" % (idx + 1))
        item.setdefault("visible", True)
        item.setdefault("z", 10)
    return out


def resolve_items(scene: Dict[str, Any],
                  roles: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return items with display values resolved from label roles."""
    out = []
    roles = roles or {}
    for item in (scene or {}).get("items") or []:
        it = copy.deepcopy(item)
        if not it.get("visible", True):
            continue
        typ = it.get("type")
        if typ == "text":
            role = it.get("role") or ""
            if it.get("custom_content") not in (None, ""):
                text = str(it.get("custom_content"))
            elif role == "free_text":
                text = str(it.get("text") or "")
            else:
                text = str(roles.get(role) or "")
            if it.get("show_role_label") and role and role != "free_text":
                label = ROLE_LABELS.get(role)
                if label:
                    text = "【%s】%s" % (label, text)
            it["display_text"] = text
        elif typ == "pictogram":
            it["pictograms"] = list(roles.get("pictograms") or [])
        elif typ == "qr":
            it["qr_text"] = it.get("qr_text") or roles.get("qr_content") or ""
        out.append(it)
    return out
