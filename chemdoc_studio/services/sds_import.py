# -*- coding: utf-8 -*-
"""Supplier SDS import parsing, slim port (batch 5, plan sec. 14).

Text-layer extraction happens in the model (pypdf when available);
here: 16-section split (zh/en headings), CAS / H / P / signal-word
extraction and a confidence score. No OCR, no multimodal (plan:
scanned supplier SDS goes to manual entry). Low-confidence results
are flagged for human review, never silently trusted.
"""
import re

SECTION_TITLES_ZH = [
    "化学品及企业标识", "危险性概述", "成分/组成信息", "急救措施",
    "消防措施", "泄漏应急处理", "操作处置与储存", "接触控制/个体防护",
    "理化特性", "稳定性和反应性", "毒理学信息", "生态学信息",
    "废弃处置", "运输信息", "法规信息", "其他信息",
]
SECTION_KEYWORDS_EN = [
    "identification", "hazard", "composition", "first-aid", "first aid",
    "fire", "accidental release", "handling and storage",
    "exposure controls", "physical and chemical", "stability",
    "toxicological", "ecological", "disposal", "transport",
    "regulatory", "other information",
]
CAS_RE = re.compile(r"\b\d{2,7}-\d{2}-\d\b")
H_RE = re.compile(r"\bH\d{3}[A-Za-z]?\b")
P_RE = re.compile(r"\bP\d{3}(?:\+P\d{3})*\b")
_HEADING_RE = re.compile(
    r"^\s*(?:第\s*)?(\d{1,2})\s*[\.、:：)）]\s*(.+?)\s*$")
_SECTION_WORD_RE = re.compile(
    r"^\s*SECTION\s+(\d{1,2})\b[:\.\s]*(.*)$", re.IGNORECASE)


def _heading_number(line):
    line = (line or "").strip()
    if len(line) > 80:
        return None
    m = _SECTION_WORD_RE.match(line)
    if m and 1 <= int(m.group(1)) <= 16:
        return int(m.group(1))
    m = _HEADING_RE.match(line)
    if not m:
        return None
    num, title = int(m.group(1)), m.group(2)
    if not 1 <= num <= 16:
        return None
    zh = SECTION_TITLES_ZH[num - 1]
    if zh.split("/")[0] in title or title in zh:
        return num
    low = title.lower()
    keywords = SECTION_KEYWORDS_EN
    # en list has first-aid variants; map by position conservatively
    if any(k in low for k in keywords):
        return num
    return None


def split_sections(text):
    """{section_number: body_text} for headings actually found."""
    sections, current = {}, None
    for line in (text or "").splitlines():
        num = _heading_number(line)
        if num is not None and num not in sections:
            current = num
            sections[current] = []
            continue
        if current is not None:
            sections[current].append(line)
    return {n: "\n".join(lines).strip() for n, lines in sections.items()}


def _first_match(patterns, text):
    for pat in patterns:
        m = re.search(pat, text or "", re.IGNORECASE)
        if m:
            return m.group(1).strip(" :：")
    return ""


def parse_supplier_sds(text):
    """Extract structured fields + confidence from SDS plain text."""
    text = text or ""
    sections = split_sections(text)
    cas_numbers = sorted(set(CAS_RE.findall(text)))
    h_codes = sorted(set(H_RE.findall(text)))
    p_codes = sorted(set(P_RE.findall(text)))
    signal = ""
    if re.search(r"信号词\s*[:：]?\s*危险|signal word\s*[:：]?\s*danger",
                 text, re.IGNORECASE):
        signal = "危险"
    elif re.search(r"信号词\s*[:：]?\s*警告|signal word\s*[:：]?\s*warning",
                   text, re.IGNORECASE):
        signal = "警告"
    product_name = _first_match([
        r"产品名称\s*[:：]\s*(.+)", r"化学品名称\s*[:：]\s*(.+)",
        r"product name\s*[:：]\s*(.+)"], text)
    supplier_name = _first_match([
        r"供应商名称\s*[:：]\s*(.+)", r"企业名称\s*[:：]\s*(.+)",
        r"supplier\s*[:：]\s*(.+)", r"manufacturer\s*[:：]\s*(.+)"], text)
    revision_date = _first_match([
        r"(?:修订日期|编制日期|revision date|date of issue)\s*[:：]?\s*"
        r"(\d{4}[-/年.]\d{1,2}[-/月.]\d{1,2})"], text)
    score = 0.0
    score += 0.5 * len(sections) / 16.0
    score += 0.2 if cas_numbers else 0.0
    score += 0.15 if h_codes else 0.0
    score += 0.15 if product_name else 0.0
    return {
        "sections": {str(k): v for k, v in sorted(sections.items())},
        "sections_found": len(sections),
        "cas_numbers": cas_numbers,
        "h_codes": h_codes,
        "p_codes": p_codes,
        "signal_word": signal,
        "product_name": product_name[:200],
        "supplier_name": supplier_name[:200],
        "revision_date": revision_date,
        "confidence": round(score, 3),
        "needs_review": score < 0.7,
    }
