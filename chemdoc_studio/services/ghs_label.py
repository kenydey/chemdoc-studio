# -*- coding: utf-8 -*-
"""GHS label template + label data assembly (plan sec. 13, batch 3.5).

Pure logic, no Odoo imports, standalone-testable.

Hard rule (plan 13.1): label content comes ONLY from a *published*
MSDS. build_label_data refuses anything else, so a label can never
drift from the SDS that customers receive.
"""
import re

from . import hp_statements
from . import ghs_label_scene

# Common label-paper presets: key -> (width_mm, height_mm)
SIZE_PRESETS = {
    "100x150": (100, 150),
    "100x100": (100, 100),
    "80x50": (80, 50),
    "70x50": (70, 50),
    "50x30": (50, 30),
    "a4": (210, 297),
    "custom": (None, None),
}

LAYOUTS = ("standard", "small", "transport")
LANGS = ("zh_CN", "en_US", "bilingual")
FONT_SIZES = ("small", "medium", "large")

# Element switches a template can toggle (plan 13.1).
ELEMENTS = (
    "pictograms", "signal_word", "h_statements", "p_statements",
    "components", "supplier", "qr_code", "logo", "lot_number",
    "production_date", "net_content",
)

# Small labels cannot carry the full P-statement block legibly; cap the
# lines and say so on the label instead of shrinking into unreadability.
SMALL_MAX_P_LINES = 6
SMALL_MAX_H_LINES = 6

SIGNAL_EN = {"危险": "Danger", "警告": "Warning"}


def validate_template(template):
    """Return a list of error strings ([] = valid)."""
    errors = []
    layout = template.get("layout") or "standard"
    if layout not in LAYOUTS:
        errors.append("unknown layout: %s" % layout)
    lang = template.get("lang") or "zh_CN"
    if lang not in LANGS:
        errors.append("unknown lang: %s" % lang)
    if (template.get("font_size") or "medium") not in FONT_SIZES:
        errors.append("unknown font size: %s" % template.get("font_size"))
    preset = template.get("size_preset") or "100x150"
    if preset not in SIZE_PRESETS:
        errors.append("unknown size preset: %s" % preset)
    width, height = resolve_size(template)
    if not width or not height:
        errors.append("label width/height (mm) are required")
    elif width < 20 or height < 15:
        errors.append("label too small: %sx%s mm (min 20x15)"
                      % (width, height))
    elif width > 320 or height > 450:
        errors.append("label too large: %sx%s mm (max 320x450)"
                      % (width, height))
    if layout == "small" and width and width >= 100:
        errors.append("small layout is for labels narrower than 100 mm; "
                      "use the standard layout")
    elements = template.get("elements") or {}
    unknown = set(elements) - set(ELEMENTS)
    if unknown:
        errors.append("unknown label elements: %s"
                      % ", ".join(sorted(unknown)))
    if not any(elements.get(name, True) for name in
               ("pictograms", "signal_word", "h_statements")):
        errors.append("a GHS label must show at least one of pictograms / "
                      "signal word / H statements")
    return errors


def resolve_size(template):
    """(width_mm, height_mm): explicit size wins, else the preset."""
    width = template.get("width_mm") or None
    height = template.get("height_mm") or None
    preset_w, preset_h = SIZE_PRESETS.get(
        template.get("size_preset") or "100x150", (None, None))
    return (width or preset_w, height or preset_h)


def msds_lang_for_template(template):
    """MSDS language whose published version the label is sourced from.

    Bilingual labels are sourced from the Chinese published MSDS (the
    GB 30000 master); English H/P texts come from the bundled EN
    statement library, same source as the English MSDS.
    """
    return "en_US" if (template.get("lang") == "en_US") else "zh_CN"


def _label_block(classification):
    return (classification or {}).get("label") or {}


def build_label_data(product, msds, template, lot=None, company=None,
                     copies=1):
    """Assemble one label's render data from a published MSDS.

    product: {name, cas_number, net_content, qr_content}
    msds:    {state, version, lang, classification (assessment dict),
              components [{name_zh, name_en, cas, percent}]}
    template:{layout, lang, elements{}, ...}
    lot:     {name, production_date} or None
    company: {name, address, phone, emergency_phone}
    Raises ValueError when the MSDS is not published (hard rule).
    """
    if not msds or msds.get("state") != "published":
        raise ValueError(
            "GHS labels can only be printed from a published MSDS; "
            "publish the MSDS first (label/SDS consistency, plan 13.1).")
    errors = validate_template(template)
    if errors:
        raise ValueError("Invalid label template: " + "; ".join(errors))
    if copies < 1:
        raise ValueError("copies must be >= 1")

    elements = {name: True for name in ELEMENTS}
    elements.update(template.get("elements") or {})
    layout = template.get("layout") or "standard"
    lang = template.get("lang") or "zh_CN"
    label = _label_block(msds.get("classification"))
    signal_zh = label.get("signal_word") or ""

    def statements(codes, for_lang):
        return hp_statements.expand_codes(codes, lang=for_lang)

    h_zh = statements(label.get("h_codes"), "zh_CN")
    p_zh = statements(label.get("p_codes"), "zh_CN")
    h_en = statements(label.get("h_codes"), "en_US")
    p_en = statements(label.get("p_codes"), "en_US")

    truncated = False
    if layout == "small":
        if len(h_zh) > SMALL_MAX_H_LINES or len(p_zh) > SMALL_MAX_P_LINES:
            truncated = True
        h_zh, p_zh = h_zh[:SMALL_MAX_H_LINES], p_zh[:SMALL_MAX_P_LINES]
        h_en, p_en = h_en[:SMALL_MAX_H_LINES], p_en[:SMALL_MAX_P_LINES]

    components = []
    if elements["components"]:
        for comp in msds.get("components") or []:
            components.append({
                "name": comp.get("name_zh") or comp.get("name_en") or "",
                "name_en": comp.get("name_en") or "",
                "cas": comp.get("cas") or "",
                "percent": comp.get("percent"),
            })

    transport = (msds.get("classification") or {}).get("transport") or {}
    width, height = resolve_size(template)
    data = {
        "product_name": product.get("name") or "",
        "cas_number": product.get("cas_number") or "",
        "msds_version": msds.get("version"),
        "msds_lang": msds.get("lang") or "zh_CN",
        "layout": layout,
        "lang": lang,
        "width_mm": width,
        "height_mm": height,
        "font_size": template.get("font_size") or "medium",
        "elements": elements,
        "pictograms": list(label.get("pictograms") or [])
        if elements["pictograms"] else [],
        "signal_word": signal_zh if elements["signal_word"] else "",
        "signal_word_en": SIGNAL_EN.get(signal_zh, "")
        if elements["signal_word"] else "",
        "classifications": list(label.get("classification_texts") or []),
        "h_statements": h_zh if elements["h_statements"] else [],
        "p_statements": p_zh if elements["p_statements"] else [],
        "h_statements_en": h_en if elements["h_statements"] else [],
        "p_statements_en": p_en if elements["p_statements"] else [],
        "statements_truncated": truncated,
        "components": components,
        "supplier": dict(company or {}) if elements["supplier"] else {},
        "lot_number": (lot or {}).get("name") or ""
        if elements["lot_number"] else "",
        "production_date": (lot or {}).get("production_date") or ""
        if elements["production_date"] else "",
        "net_content": product.get("net_content") or ""
        if elements["net_content"] else "",
        "qr_content": product.get("qr_content") or ""
        if elements["qr_code"] else "",
        "transport": transport if layout == "transport" else {},
        "copies": copies,
    }
    return data


def expand_copies(label_data_list):
    """Repeat each label dict `copies` times for the report loop."""
    pages = []
    for data in label_data_list or []:
        pages.extend([data] * max(1, int(data.get("copies") or 1)))
    return pages


# ---------------------------------------------------------------------------
# Stage 4: role-based label data for the WYSIWYG scene designer
# ---------------------------------------------------------------------------
def _section_rows(sections, number):
    if isinstance(sections, list) and len(sections) >= number:
        sec = sections[number - 1] or {}
        return sec.get("rows") or []
    if isinstance(sections, dict):
        sec = sections.get("section%s" % number) or sections.get(str(number)) or {}
        if isinstance(sec, list):
            return sec
        return sec.get("rows") or []
    return []


def _row_value(sections, number, keywords):
    for row in _section_rows(sections, number):
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            continue
        label = str(row[0] or "").strip().replace("：", "").replace(":", "")
        if any(k in label for k in keywords):
            return str(row[1] or "").strip()
    return ""


def _select_hp_lines(label, lang):
    codes_h = list(label.get("h_codes") or [])
    codes_p = list(label.get("p_codes") or [])

    def _code(line):
        m = re.match(r"([HP]\d+[A-Za-z]*)", str(line or ""))
        return m.group(1) if m else ""

    def _take(codes, for_lang, limit, is_h=True):
        lines = hp_statements.expand_codes(codes, lang=for_lang)
        if is_h:
            lines = sorted(
                lines, key=lambda x: (ghs_label_scene.H_CODE_SEVERITY.get(
                    _code(x), 0), _code(x)), reverse=True)
        else:
            lines = sorted(lines, key=lambda x: (len(x), x))
        return lines[:limit]

    if lang == "en_US":
        h = _take(codes_h, "en_US", 5, True)
        p = _take(codes_p, "en_US", 5, False)
    elif lang == "bilingual":
        h = _take(codes_h, "zh_CN", 5, True) + _take(codes_h, "en_US", 5, True)
        p = _take(codes_p, "zh_CN", 5, False) + _take(codes_p, "en_US", 5, False)
    else:
        h = _take(codes_h, "zh_CN", 5, True)
        p = _take(codes_p, "zh_CN", 5, False)
    return h, p


def build_label_roles(product, msds, template=None, lot=None, company=None,
                      manual=None):
    """Return role -> text values for the scene label designer.

    product: {name, cas_number, net_content, qr_content}
    msds: {state, version, lang, classification, sections, components}
    template: {lang, layout, ...}
    lot: {name, production_date}
    company: {name, address, phone, email, emergency_phone}
    manual: {net_weight, gross_weight, production_date, production_batch,
             shelf_life, net_content}
    """
    template = template or {}
    product = product or {}
    msds = msds or {}
    manual = manual or {}
    lot = lot or {}
    company = company or {}
    lang = template.get("lang") or "zh_CN"
    classification = msds.get("classification") or {}
    label = classification.get("label") or {}
    signal_zh = label.get("signal_word") or ""
    signal_en = SIGNAL_EN.get(signal_zh, "")
    if lang == "en_US":
        signal = signal_en
    elif lang == "bilingual":
        signal = ("%s / %s" % (signal_zh, signal_en)).strip(" /")
    else:
        signal = signal_zh
    h_lines, p_lines = _select_hp_lines(label, lang)
    sections = msds.get("sections") or []
    storage = _row_value(sections, 7, ("储存",))
    disposal = _row_value(sections, 13, ("废弃处置前应参阅法规", "废弃"))
    supplier_lines = [str(x).strip() for x in (
        company.get("name"), company.get("address"), company.get("phone"),
        company.get("email")) if str(x or "").strip()]
    components = []
    for comp in msds.get("components") or []:
        name = (comp.get("name_en") if lang == "en_US"
                else comp.get("name_zh")) or comp.get("name") or ""
        conc = comp.get("percent") or comp.get("concentration") or ""
        try:
            conc_txt = ("%g%%" % float(conc)) if str(conc).strip() else ""
        except (TypeError, ValueError):
            conc_txt = str(conc)
        if name:
            components.append("%s %s" % (name, conc_txt))
    ingredient_info = "  ".join(components[:5])
    batch = (manual.get("production_batch") or lot.get("name") or "")
    prod_date = (manual.get("production_date")
                 or lot.get("production_date") or "")
    net_content = (manual.get("net_content")
                   or product.get("net_content") or "")
    qr_content = (product.get("qr_content") or
                  "product:%s;msds:v%s;batch:%s;date:%s" % (
                      product.get("name") or product.get("default_code") or "",
                      msds.get("version") or "", batch, prod_date))
    pictograms = list(label.get("pictograms") or [])
    roles = {
        "product_name": product.get("name") or "",
        "cas_number": product.get("cas_number") or "",
        "signal_word": signal,
        "h_statement": "\n".join(h_lines),
        "p_statement": "\n".join(p_lines),
        "storage": storage or "",
        "disposal": disposal or "",
        "supplier_info": "\n".join(supplier_lines),
        "ingredient_info": ingredient_info,
        "net_weight": manual.get("net_weight") or "",
        "gross_weight": manual.get("gross_weight") or "",
        "production_date": str(prod_date or ""),
        "production_batch": batch,
        "shelf_life": manual.get("shelf_life") or "",
        "net_content": str(net_content or ""),
        "qr_content": qr_content,
        "pictograms": pictograms,
        "msds_version": msds.get("version"),
        "classification_text": "；".join(label.get("classification_texts") or []),
    }
    return roles
