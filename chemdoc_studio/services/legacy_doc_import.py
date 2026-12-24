# -*- coding: utf-8 -*-
"""Legacy MSDS/TDS file import: PDF/Word(docx)/TXT/JSON -> structured data."""
from __future__ import annotations

import base64
import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET

from . import sds_import

TDS_SECTION_TITLES = [
    "产品简介", "产品应用", "所需化学品", "使用指导", "槽液控制",
    "设备材料", "储存", "劳动防护及环境保护", "废水处理",
]
TDS_ALIASES = {
    1: ("产品简介", "产品概述", "产品介绍", "产品说明", "简介"),
    2: ("产品应用", "应用领域", "应用范围", "用途", "适用范围"),
    3: ("所需化学品", "所需化学药品", "化学品需求", "配套化学品", "配套原料", "所需原料"),
    4: ("使用指导", "使用指南", "使用方法", "操作指导", "操作说明", "使用说明"),
    5: ("槽液控制", "槽液管理", "槽液参数", "控制参数", "槽液维护"),
    6: ("设备材料", "设备与材料", "设备及材料", "推荐设备", "设备要求"),
    7: ("储存", "存储", "贮存", "包装储存", "储存条件", "包装与储存"),
    8: ("劳动防护及环境保护", "劳动及环境保护", "劳动防护与环境", "安全与环保", "劳动防护"),
    9: ("废水处理", "污水处理", "废液处理", "排放处理", "废水排放"),
}
_PREFIX_RE = re.compile(
    r"^\s*(?:\d+[.、．)\]]\s*|[一二三四五六七八九][、.．]\s*|第[一二三四五六七八九\d]+[节部分]\s*)+")
_CAS_RE = re.compile(r"^\d{2,7}-\d{2}-\d$")
_COLON_RE = re.compile(r"^(.+?)[:：]\s*(.*)$")


def binary_bytes(value) -> bytes:
    if value is None:
        return b""
    if hasattr(value, "content"):
        return bytes(value.content or b"")
    if isinstance(value, str):
        return base64.b64decode(value)
    return bytes(value)


def _extract_docx(data: bytes) -> str:
    """Read Word .docx text + tables using only stdlib (zip + XML)."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        xml = zf.read("word/document.xml")
    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    body = root.find("w:body", ns)
    lines = []
    for child in list(body) if body is not None else []:
        tag = child.tag.split("}")[-1]
        if tag == "p":
            texts = [t.text or "" for t in child.findall(".//w:t", ns)]
            line = "".join(texts).strip()
            if line:
                lines.append(line)
        elif tag == "tbl":
            for tr in child.findall("w:tr", ns):
                cells = []
                for tc in tr.findall("w:tc", ns):
                    txt = "".join(t.text or "" for t in tc.findall(".//w:t", ns)).strip()
                    cells.append(txt)
                if any(cells):
                    lines.append("\t".join(cells))
    return "\n".join(lines)


def _extract_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        from PyPDF2 import PdfReader
    reader = PdfReader(io.BytesIO(data))
    parts = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception:
            continue
    return "\n".join(parts)


def _extract_txt(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def extract_file(filename: str, data: bytes) -> str:
    name = (filename or "").lower()
    if name.endswith(".docx"):
        return _extract_docx(data)
    if name.endswith(".pdf"):
        return _extract_pdf(data)
    if name.endswith((".txt", ".md", ".csv")):
        return _extract_txt(data)
    if name.endswith(".json"):
        try:
            obj = json.loads(_extract_txt(data))
        except ValueError:
            return ""
        if isinstance(obj, dict) and obj.get("raw_text"):
            return str(obj.get("raw_text"))
        if isinstance(obj, dict) and isinstance(obj.get("sections"), list):
            lines = []
            for sec in obj["sections"]:
                if not isinstance(sec, dict):
                    continue
                lines.append(str(sec.get("title") or ""))
                for row in sec.get("rows") or sec.get("blocks") or []:
                    if isinstance(row, (list, tuple)) and len(row) >= 2:
                        lines.append("%s：%s" % (row[0], row[1]))
            return "\n".join(lines)
        return json.dumps(obj, ensure_ascii=False)
    # try PDF-like binary fallback
    if data[:4] == b"%PDF":
        return _extract_pdf(data)
    return _extract_txt(data)


def _rows_from_lines(lines):
    rows = []
    for raw in lines or []:
        line = raw.strip()
        if not line:
            continue
        m = _COLON_RE.match(line)
        if m:
            rows.append([m.group(1).strip(), m.group(2).strip()])
        elif rows:
            rows[-1][1] = (rows[-1][1] + "\n" + line).strip()
        else:
            rows.append(["内容", line])
    return rows


def parse_msds_text(text: str):
    """Split legacy MSDS text into Odoo MSDS 16-section JSON list."""
    text = text or ""
    raw = sds_import.split_sections(text)
    sections = []
    for i, title in enumerate(sds_import.SECTION_TITLES_ZH, start=1):
        body = raw.get(i, "")
        rows = _rows_from_lines(body.splitlines())
        sections.append({"number": i, "title": title, "rows": rows})
    return {
        "sections": sections,
        "sections_found": sum(1 for s in sections if s["rows"]),
        "source_lang": "zh_CN" if any(s["rows"] for s in sections[:3]) else "unknown",
    }


def _norm_heading(line: str) -> str:
    s = _PREFIX_RE.sub("", (line or "").strip())
    s = re.sub(r"\s+", "", s).strip("：:.")
    return s


def _match_tds_heading(line: str):
    raw = (line or "").strip()
    if not raw or len(raw) > 60:
        return None
    norm = _norm_heading(raw)
    if not norm:
        return None
    for idx, aliases in TDS_ALIASES.items():
        for alias in aliases:
            if norm == alias or (len(norm) >= 3 and norm in alias) or (len(alias) >= 4 and alias in norm):
                return idx
    return None


def _tds_body(lines):
    """Return (content_text, table_json_text) for a section body."""
    clean = [l.rstrip() for l in lines if (l or "").strip()]
    if not clean:
        return "", ""
    table_lines = [l for l in clean if "\t" in l or re.search(r" {2,}", l)]
    if len(table_lines) >= 2:
        cols = [c.strip() for c in re.split(r"\t| {2,}", table_lines[0].strip()) if c.strip()]
        rows = []
        for line in table_lines[1:]:
            cells = [c.strip() for c in re.split(r"\t| {2,}", line.strip())]
            cells = [c for c in cells if c != ""]
            if not cells:
                continue
            if len(cols) >= 2 and len(cells) >= 2:
                rows.append({"label": cells[0], "values": cells[1:]})
            elif len(cells) == 1:
                rows.append({"label": cells[0], "values": []})
        if rows and cols:
            return "", json.dumps({"columns": cols, "rows": rows},
                                  ensure_ascii=False)
    return "\n".join(clean), ""


def parse_tds_text(text: str):
    """Split legacy TDS text into 9 canonical sections with text/table."""
    lines = (text or "").splitlines()
    found = {}
    current = None
    buf = []
    order = []
    for line in lines:
        idx = _match_tds_heading(line)
        if idx:
            if current is not None:
                found[current] = buf
            current = idx
            buf = []
            if idx not in order:
                order.append(idx)
            continue
        if current is not None:
            buf.append(line)
    if current is not None:
        found[current] = buf
    sections = []
    for i, title in enumerate(TDS_SECTION_TITLES, start=1):
        content, table_json = _tds_body(found.get(i, []))
        sections.append({
            "section_key": "section%d" % i,
            "title": title,
            "content": content,
            "table_json": table_json,
        })
    return {
        "sections": sections,
        "sections_found": len(order),
        "source_lang": "zh_CN",
    }


def preview_text(text: str, limit: int = 2500) -> str:
    text = (text or "").strip()
    return text[:limit] + ("\n...（已截断）" if len(text) > limit else "")
