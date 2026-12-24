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
            if it.get("pictogram_code"):
                it["pictograms"] = [it["pictogram_code"]]
            else:
                it["pictograms"] = list(roles.get("pictograms") or [])
        elif typ == "qr":
            it["qr_text"] = it.get("qr_text") or roles.get("qr_content") or ""
        out.append(it)
    return out


# ---------------------------------------------------------------------------
# Smart GB 15258 style auto layout (editor helper)
# ---------------------------------------------------------------------------
PICTOGRAM_CODES = ("GHS01", "GHS02", "GHS03", "GHS04", "GHS05",
                   "GHS06", "GHS07", "GHS08", "GHS09")
LAYOUT_ORDER = ("product_name", "signal_word", "pictogram", "transport_info",
                "h_statement", "p_statement", "ingredient_info",
                "supplier_info")


def _estimate_text_height(item, width_mm, font_pt, roles):
    text = str((roles or {}).get(item.get("role") or "") or "")
    if not text:
        text = str(item.get("custom_content") or item.get("text") or "")
    if not text:
        return max(5.0, font_pt * 0.55 + 2.0)
    char_mm = max(0.9, font_pt * 0.36)
    chars_per_line = max(4, int(width_mm / char_mm))
    lines = 0
    for segment in text.splitlines() or [""]:
        lines += max(1, -(-len(segment) // chars_per_line))
    line_h = font_pt * 0.3528 * 1.32
    return min(115.0, max(4.5, lines * line_h + 1.5))


def auto_layout(scene: Dict[str, Any], roles: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Reposition standard scene items inside the border with a clean flow."""
    out = copy.deepcopy(scene or {})
    canvas = out.get("canvas") or {}
    width = float(canvas.get("width_mm") or 100.0)
    height = float(canvas.get("height_mm") or 150.0)
    roles = roles or {}
    items = out.get("items") or []
    compact = width < 90 or height < 70
    pad = 3.0 if compact else 4.0
    content_w = max(10.0, width - 2 * pad)

    # border full page
    for it in items:
        if it.get("type") == "border":
            it.update({"x_mm": 0, "y_mm": 0, "width_mm": width,
                       "height_mm": height, "z": 0})
    by_role = {}
    pictos = []
    logo = None
    qr = None
    manual = []
    for it in items:
        typ = it.get("type")
        role = it.get("role") or ""
        if typ == "pictogram":
            pictos.append(it)
        elif typ == "logo":
            logo = it
        elif typ == "qr":
            qr = it
        elif typ == "text" and role in ("net_weight", "gross_weight",
                                         "production_date", "production_batch",
                                         "shelf_life", "net_content"):
            manual.append(it)
        elif typ == "text" and role:
            by_role.setdefault(role, it)

    # fixed footer reservation
    manual_h = 5.0 if compact else 6.0
    manual_gap = 0.5
    footer_h = len(manual) * (manual_h + manual_gap)
    qr_size = 16.0 if not compact else 12.0
    reserved_bottom = max(footer_h, qr_size if qr else 0) + pad + 1.0
    available = max(20.0, height - 2 * pad - reserved_bottom - 2.0)

    y = pad
    # product name + logo
    pname = by_role.get("product_name")
    logo_w = 22.0 if (logo and not compact) else (18.0 if logo else 0.0)
    if logo:
        lh = 12.0 if not compact else 9.0
        logo.update({"x_mm": width - pad - logo_w, "y_mm": y,
                     "width_mm": logo_w, "height_mm": lh})
    if pname:
        pfs = float(pname.get("font_size_pt") or (13 if not compact else 10))
        pfs = min(pfs, 15.0)
        ph = max(8.0, pfs * 0.5 + 3.5)
        pname.update({"x_mm": pad, "y_mm": y,
                      "width_mm": max(20.0, content_w - (logo_w + 2 if logo else 0)),
                      "height_mm": ph, "font_size_pt": pfs})
        y += ph + 1.0

    signal = by_role.get("signal_word")
    if signal:
        sfs = 16.0 if not compact else 11.0
        sh = max(7.0, sfs * 0.45 + 3.0)
        signal.update({"x_mm": pad, "y_mm": y, "width_mm": content_w,
                       "height_mm": sh, "font_size_pt": sfs, "bold": True})
        y += sh + 1.0

    # pictograms: lay out all pictogram items in rows
    if pictos:
        pic_h = 20.0 if not compact else 15.0
        cursor_x = pad
        row_y = y
        row_used = 0.0
        for pitem in pictos:
            gap = float(pitem.get("gap_mm") or 1.5)
            if pitem.get("pictogram_code"):
                w_item = min(pic_h, max(8.0, float(pitem.get("width_mm") or pic_h)))
                w_item = min(w_item, pic_h)
            else:
                w_item = content_w
            if cursor_x + w_item > width - pad + 0.01 and row_used > 0:
                row_y += pic_h + 1.0
                cursor_x = pad
                row_used = 0.0
            pitem.update({"x_mm": cursor_x, "y_mm": row_y,
                          "width_mm": w_item, "height_mm": pic_h})
            cursor_x += w_item + gap
            row_used = max(row_used, pic_h)
        y = row_y + row_used + 1.0

    transport = by_role.get("transport_info")
    if transport:
        th = 16.0 if not compact else 12.0
        transport.update({"x_mm": pad, "y_mm": y, "width_mm": content_w,
                          "height_mm": th})
        y += th + 1.0

    # Fit H / P / ingredient / supplier into remaining space.
    hl = by_role.get("h_statement")
    pl = by_role.get("p_statement")
    ing = by_role.get("ingredient_info")
    sup = by_role.get("supplier_info")
    manual_block = len(manual) > 0
    bottom_limit = height - pad - (reserved_bottom - pad)
    # keep a little space for supplier when it exists
    text_items = [x for x in (hl, pl, ing, sup) if x]
    if text_items:
        def heights(scale):
            hs = []
            for it in text_items:
                role = it.get("role")
                base = float(it.get("font_size_pt") or 8.5)
                fs = max(5.0, round(base * scale * 2) / 2)
                w = content_w
                if role == "supplier_info" and qr:
                    w = max(12.0, content_w - qr_size - 2)
                h = _estimate_text_height(it, w, fs, roles)
                hs.append((it, fs, w, h))
            return hs
        scale = 1.0
        for _ in range(8):
            laid = heights(scale)
            need = sum(h for _, _, _, h in laid) + 0.8 * max(0, len(laid) - 1)
            if y + need <= bottom_limit:
                break
            scale *= 0.88
        cur_y = y
        for it, fs, w, h in laid:
            max_h = max(5.0, bottom_limit - cur_y)
            h = min(h, max_h)
            it.update({"x_mm": pad, "y_mm": cur_y, "width_mm": w,
                       "height_mm": h, "font_size_pt": fs})
            cur_y += h + 0.8
        y = cur_y

    # QR bottom-right
    if qr:
        qy = height - pad - qr_size
        qr.update({"x_mm": width - pad - qr_size, "y_mm": qy,
                   "width_mm": qr_size, "height_mm": qr_size, "z": 10})
    # Manual fields at bottom-left, stacked upward from page bottom or after y
    if manual:
        start_y = max(y + 1.0, height - pad - footer_h)
        cur = start_y
        mw = max(20.0, content_w - (qr_size + 3 if qr else 0))
        for it in manual:
            it.update({"x_mm": pad, "y_mm": min(cur, height - pad - manual_h),
                       "width_mm": mw, "height_mm": manual_h,
                       "font_size_pt": 7.0 if compact else 7.5})
            cur += manual_h + manual_gap
    # clamp all items inside page
    for it in items:
        try:
            it["x_mm"] = max(0.0, min(width - 0.5, float(it.get("x_mm") or 0)))
            it["y_mm"] = max(0.0, min(height - 0.5, float(it.get("y_mm") or 0)))
            w = float(it.get("width_mm") or 10)
            h = float(it.get("height_mm") or 10)
            it["width_mm"] = max(1.0, min(w, width - it["x_mm"]))
            it["height_mm"] = max(1.0, min(h, height - it["y_mm"]))
        except (TypeError, ValueError):
            continue
    return out
