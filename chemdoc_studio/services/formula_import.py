# -*- coding: utf-8 -*-
"""Formula import from CSV/XLSX bytes -> normalized rows (pure)."""
from __future__ import annotations

import base64
import csv
import io
import re

def binary_bytes(value) -> bytes:
    if value is None:
        return b""
    if hasattr(value, "content"):
        return bytes(value.content or b"")
    if isinstance(value, str):
        return base64.b64decode(value)
    return bytes(value)


_HEADER_MAP = {
    "cas": ("cas", "cas号", "cas no", "cas no.", "cas_number", "cas number"),
    "name_zh": ("中文名", "中文名称", "名称", "组分", "chinese_name", "name_zh", "name"),
    "name_en": ("英文名", "英文名称", "english_name", "name_en", "english name"),
    "percent": ("百分比", "含量", "浓度", "percent", "percentage", "concentration", "%"),
    "function": ("作用", "功能", "用途", "function", "role"),
    "raw": ("原料产品", "原料编码", "原料", "raw_product", "raw", "default_code", "物料编码"),
}
_VALID_CAS = re.compile(r"^\d{2,7}-\d{2}-\d$")


def _norm_header(value):
    return re.sub(r"[\s_\-\*（）()]+", "", str(value or "").strip().lower())


_NORM_MAP = {}
for _key, _names in _HEADER_MAP.items():
    for _n in _names:
        _NORM_MAP[_norm_header(_n)] = _key


def _decode(data):
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def _parse_number(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace("%", "").replace("％", "").replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        m = re.search(r"[-+]?\d+(?:\.\d+)?", text)
        return float(m.group()) if m else None


def parse_rows(rows):
    """rows: list of raw cell lists (first non-empty row = header)."""
    cleaned = [[str(c).strip() if c is not None else "" for c in row]
               for row in rows or []]
    cleaned = [r for r in cleaned if any(r)]
    if not cleaned:
        return []
    header_idx = 0
    columns = {}
    for idx, cell in enumerate(cleaned[0]):
        key = _NORM_MAP.get(_norm_header(cell))
        if key and key not in columns:
            columns[key] = idx
    if "percent" not in columns and "name_zh" not in columns:
        # header missing: assume CAS, 中文名, 英文名, 百分比, 作用
        header_idx = -1
        columns = {"cas": 0, "name_zh": 1, "name_en": 2,
                   "percent": 3, "function": 4, "raw": 5}
    out = []
    for row in cleaned[header_idx + 1:]:
        def get(key):
            idx = columns.get(key)
            if idx is None or idx >= len(row):
                return ""
            return str(row[idx] or "").strip()
        cas = get("cas")
        name_zh = get("name_zh")
        name_en = get("name_en")
        percent = _parse_number(get("percent"))
        if not any((cas, name_zh, name_en, percent)):
            continue
        out.append({
            "cas_number": cas,
            "name_zh": name_zh,
            "name_en": name_en,
            "percent": percent,
            "function": get("function"),
            "raw_hint": get("raw"),
            "errors": [],
        })
    for idx, line in enumerate(out, start=1):
        if line["cas_number"] and not _VALID_CAS.match(line["cas_number"]):
            line["errors"].append("第 %d 行 CAS 格式不正确：%s"
                                  % (idx, line["cas_number"]))
        if line["percent"] is None:
            line["errors"].append("第 %d 行缺少百分比" % idx)
        elif not 0 < line["percent"] <= 100:
            line["errors"].append("第 %d 行百分比需在 0-100 之间" % idx)
        if not any((line["cas_number"], line["name_zh"], line["name_en"])):
            line["errors"].append("第 %d 行缺少名称/CAS" % idx)
    return out


def parse_csv_bytes(data):
    text = _decode(data)
    reader = csv.reader(io.StringIO(text))
    return parse_rows([row for row in reader])


def parse_xlsx_bytes(data):
    try:
        import openpyxl
    except ImportError:
        raise ValueError("未安装 openpyxl，无法解析 .xlsx；请改用 CSV 文件。")
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True,
                                data_only=True)
    sheet = wb.active
    rows = [list(r) for r in sheet.iter_rows(values_only=True)]
    return parse_rows(rows)


def parse_file(filename, data):
    name = (filename or "").lower()
    if name.endswith(".xlsx"):
        return parse_xlsx_bytes(data)
    if name.endswith(".xls"):
        raise ValueError("不支持旧版 .xls，请另存为 .xlsx 或 .csv。")
    return parse_csv_bytes(data)


def preview_lines(lines, limit=200):
    out = []
    for idx, line in enumerate((lines or [])[:limit], start=1):
        out.append("%d. CAS %s | 中文: %s | 英文: %s | %s%% | 作用: %s | 原料: %s%s"
                   % (idx, line.get("cas_number") or "-",
                      line.get("name_zh") or "-", line.get("name_en") or "-",
                      ("%g" % line["percent"]) if line.get("percent") is not None else "?",
                      line.get("function") or "-", line.get("raw_hint") or "-",
                      ("  [错误: %s]" % "；".join(line["errors"]))
                      if line.get("errors") else ""))
    return "\n".join(out)
