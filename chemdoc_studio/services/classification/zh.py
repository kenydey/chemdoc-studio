# -*- coding: utf-8 -*-
"""Chinese display names for GHS/GB 30000 hazard classes.

The original desktop project imported these translations from a ``src``
package that is not shipped with the Odoo addon, so labels fell back to
English codes such as ``Flam. Liq. 2``.  Keep a local, dependency-free
mapping so Chinese MSDS/labels show GB 30000 names.
"""
from __future__ import annotations

import re
from typing import Optional

# Longest prefixes first.  The category suffix is appended below.
_PREFIXES = [
    ("Desensitized explosives", "退敏爆炸物"),
    ("Desensitized explosive", "退敏爆炸物"),
    ("Self-react.", "自反应物质或混合物"),
    ("Self-reactive", "自反应物质或混合物"),
    ("Water-react.", "遇水放出易燃气体的物质或混合物"),
    ("Water-reactive", "遇水放出易燃气体的物质或混合物"),
    ("Org. Perox.", "有机过氧化物"),
    ("Organic peroxide", "有机过氧化物"),
    ("Aquatic Chronic", "危害水生环境-长期危害"),
    ("Aquatic Acute", "危害水生环境-急性危害"),
    ("Aquatic", "危害水生环境"),
    ("Ox. Gas", "氧化性气体"),
    ("Ox. Liq.", "氧化性液体"),
    ("Ox. Sol.", "氧化性固体"),
    ("Oxidizing Gas", "氧化性气体"),
    ("Oxidizing Liquid", "氧化性液体"),
    ("Oxidizing Solid", "氧化性固体"),
    ("Flam. Liq.", "易燃液体"),
    ("Flam. Gas", "易燃气体"),
    ("Flam. Solid", "易燃固体"),
    ("Flammable Liquid", "易燃液体"),
    ("Flammable Gas", "易燃气体"),
    ("Flammable Solid", "易燃固体"),
    ("Pyr. Liq.", "自燃液体"),
    ("Pyr. Sol.", "自燃固体"),
    ("Pyrophoric Liquid", "自燃液体"),
    ("Pyrophoric Solid", "自燃固体"),
    ("Self-heat.", "自热物质或混合物"),
    ("Self-heating", "自热物质或混合物"),
    ("Met. Corr.", "腐蚀性金属"),
    ("Corrosive to Metals", "腐蚀性金属"),
    ("Press. Gas", "加压气体"),
    ("Gases under pressure", "加压气体"),
    ("Skin Corr.", "皮肤腐蚀"),
    ("Skin Irrit.", "皮肤刺激"),
    ("Eye Dam.", "严重眼损伤"),
    ("Eye Irrit.", "眼刺激"),
    ("Resp. Sens.", "呼吸道致敏物"),
    ("Skin Sens.", "皮肤致敏物"),
    ("Acute Tox.", "急性毒性"),
    ("STOT SE", "特异性靶器官毒性-一次接触"),
    ("STOT RE", "特异性靶器官毒性-反复接触"),
    ("Asp. Tox.", "吸入危害"),
    ("Carc.", "致癌性"),
    ("Muta.", "生殖细胞致突变性"),
    ("Repr.", "生殖毒性"),
    ("Aerosol", "气溶胶"),
    ("Explosives", "爆炸物"),
    ("Explosive", "爆炸物"),
    ("Ozone", "危害臭氧层"),
    ("Comb. Dust", "可燃粉尘"),
]

_CAT_RE = re.compile(
    r"^(?P<prefix>.+?)\s*(?:类别|category)?\s*(?P<cat>(?:\d+(?:\.\d+)?[A-Ga-g]?|[A-Ga-g]|\(.*\)))?$",
    re.IGNORECASE,
)
_LETTER_CATS = {"A", "B", "C", "D", "E", "F", "G"}


def translate_ghs_classification(text: str) -> str:
    """Return a Chinese display name for a GHS class code, or ''."""
    s = str(text or "").strip()
    if not s:
        return ""
    low = s.lower()
    # Already Chinese -> leave as is.
    if re.search(r"[\u4e00-\u9fff]", s):
        return s

    # Special cases without a simple category suffix.
    if "unstable" in low and "explos" in low:
        return "爆炸物（不稳定爆炸物）"
    if low.startswith("press. gas") or low.startswith("gases under pressure"):
        for word, zh in (("compressed", "压缩气体"), ("liquefied", "液化气体"),
                         ("refrigerated", "冷冻液化气体"),
                         ("dissolved", "溶解气体")):
            if word in low:
                return "加压气体（%s）" % zh
        return "加压气体"
    if low.startswith("comb. dust"):
        return "可燃粉尘"
    if low.startswith("ozone"):
        return "危害臭氧层 类别1" if "1" in s else "危害臭氧层"

    for prefix, zh_prefix in _PREFIXES:
        if low.startswith(prefix.lower()):
            rest = s[len(prefix):].strip(" .:-：")
            # Remove optional words (category / 类别) from rest.
            rest = re.sub(r"^(?:类别|category)\s*", "", rest,
                          flags=re.IGNORECASE).strip()
            if not rest:
                return zh_prefix
            # Explosives use "1.1项"; letter classes use "A型".
            if "explos" in prefix.lower() or "desensit" in prefix.lower():
                return "%s %s项" % (zh_prefix, rest)
            if rest.upper() in _LETTER_CATS:
                return "%s %s型" % (zh_prefix, rest.upper())
            if rest.startswith("(") and rest.endswith(")"):
                return "%s %s" % (zh_prefix, rest)
            return "%s 类别%s" % (zh_prefix, rest)
    return ""
