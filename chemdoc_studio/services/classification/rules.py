# -*- coding: utf-8 -*-
"""分类解析、GHS 标签元数据和 H/P 代码规则。

本模块只做纯规则转换，不访问网络、不写文件。规则集中在这里，避免
pictogram / regulator / auto-fill 各自维护一套相互矛盾的映射。
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# H/P 代码规范化
# ---------------------------------------------------------------------------
_H_RE = re.compile(r"(?:EUH|H)\d{3,4}[A-Za-z]*", re.IGNORECASE)
_P_RE = re.compile(r"P\d{3}(?:\s*\+\s*P\d{3})*(?:\s*\[\s*\+\s*P\d{3}\s*\])?", re.IGNORECASE)
_H_SPLIT_RE = re.compile(r"^(H\d{3,4})([A-Za-z]*)$", re.IGNORECASE)


def normalize_h_code(raw: Any) -> str:
    """规范化 H 代码但保留 Fd/Df/fd/i 等有意义的字母后缀。"""
    s = str(raw or "").strip()
    if not s:
        return ""
    parts: List[str] = []
    for part in re.split(r"\s*\+\s*", s):
        part = part.strip()
        if not part:
            continue
        m = _H_SPLIT_RE.match(part)
        if not m:
            parts.append(part.upper())
            continue
        prefix = m.group(1).upper()
        suffix = m.group(2)
        # GHS 后缀有大小写语义：H360Fd != H360FD，H350i != H350I。
        # 仅对显式全小写的常见后缀做保守归一化，其余原样保留。
        if suffix in ("fd",):
            suffix = "fd"
        parts.append(prefix + suffix)
    return "+".join(parts)


def extract_h_codes(value: Any) -> List[str]:
    """从列表或文本中提取去重保序的 H/EUH 代码。"""
    if value is None:
        return []
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, (list, tuple, set)):
        items = list(value)
    else:
        items = [str(value)]
    out: List[str] = []
    seen = set()
    for item in items:
        text = str(item or "")
        matches = _H_RE.findall(text)
        if not matches and re.fullmatch(r"\s*(?:EUH|H)\d{3,4}[A-Za-z]*\s*", text, re.I):
            matches = [text.strip()]
        for m in matches:
            code = normalize_h_code(m)
            if code and code not in seen:
                seen.add(code)
                out.append(code)
    return out


def extract_p_codes(value: Any) -> List[str]:
    if value is None:
        return []
    items = [value] if isinstance(value, str) else list(value) if isinstance(value, (list, tuple, set)) else [value]
    out: List[str] = []
    seen = set()
    for item in items:
        text = str(item or "")
        for m in _P_RE.findall(text):
            code = re.sub(r"\s*\+\s*", "+", m.strip()).upper().replace(" ", "")
            if code and code not in seen:
                seen.add(code)
                out.append(code)
    return out


# ---------------------------------------------------------------------------
# 解析“危险类别 - 类别 X”字符串
# ---------------------------------------------------------------------------
_CATEGORY_RE = re.compile(
    r"(?:category|cat\.?|类别|类型)\s*([0-9][A-Za-z]?|[A-D])\b",
    re.IGNORECASE,
)


def _category_from(text: str, after: Optional[str] = None) -> str:
    if after:
        m = re.search(r"(?:" + after + r")\s*[-:：,]?\s*([0-9][A-Za-z]?|[A-D])\b", text, re.I)
        if m:
            return m.group(1).upper()
    m = _CATEGORY_RE.search(text)
    if m:
        return m.group(1).upper()
    return ""


def _route_from(text: str, acute: bool = False) -> str:
    low = text.lower()
    if not acute:
        return ""
    if any(k in low for k in ("oral", "经口", "吞咽", "食入")):
        return "oral"
    if any(k in low for k in ("dermal", "经皮", "皮肤接触")):
        return "dermal"
    if any(k in low for k in ("inhalation", "吸入")):
        return "inhalation"
    return ""


def _inhalation_form_from(text: str) -> str:
    low = text.lower()
    if any(k in low for k in ("vapor", "vapour", "蒸气", "蒸汽")):
        return "vapor"
    if any(k in low for k in ("dust", "mist", "粉尘", "烟雾", "气雾")):
        return "dust_mist"
    if any(k in low for k in ("gas", "气体")):
        return "gas"
    return ""


def split_classification_text(text: Any) -> List[str]:
    """拆分分类文本，但保留“易燃液体,类别 3”这种类别内部的逗号。"""
    s = str(text or "")
    if not s.strip():
        return []
    s = s.replace("；", ";").replace("，", ",").replace("\n", ";").replace("*", ";")
    # 逗号后若紧跟“类别/类型/Category/项号”，它是类别内部的逗号；
    # 否则视为多个分类之间的分隔符。
    s = re.sub(
        r",(?!\s*(?:类别|类型|category|cat\.?|第?\s*\d+(?:\.\d+)?\s*项?))",
        ";",
        s,
        flags=re.IGNORECASE,
    )
    return [x.strip() for x in re.split(r"[;\n]+", s) if x.strip()]


def split_section2_categories(text: Any) -> List[str]:
    return split_classification_text(text)


def _clean_classification_text(raw: Any) -> str:
    s = str(raw or "").strip()
    s = re.sub(r"\s*\(\s*\d+(?:\.\d+)?\s*%\s*\)\s*", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" ;,，")
    return s


def _pack(entry: Dict[str, Any]) -> Dict[str, Any]:
    entry["source"] = entry.get("source") or "source_classification"
    return entry


def parse_classification_entry(raw: Any) -> List[Dict[str, Any]]:
    """把一条分类字符串解析为规范化的危险条目。

    一条 "Acute Tox. 3" 若没有途径信息，返回一个 route="" 条目；调用方
    可以用 H 代码进一步拆分途径。返回列表是因为同一字符串可能同时表达
    多个类别（如“皮肤腐蚀/刺激”且类别为 1 时同时是皮肤腐蚀）。
    """
    s = _clean_classification_text(raw)
    if not s:
        return []
    low = s.lower()
    found: List[Dict[str, Any]] = []

    # 急性毒性
    if "acute tox" in low or "急性毒性" in s:
        route = _route_from(s, acute=True)
        form = _inhalation_form_from(s)
        if not route and form:
            route = "inhalation"
        cat = _category_from(s, r"acute\s*tox\.?|急性毒性")
        if cat:
            found.append(_pack({
                "hazard_key": "acute", "classification": f"Acute Tox. {cat}",
                "category": cat, "route": route, "form": form,
                "h_codes": _default_h_codes("acute", cat, route),
            }))
        return found

    # 皮肤腐蚀/刺激
    if any(k in low for k in ("skin corr", "skin irrit", "skincorr", "skinirrit")) or any(
        k in s for k in ("皮肤腐蚀", "皮肤刺激", "皮肤腐蚀/刺激")
    ):
        cat = _category_from(s, r"skin\s*corr(?:osion)?\.?|skin\s*irrit(?:ation)?\.?|皮肤腐蚀(?:/刺激)?|皮肤刺激")
        if cat:
            cat_u = cat.upper()
            if cat_u.startswith(("2", "3")):
                key = "skin_irrit"
            elif "irrit" in low and "corr" not in low and "腐蚀" not in s:
                key = "skin_irrit"
            else:
                key = "skin_corr"
            found.append(_pack({
                "hazard_key": key,
                "classification": ("Skin Corr. " if key == "skin_corr" else "Skin Irrit. ") + cat,
                "category": cat, "route": "", "form": "",
                "h_codes": ["H314"] if key == "skin_corr" else ["H315"],
            }))
        return found

    # 严重眼损伤/刺激
    if any(k in low for k in ("eye dam", "eye irrit", "eyedam", "eyeirrit")) or any(
        k in s for k in ("严重眼损伤", "眼刺激", "眼睛刺激", "严重眼睛")
    ):
        cat = _category_from(s, r"eye\s*dam(?:age)?\.?|eye\s*irrit(?:ation)?\.?|严重眼损伤(?:/眼刺激)?|眼刺激")
        if cat:
            if cat.upper().startswith("2"):
                key = "eye_irrit"
            elif cat.upper().startswith("1"):
                key = "eye_dam"
            else:
                key = "eye_dam" if ("dam" in low or "损伤" in s) else "eye_irrit"
            found.append(_pack({
                "hazard_key": key,
                "classification": ("Eye Dam. " if key == "eye_dam" else "Eye Irrit. ") + cat,
                "category": cat, "route": "", "form": "",
                "h_codes": ["H318"] if key == "eye_dam" else ["H319"],
            }))
        return found

    # 致癌、突变、生殖
    for key, words, hmap in (
        ("carc", ("carc", "致癌"), {"1A": ["H350"], "1B": ["H350"], "1": ["H350"], "2": ["H351"]}),
        ("muta", ("muta", "致突变"), {"1A": ["H340"], "1B": ["H340"], "1": ["H340"], "2": ["H341"]}),
        ("repr", ("repr", "生殖毒性"), {"1A": ["H360"], "1B": ["H360"], "1": ["H360"], "2": ["H361"]}),
    ):
        if any(w in low for w in words):
            cat = _category_from(
                s,
                {"carc": r"carc\.?|致癌性?", "muta": r"muta\.?|生殖细胞致突变性?|致突变性?", "repr": r"repr\.?|生殖毒性"}[key],
            )
            if cat:
                found.append(_pack({
                    "hazard_key": key, "classification": {
                        "carc": "Carc.", "muta": "Muta.", "repr": "Repr."
                    }[key] + " " + cat,
                    "category": cat, "route": "", "form": "",
                    "h_codes": hmap.get(cat.upper(), []),
                }))
            return found

    # STOT SE / STOT RE / 致敏 / 吸入危害
    if "stot" in low or "特异性靶器官" in s or "靶器官" in s:
        key = "stot_re" if ("re" in low and "se" not in low) or "反复" in s else "stot_se"
        cat = _category_from(
            s,
            r"stot\s*(?:se|re)\.?|特异性靶器官(?:系统)?毒性(?:[（(][^）)]*[）)])?|靶器官",
        )
        if cat:
            if key == "stot_se":
                hs = {"1": ["H370"], "2": ["H371"], "3": ["H335"]}.get(cat.upper(), [])
                cls = f"STOT SE {cat}"
            else:
                hs = {"1": ["H372"], "2": ["H373"]}.get(cat.upper(), [])
                cls = f"STOT RE {cat}"
            found.append(_pack({
                "hazard_key": key, "classification": cls,
                "category": cat, "route": "", "form": "", "h_codes": hs,
            }))
        return found

    if "skin sens" in low or "皮肤致敏" in s or "皮肤过敏" in s:
        cat = _category_from(s, r"skin\s*sens\.?|皮肤致敏|皮肤过敏")
        if cat:
            found.append(_pack({
                "hazard_key": "skin_sens", "classification": f"Skin Sens. {cat}",
                "category": cat, "route": "", "form": "", "h_codes": ["H317"],
            }))
        return found

    if "resp. sens" in low or "resp sens" in low or "呼吸致敏" in s or "呼吸道致敏" in s:
        cat = _category_from(s, r"resp\.?\s*sens\.?|呼吸(?:道)?致敏")
        if cat:
            found.append(_pack({
                "hazard_key": "resp_sens", "classification": f"Resp. Sens. {cat}",
                "category": cat, "route": "", "form": "", "h_codes": ["H334"],
            }))
        return found

    if "asp. tox" in low or "asp tox" in low or "吸入危害" in s:
        cat = _category_from(s, r"asp\.?\s*tox\.?|吸入危害")
        if cat:
            found.append(_pack({
                "hazard_key": "asp", "classification": f"Asp. Tox. {cat}",
                "category": cat, "route": "", "form": "", "h_codes": ["H304"],
            }))
        return found

    # 水生环境
    if "aquatic" in low or "水生环境" in s or "水环境" in s:
        key = "aquatic_chronic" if ("chronic" in low or "长期" in s or "慢性" in s) else "aquatic_acute"
        cat = _category_from(s, r"aquatic\s+(?:acute|chronic)\s*|(?:危害)?(?:水生|水)环境(?:[（(][^）)]*[）)])?|急性危害|长期危害")
        if cat:
            prefix = "Aquatic Chronic" if key == "aquatic_chronic" else "Aquatic Acute"
            hs = {
                "aquatic_acute": {"1": ["H400"], "2": ["H401"], "3": ["H402"]},
                "aquatic_chronic": {"1": ["H410"], "2": ["H411"], "3": ["H412"], "4": ["H413"]},
            }[key].get(cat.upper(), [])
            found.append(_pack({
                "hazard_key": key, "classification": f"{prefix} {cat}",
                "category": cat, "route": "", "form": "", "h_codes": hs,
            }))
        return found

    # 其他物理危害先记录为 unsupported physical，后续由混合物实测数据覆盖
    physical_patterns = (
        ("flam_liq", ("flam. liq", "易燃液体")),
        ("flam_gas", ("flam. gas", "易燃气体")),
        ("flam_solid", ("flam. sol", "易燃固体")),
        ("aerosol", ("aerosol", "气溶胶")),
        ("oxid", ("oxid", "ox.", "氧化")),
        ("explosive", ("explos", "爆炸")),
        ("desensitized_explosive", ("desens", "退敏爆炸")),
        ("self_react", ("self-react", "自反应")),
        ("org_perox", ("org. perox", "有机过氧化物")),
        ("corr_metals", ("corr. to metals", "金属腐蚀")),
        ("gas_pressure", ("gas under pressure", "加压气体")),
        ("pyro", ("pyro", "自燃")),
        ("self_heat", ("self-heat", "自热")),
        ("water_react", ("water-react", "遇水")),
    )
    for key, words in physical_patterns:
        if any(w in low for w in words) or any(w in s for w in words):
            cat = _category_from(
                s,
                r"flam\.?\s*(?:liq|gas|sol)\.?|ox\.?\s*(?:liq|sol|gas)\.?|"
                r"self[-\s]?react\.?|org\.?\s*perox\.?|pyro\.?\s*(?:liq|sol)\.?|"
                r"self[-\s]?heat\.?|water[-\s]?react\.?|corr\.?\s*to\s*metals|"
                r"gas\s+under\s+pressure|"
                r"易燃(?:液体|气体|固体)?|氧化性?(?:液体|固体|气体)?|爆炸物?|"
                r"自反应|有机过氧化物|自燃(?:液体|固体)?|自热|遇水|金属腐蚀|加压气体",
            )
            found.append(_pack({
                "hazard_key": key, "classification": s, "category": cat,
                "route": "", "form": "", "h_codes": _default_h_codes(key, cat),
                "unsupported_physical": True,
            }))
            return found

    # 无法识别的分类保留原文，供 UI 提示，不猜测 H。
    return []


def _default_h_codes(hazard_key: str, category: str, route: str = "") -> List[str]:
    cat = (category or "").upper()
    if hazard_key == "acute":
        if route == "oral":
            return ["H300"] if cat in ("1", "2") else ["H301"] if cat == "3" else ["H302"] if cat == "4" else ["H303"] if cat == "5" else []
        if route == "dermal":
            return ["H310"] if cat in ("1", "2") else ["H311"] if cat == "3" else ["H312"] if cat == "4" else ["H313"] if cat == "5" else []
        if route == "inhalation":
            return ["H330"] if cat in ("1", "2") else ["H331"] if cat == "3" else ["H332"] if cat == "4" else ["H333"] if cat == "5" else []
        # 通用 H/P 映射没有途径信息时，只列同类别可能途径，不跨类别串码；
        # 新引擎仍要求明确途径（或由 H 代码补全途径）才做混合物分类。
        if cat in ("1", "2"):
            return ["H300", "H310", "H330"]
        if cat == "3":
            return ["H301", "H311", "H331"]
        if cat == "4":
            return ["H302", "H312", "H332"]
        if cat == "5":
            return ["H303", "H313", "H333"]
    if hazard_key == "skin_corr":
        return ["H314"]
    if hazard_key == "skin_irrit":
        return ["H315"]
    if hazard_key == "eye_dam":
        return ["H318"]
    if hazard_key == "eye_irrit":
        return ["H319"]
    if hazard_key == "flam_liq":
        return {"1": ["H224"], "2": ["H225"], "3": ["H226"], "4": ["H227"]}.get(cat, [])
    if hazard_key == "flam_gas":
        return {"1": ["H220"], "2": ["H221"]}.get(cat, [])
    if hazard_key == "flam_solid":
        return ["H228"]
    if hazard_key == "aerosol":
        main_h = {"1": "H222", "2": "H223"}.get(cat, "")
        return ([main_h] if main_h else []) + ["H229"]
    if hazard_key in ("explos", "explosive"):
        return {"unstable": ["H200"], "1.1": ["H201"], "1.2": ["H202"], "1.3": ["H203"],
                "1.4": ["H204"], "1.5": ["H205"], "1.6": []}.get(cat, [])
    if hazard_key == "desensitized_explosive":
        return {"1": ["H206"], "2": ["H207"], "3": ["H207"], "4": ["H208"]}.get(cat, [])
    if hazard_key == "oxid":
        return {"1": ["H271"]}.get(cat, ["H272"])
    if hazard_key in ("self_react", "org_perox"):
        return {"A": ["H240"], "B": ["H240"], "C": ["H241"], "D": ["H241"],
                "E": ["H242"], "F": ["H242"], "G": []}.get(cat, [])
    if hazard_key == "corr_metals":
        return ["H290"]
    if hazard_key == "gas_pressure":
        return ["H281"] if cat == "refrigerated" else ["H280"]
    if hazard_key == "pyro":
        return ["H250"]
    if hazard_key == "self_heat":
        return {"1": ["H251"], "2": ["H252"]}.get(cat, [])
    if hazard_key == "water_react":
        return {"1": ["H260"], "2": ["H261"], "3": ["H261"]}.get(cat, [])
    return []


def _h_entry_from_code(code: str) -> Optional[Dict[str, Any]]:
    """由 H 代码推导出的危险条目；仅在缺少源分类时作兜底。"""
    c = normalize_h_code(code)
    table: Dict[str, Tuple[str, str, str, str, str]] = {
        # H -> (hazard_key, classification, category, route, form)
        "H300": ("acute", "Acute Tox. 1", "1", "oral", ""),
        "H301": ("acute", "Acute Tox. 3", "3", "oral", ""),
        "H302": ("acute", "Acute Tox. 4", "4", "oral", ""),
        "H303": ("acute", "Acute Tox. 5", "5", "oral", ""),
        "H310": ("acute", "Acute Tox. 1", "1", "dermal", ""),
        "H311": ("acute", "Acute Tox. 3", "3", "dermal", ""),
        "H312": ("acute", "Acute Tox. 4", "4", "dermal", ""),
        "H313": ("acute", "Acute Tox. 5", "5", "dermal", ""),
        "H330": ("acute", "Acute Tox. 1", "1", "inhalation", ""),
        "H331": ("acute", "Acute Tox. 3", "3", "inhalation", ""),
        "H332": ("acute", "Acute Tox. 4", "4", "inhalation", ""),
        "H333": ("acute", "Acute Tox. 5", "5", "inhalation", ""),
        "H314": ("skin_corr", "Skin Corr. 1", "1", "", ""),
        "H315": ("skin_irrit", "Skin Irrit. 2", "2", "", ""),
        "H318": ("eye_dam", "Eye Dam. 1", "1", "", ""),
        "H319": ("eye_irrit", "Eye Irrit. 2", "2", "", ""),
        "H317": ("skin_sens", "Skin Sens. 1", "1", "", ""),
        "H334": ("resp_sens", "Resp. Sens. 1", "1", "", ""),
        "H340": ("muta", "Muta. 1A", "1A", "", ""),
        "H341": ("muta", "Muta. 2", "2", "", ""),
        "H350": ("carc", "Carc. 1A", "1A", "", ""),
        "H350i": ("carc", "Carc. 1A", "1A", "", ""),
        "H351": ("carc", "Carc. 2", "2", "", ""),
        "H360": ("repr", "Repr. 1A", "1A", "", ""),
        "H360F": ("repr", "Repr. 1A", "1A", "", ""),
        "H360D": ("repr", "Repr. 1A", "1A", "", ""),
        "H360FD": ("repr", "Repr. 1A", "1A", "", ""),
        "H360Fd": ("repr", "Repr. 1A", "1A", "", ""),
        "H360Df": ("repr", "Repr. 1A", "1A", "", ""),
        "H361": ("repr", "Repr. 2", "2", "", ""),
        "H361f": ("repr", "Repr. 2", "2", "", ""),
        "H361d": ("repr", "Repr. 2", "2", "", ""),
        "H361fd": ("repr", "Repr. 2", "2", "", ""),
        "H370": ("stot_se", "STOT SE 1", "1", "", ""),
        "H371": ("stot_se", "STOT SE 2", "2", "", ""),
        "H335": ("stot_se", "STOT SE 3", "3", "", ""),
        "H336": ("stot_se", "STOT SE 3", "3", "", ""),
        "H372": ("stot_re", "STOT RE 1", "1", "", ""),
        "H373": ("stot_re", "STOT RE 2", "2", "", ""),
        "H304": ("asp", "Asp. Tox. 1", "1", "", ""),
        "H400": ("aquatic_acute", "Aquatic Acute 1", "1", "", ""),
        "H401": ("aquatic_acute", "Aquatic Acute 2", "2", "", ""),
        "H402": ("aquatic_acute", "Aquatic Acute 3", "3", "", ""),
        "H410": ("aquatic_chronic", "Aquatic Chronic 1", "1", "", ""),
        "H411": ("aquatic_chronic", "Aquatic Chronic 2", "2", "", ""),
        "H412": ("aquatic_chronic", "Aquatic Chronic 3", "3", "", ""),
        "H413": ("aquatic_chronic", "Aquatic Chronic 4", "4", "", ""),
        # 物理危险性 H 代码（仅用于成分分类缺失时的兜底；混合物物理
        # 危险性仍须由混合物试验/架桥数据判定）。
        "H200": ("explosive", "Explosives (unstable)", "unstable", "", ""),
        "H201": ("explosive", "Explosives 1.1", "1.1", "", ""),
        "H202": ("explosive", "Explosives 1.2", "1.2", "", ""),
        "H203": ("explosive", "Explosives 1.3", "1.3", "", ""),
        "H204": ("explosive", "Explosives 1.4", "1.4", "", ""),
        "H205": ("explosive", "Explosives 1.5", "1.5", "", ""),
        "H206": ("desensitized_explosive", "Desensitized explosives 1", "1", "", ""),
        "H207": ("desensitized_explosive", "Desensitized explosives 2", "2", "", ""),
        "H208": ("desensitized_explosive", "Desensitized explosives 4", "4", "", ""),
        "H220": ("flam_gas", "Flam. Gas 1", "1", "", ""),
        "H221": ("flam_gas", "Flam. Gas 2", "2", "", ""),
        "H222": ("aerosol", "Aerosol 1", "1", "", ""),
        "H223": ("aerosol", "Aerosol 2", "2", "", ""),
        "H224": ("flam_liq", "Flam. Liq. 1", "1", "", ""),
        "H225": ("flam_liq", "Flam. Liq. 2", "2", "", ""),
        "H226": ("flam_liq", "Flam. Liq. 3", "3", "", ""),
        "H227": ("flam_liq", "Flam. Liq. 4", "4", "", ""),
        "H228": ("flam_solid", "Flam. Solid 1", "1", "", ""),
        "H229": ("aerosol", "Aerosol 3", "3", "", ""),
        "H250": ("pyro", "Pyr. Liq. 1", "1", "", ""),
        "H251": ("self_heat", "Self-heat. 1", "1", "", ""),
        "H252": ("self_heat", "Self-heat. 2", "2", "", ""),
        "H260": ("water_react", "Water-react. 1", "1", "", ""),
        "H261": ("water_react", "Water-react. 2", "2", "", ""),
        "H270": ("oxid", "Ox. Gas 1", "1", "", ""),
        "H271": ("oxid", "Ox. Liq. 1", "1", "", ""),
        "H272": ("oxid", "Ox. Liq. 2", "2", "", ""),
        "H280": ("gas_pressure", "Gases under pressure (compressed)", "compressed", "", ""),
        "H281": ("gas_pressure", "Gases under pressure (refrigerated liquefied)", "refrigerated", "", ""),
        "H290": ("corr_metals", "Corrosive to metals", "1", "", ""),
    }
    rec = table.get(c)
    if not rec:
        return None
    key, classification, cat, route, form = rec
    return _pack({
        "hazard_key": key, "classification": classification, "category": cat,
        "route": route, "form": form, "h_codes": [c], "source": "derived_h",
    })


# ---------------------------------------------------------------------------
# 标签：信号词、象形图、H 省略规则
# ---------------------------------------------------------------------------
def hazard_label_meta(entry: Dict[str, Any]) -> Tuple[str, List[str]]:
    """按 GB 30000.1-2024 的类别表返回（信号词，象形图）。"""
    key = str(entry.get("hazard_key") or "")
    cat = str(entry.get("category") or "").upper()
    route = str(entry.get("route") or "")
    if key == "acute":
        if cat in ("1", "2", "3"):
            return "危险", ["GHS06"]
        if cat == "4":
            return "警告", ["GHS07"]
        if cat == "5":
            return "警告", []
        return "", []
    if key == "skin_corr":
        return "危险", ["GHS05"]
    if key == "skin_irrit":
        return "警告", ["GHS07"]
    if key == "eye_dam":
        return "危险", ["GHS05"]
    if key == "eye_irrit":
        return "警告", ["GHS07"]
    if key == "skin_sens":
        return "警告", ["GHS07"]
    if key == "resp_sens":
        return "危险", ["GHS08"]
    if key in ("carc", "muta", "repr"):
        if cat.startswith("1"):
            return "危险", ["GHS08"]
        if cat.startswith("2"):
            return "警告", ["GHS08"]
        return "", ["GHS08"]
    if key == "stot_se":
        if cat in ("1", "2"):
            return "危险", ["GHS08"]
        return "警告", ["GHS07"]
    if key == "stot_re":
        return ("危险" if cat == "1" else "警告"), ["GHS08"]
    if key == "asp":
        return "危险", ["GHS08"]
    if key in ("aquatic_acute", "aquatic_chronic"):
        # GHS/GB 水生环境分类通常没有信号词。
        return "", ["GHS09"]
    if key == "flam_liq":
        if cat in ("1", "2"):
            return "危险", ["GHS02"]
        if cat in ("3", "4"):
            return "警告", (["GHS02"] if cat == "3" else [])
        return "警告", ["GHS02"]
    if key == "flam_gas":
        return ("危险" if cat == "1" else "警告"), ["GHS02"]
    if key == "flam_solid":
        return ("危险" if cat == "1" else "警告"), ["GHS02"]
    if key == "aerosol":
        if cat == "1":
            return "危险", ["GHS02"]
        if cat == "2":
            return "警告", ["GHS02"]
        return "警告", []
    if key in ("explos", "explosive"):
        return ("", []) if cat == "1.6" else ("危险", ["GHS01"])
    if key == "desensitized_explosive":
        return ("危险" if cat in ("1", "2") else "警告"), []
    if key in ("oxid",):
        if cat in ("1", "2"):
            return "危险", ["GHS03"]
        return "警告", ["GHS03"]
    if key in ("self_react", "org_perox"):
        if cat in ("A", "B", "C", "D"):
            return "危险", ["GHS02"]
        if cat in ("E", "F"):
            return "警告", ["GHS02"]
        return "", []
    if key == "pyro":
        return "危险", ["GHS02"]
    if key == "self_heat":
        return ("危险" if cat == "1" else "警告"), ["GHS02"]
    if key == "water_react":
        return ("警告" if cat == "3" else "危险"), ["GHS02"]
    if key == "corr_metals":
        return "警告", ["GHS05"]
    if key == "gas_pressure":
        return "警告", ["GHS04"]
    return "", []


_SIGNAL_RANK = {"": 0, "警告": 1, "危险": 2}


def merge_signal_words(values: Iterable[str]) -> str:
    rank = ""
    for value in values:
        if _SIGNAL_RANK.get(value, 0) > _SIGNAL_RANK.get(rank, 0):
            rank = value
    return rank


def pictogram_precedence(
    findings: Sequence[Dict[str, Any]],
) -> List[str]:
    """根据每个危险结论的来源应用 GB 30000.1-2024 5.1.4.2 顺序。"""
    # 先收集来源，而不是先做无来源的代码集合。
    sources: Dict[str, set] = {}
    for f in findings:
        key = str(f.get("hazard_key") or "")
        cat = str(f.get("category") or "").upper()
        pics = f.get("pictograms")
        if pics is None:
            _, pics = hazard_label_meta(f)
        for p in pics or []:
            sources.setdefault(p, set()).add(key)

    # GHS06 存在时，不出现感叹号。
    if "GHS06" in sources:
        sources.pop("GHS07", None)

    # GHS05 只抑制由皮肤/眼腐蚀导致的皮肤/眼刺激感叹号；皮肤致敏、
    # STOT SE 3 的感叹号仍需要保留。
    has_corr = bool(sources.get("GHS05", set()) & {"skin_corr", "eye_dam"})
    if has_corr and "GHS07" in sources:
        ghs07_sources = sources["GHS07"]
        ghs07_sources -= {"skin_irrit", "eye_irrit"}
        if not ghs07_sources:
            sources.pop("GHS07", None)

    # 呼吸道致敏（GHS08）抑制皮肤致敏/皮肤眼刺激的感叹号，但 STOT SE 3
    # 等其它 GHS07 来源保留。
    if "GHS08" in sources and sources.get("GHS08", set()) & {"resp_sens"}:
        if "GHS07" in sources:
            sources["GHS07"] -= {"skin_sens", "skin_irrit", "eye_irrit"}
            if not sources["GHS07"]:
                sources.pop("GHS07", None)

    def _key(code: str) -> Tuple[int, str]:
        m = re.search(r"GHS(\d+)", code)
        return (int(m.group(1)) if m else 999, code)

    return sorted(sources, key=_key)


def label_h_codes(h_codes: Iterable[str]) -> List[str]:
    """按 GB 30000.1-2024 5.1.4.4 省略重复的危险说明。"""
    codes = [normalize_h_code(c) for c in h_codes if c]
    s = set(codes)
    drop = set()
    if "H410" in s:
        drop.add("H400")
    if "H411" in s:
        drop.add("H401")
    if "H412" in s:
        drop.add("H402")
    if "H413" in s:
        drop.add("H403")
    if "H314" in s:
        drop.add("H318")
    out: List[str] = []
    seen = set()
    for c in codes:
        if c in drop or c in seen:
            continue
        seen.add(c)
        out.append(c)
    return out


# ---------------------------------------------------------------------------
# 急性和生态的类别门槛
# ---------------------------------------------------------------------------
# 数值为 GB 30000.18 的“经口/经皮/吸入”类别上限，用于无实测值时的
# 保守 ATE 点估计。类别 5 为可选类别，仅在源数据明确存在 H303/H313/H333
# 时保留；不参与自动加和。
ACUTE_THRESHOLDS: Dict[str, Tuple[List[float], str]] = {
    "oral": ([5.0, 50.0, 300.0, 2000.0], "mg/kg"),
    "dermal": ([50.0, 200.0, 1000.0, 2000.0], "mg/kg"),
    "gas": ([100.0, 500.0, 2500.0, 20000.0], "ppmV"),
    "vapor": ([0.5, 2.0, 10.0, 20.0], "mg/L"),
    "dust_mist": ([0.05, 0.5, 1.0, 5.0], "mg/L"),
}

# 未给出来源类别时，H 代码对应的最低（最危险）类别；H300/H310/H330 同时
# 用于类别 1 和 2，在缺少源分类时按类别 1 保守处理。
H_TO_ACUTE_FALLBACK: Dict[str, Tuple[str, str, str]] = {
    "H300": ("oral", "1", "1"), "H301": ("oral", "3", "3"),
    "H302": ("oral", "4", "4"), "H303": ("oral", "5", "5"),
    "H310": ("dermal", "1", "1"), "H311": ("dermal", "3", "3"),
    "H312": ("dermal", "4", "4"), "H313": ("dermal", "5", "5"),
    "H330": ("inhalation", "1", "1"), "H331": ("inhalation", "3", "3"),
    "H332": ("inhalation", "4", "4"), "H333": ("inhalation", "5", "5"),
}


def acute_category_from_ate(ate: float, route: str, form: str = "") -> Optional[str]:
    if ate is None or ate <= 0:
        return None
    thresholds, _ = ACUTE_THRESHOLDS.get(form if route == "inhalation" else route, ([], ""))
    for i, limit in enumerate(thresholds, 1):
        if ate <= limit:
            return str(i)
    return None


def acute_h_from_category(route: str, category: str) -> str:
    cat = str(category or "")
    if route == "oral":
        return {"1": "H300", "2": "H300", "3": "H301", "4": "H302", "5": "H303"}.get(cat, "")
    if route == "dermal":
        return {"1": "H310", "2": "H310", "3": "H311", "4": "H312", "5": "H313"}.get(cat, "")
    if route == "inhalation":
        return {"1": "H330", "2": "H330", "3": "H331", "4": "H332", "5": "H333"}.get(cat, "")
    return ""


# ---------------------------------------------------------------------------
# H -> P 规则（用于混合物 P 代码；文本由渲染器补充）
# ---------------------------------------------------------------------------
P_BY_H: Dict[str, List[str]] = {
    "H200": ["P201", "P202", "P281"],
    "H201": ["P210", "P240", "P250", "P280", "P370+P380+P375", "P380", "P401", "P420"],
    "H202": ["P210", "P240", "P250", "P280", "P370+P380+P375", "P380", "P401", "P420"],
    "H203": ["P210", "P240", "P250", "P280", "P370+P380+P375", "P380", "P401", "P420"],
    "H204": ["P210", "P240", "P250", "P280", "P370+P378"],
    "H205": ["P210", "P240", "P250", "P280", "P370+P378"],
    "H206": ["P210", "P230", "P234", "P280", "P370+P380", "P401", "P420"],
    "H207": ["P210", "P230", "P234", "P280", "P370+P380", "P401", "P420"],
    "H208": ["P210", "P230", "P234", "P280", "P370+P380", "P401", "P420"],
    "H220": ["P210", "P377", "P381", "P403"],
    "H221": ["P210", "P403"],
    "H222": ["P210", "P251", "P410+P412"],
    "H223": ["P210", "P251", "P410+P412"],
    "H229": ["P210", "P251", "P410+P412"],
    "H224": ["P210", "P233", "P240", "P241", "P242", "P243", "P280", "P303+P361+P353", "P370+P378", "P403+P235", "P501"],
    "H225": ["P210", "P233", "P240", "P241", "P242", "P280", "P303+P361+P353", "P370+P378", "P403+P235", "P501"],
    "H226": ["P210", "P233", "P240", "P241", "P242", "P280", "P303+P361+P353", "P370+P378", "P403+P235", "P501"],
    "H227": ["P210", "P280"],
    "H228": ["P210", "P240", "P241", "P370+P378"],
    "H240": ["P210", "P220", "P234", "P240", "P241", "P280", "P370+P378", "P410", "P420"],
    "H241": ["P210", "P220", "P234", "P240", "P241", "P280", "P370+P378", "P410", "P420"],
    "H242": ["P210", "P220", "P234", "P240", "P241", "P280", "P370+P378", "P410", "P420"],
    "H250": ["P210", "P222", "P231", "P232", "P280", "P370+P378", "P422"],
    "H251": ["P235", "P280", "P410", "P413", "P420"],
    "H252": ["P235", "P280", "P410", "P413", "P420"],
    "H260": ["P223", "P231", "P232", "P280", "P370+P378", "P401", "P402", "P404", "P410", "P501"],
    "H261": ["P223", "P231", "P232", "P280", "P370+P378", "P401", "P402", "P404", "P410", "P501"],
    "H281": ["P282", "P315", "P336", "P403", "P410+P403"],
    "H280": ["P410+P403"],
    "H290": ["P234", "P390", "P406"],
    "H220": ["P210", "P377", "P381", "P403"],
    "H221": ["P210", "P403"],
    "H270": ["P220", "P244", "P370+P376"],
    "H271": ["P210", "P220", "P221", "P280", "P306+P360", "P371+P380+P375", "P370+P378"],
    "H272": ["P210", "P220", "P221", "P280", "P370+P378"],
    "H300": ["P264", "P270", "P301+P310"],
    "H301": ["P264", "P270", "P301+P312", "P330"],
    "H302": ["P264", "P270", "P301+P312", "P330"],
    "H303": ["P264", "P270", "P301+P312"],
    "H304": ["P301+P310", "P331", "P405"],
    "H305": ["P301+P310", "P331"],
    "H310": ["P262", "P264", "P270", "P280", "P302+P352", "P310"],
    "H311": ["P264", "P270", "P280", "P302+P352", "P312", "P361+P364"],
    "H312": ["P264", "P270", "P280", "P302+P352", "P312", "P362"],
    "H313": ["P264", "P270"],
    "H314": ["P260", "P264", "P280", "P301+P330+P331", "P303+P361+P353", "P304+P340", "P305+P351+P338", "P310", "P363"],
    "H315": ["P264", "P280", "P302+P352", "P332+P313", "P362"],
    "H316": ["P264", "P270", "P280"],
    "H317": ["P261", "P272", "P280", "P302+P352", "P333+P313", "P362"],
    "H318": ["P280", "P305+P351+P338", "P310"],
    "H319": ["P264", "P280", "P305+P351+P338", "P337+P313"],
    "H320": ["P264", "P280", "P305+P351+P338", "P337+P313"],
    "H330": ["P260", "P271", "P284", "P304+P340", "P310", "P320"],
    "H331": ["P261", "P271", "P304+P340", "P311", "P321"],
    "H332": ["P261", "P271", "P304+P340", "P312"],
    "H333": ["P261", "P271", "P304+P340"],
    "H334": ["P261", "P272", "P280", "P284", "P304+P340", "P342+P311", "P501"],
    "H335": ["P261", "P271", "P304+P340", "P403+P233", "P405"],
    "H336": ["P261", "P271", "P304+P340", "P403+P233"],
    "H340": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H341": ["P201", "P202", "P280", "P308+P313", "P405"],
    "H350": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H350i": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H351": ["P201", "P202", "P280", "P308+P313", "P405"],
    "H360": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H360F": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H360D": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H360FD": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H360Fd": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H360Df": ["P201", "P202", "P280", "P308+P313", "P405", "P501"],
    "H361": ["P201", "P202", "P280", "P308+P313", "P405"],
    "H361f": ["P201", "P202", "P280", "P308+P313", "P405"],
    "H361d": ["P201", "P202", "P280", "P308+P313", "P405"],
    "H361fd": ["P201", "P202", "P280", "P308+P313", "P405"],
    "H370": ["P260", "P264", "P270", "P308+P311", "P321", "P405", "P501"],
    "H371": ["P260", "P264", "P270", "P308+P311", "P405"],
    "H372": ["P260", "P264", "P270", "P314", "P321", "P405", "P501"],
    "H373": ["P260", "P264", "P270", "P314", "P321"],
    "H400": ["P273", "P391", "P501"],
    "H401": ["P273", "P501"],
    "H402": ["P273", "P501"],
    "H410": ["P273", "P391", "P501"],
    "H411": ["P273", "P391", "P501"],
    "H412": ["P273", "P391", "P501"],
    "H413": ["P273", "P391", "P501"],
}


def p_codes_for_h(h_codes: Iterable[str]) -> List[str]:
    out: List[str] = []
    seen = set()
    for h in h_codes:
        for p in P_BY_H.get(normalize_h_code(h), []):
            if p not in seen:
                seen.add(p)
                out.append(p)
    return out


# 兼容旧调用：按分类条目推断 P。此函数不替代上方的完整表。
def p_codes_for_entry(entry: Dict[str, Any]) -> List[str]:
    return p_codes_for_h(entry.get("h_codes") or [])


# 少数有大小写后缀的 H 代码在外部 hpstatements 数据中可能缺失；保留常用
# GB/GHS 中文表述作为渲染兜底，避免导出“未收录该代码”。
H_FALLBACK_ZH: Dict[str, str] = {
    "H206": "有火灾、爆炸或喷射危险；若减敏剂减少，爆炸风险增加。",
    "H207": "有火灾或喷射危险；若减敏剂减少，爆炸风险增加。",
    "H208": "有火灾危险；若减敏剂减少，爆炸风险增加。",
    "H350i": "吸入可能致癌。",
    "H360F": "可能损害生育力。",
    "H360D": "可能损害胎儿。",
    "H360FD": "可能损害生育力。可能损害胎儿。",
    "H360Fd": "可能损害生育力。怀疑损害胎儿。",
    "H360Df": "可能损害胎儿。怀疑损害生育力。",
    "H361f": "怀疑损害生育力。",
    "H361d": "怀疑损害胎儿。",
    "H361fd": "怀疑损害生育力。怀疑损害胎儿。",
    "H362": "可能对母乳喂养的儿童造成伤害。",
    "H413": "可能对水生生物造成长期持续有害影响。",
}

# 分类中文显示；与新引擎和旧 UI 保持一致。
def classification_text(entry_or_name: str) -> str:
    s = str(entry_or_name or "").strip()
    if not s:
        return ""
    try:
        from src.ghs_classification_zh import translate_ghs_classification
        text = translate_ghs_classification(s)
        if text:
            return text
    except Exception:
        pass
    return s


def classification_entries_from_component(
    classifications: Iterable[Any],
    h_codes: Iterable[str],
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """合并源分类与 H 代码，返回规范化条目及警告。"""
    entries: List[Dict[str, Any]] = []
    warnings: List[str] = []
    seen = set()

    def _add(entry: Dict[str, Any]) -> None:
        sig = (entry.get("hazard_key"), entry.get("classification"), str(entry.get("route") or ""), str(entry.get("form") or ""))
        if sig in seen:
            return
        seen.add(sig)
        entries.append(entry)

    for raw in classifications or []:
        parsed = parse_classification_entry(raw)
        if not parsed:
            text = str(raw or "").strip()
            if text:
                warnings.append(f"未识别的分类：{text}")
            continue
        for e in parsed:
            _add(e)

    h_list = extract_h_codes(h_codes)
    # 用 H 代码补全 route 和缺失类别。已有同 key/同 route 的源分类优先。
    existing = {(e.get("hazard_key"), e.get("route"), e.get("category")) for e in entries}
    for h in h_list:
        inferred = _h_entry_from_code(h)
        if not inferred:
            continue
        # 现有急性分类若没有 route，用 H 代码补全 route。
        if inferred["hazard_key"] == "acute":
            filled = False
            for e in entries:
                if (e.get("hazard_key") == "acute" and not e.get("route")
                        and e.get("category") == inferred.get("category")):
                    e["route"] = inferred.get("route")
                    e["classification"] = inferred.get("classification")
                    e["h_codes"] = list(dict.fromkeys((e.get("h_codes") or []) + [h]))
                    filled = True
                    break
            if filled:
                continue
            if (inferred.get("hazard_key"), inferred.get("route"), inferred.get("category")) in existing:
                continue
            _add(inferred)
            continue
        # 其它类别：若已有相同 hazard_key，且源条目有 H 列表，则只补 H。
        same_key = [e for e in entries if e.get("hazard_key") == inferred["hazard_key"]]
        if same_key:
            same_key[0]["h_codes"] = list(dict.fromkeys((same_key[0].get("h_codes") or []) + [h]))
            continue
        _add(inferred)

    # 源分类有条目但没有 H 代码时，用类别补默认 H。
    for e in entries:
        if not e.get("h_codes"):
            e["h_codes"] = _default_h_codes(
                str(e.get("hazard_key") or ""),
                str(e.get("category") or ""),
                str(e.get("route") or ""),
            )
        # 同一类别已有更具体的 H 时，不保留通用 H360/H361/H350。
        hs = list(dict.fromkeys(e.get("h_codes") or []))
        s = set(hs)
        if any(x in s for x in ("H360F", "H360D", "H360FD", "H360Fd", "H360Df")):
            hs = [x for x in hs if x != "H360"]
        if any(x in s for x in ("H361f", "H361d", "H361fd")):
            hs = [x for x in hs if x != "H361"]
        if "H350i" in s:
            hs = [x for x in hs if x != "H350"]
        e["h_codes"] = hs
    return entries, warnings


__all__ = [
    "normalize_h_code", "extract_h_codes", "extract_p_codes",
    "parse_classification_entry", "classification_entries_from_component",
    "hazard_label_meta", "pictogram_precedence", "label_h_codes",
    "merge_signal_words", "acute_category_from_ate", "acute_h_from_category",
    "p_codes_for_h", "p_codes_for_entry", "classification_text",
    "ACUTE_THRESHOLDS", "H_TO_ACUTE_FALLBACK", "P_BY_H",
]
