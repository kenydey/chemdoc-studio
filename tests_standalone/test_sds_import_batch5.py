# -*- coding: utf-8 -*-
"""Batch 5 supplier SDS parser tests (slim, text layer only)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))
from services import sds_import  # noqa: E402

ZH = """化学品安全技术说明书
1. 化学品及企业标识
产品名称：乙醇
供应商名称：某某化工有限公司
修订日期：2026-01-15
2. 危险性概述
信号词：危险
H225 高度易燃液体和蒸气 H319 造成严重眼刺激
P210 远离热源 P233 保持容器密闭
3. 成分/组成信息
乙醇 CAS 64-17-5 含量 99%
4. 急救措施
吸入：移至空气新鲜处
14. 运输信息
UN1170
"""

EN = """SECTION 1: Identification
Product name: Ethanol
Supplier: Acme Chemicals
SECTION 2: Hazards identification
Signal word: Danger
H225 Highly flammable liquid
SECTION 3: Composition/information on ingredients
Ethanol CAS 64-17-5
"""


def test_parse_zh():
    r = sds_import.parse_supplier_sds(ZH)
    assert r["sections_found"] == 5
    assert r["cas_numbers"] == ["64-17-5"]
    assert r["h_codes"] == ["H225", "H319"]
    assert "P210" in r["p_codes"]
    assert r["signal_word"] == "危险"
    assert r["product_name"] == "乙醇"
    assert r["revision_date"] == "2026-01-15"
    assert 0 < r["confidence"] < 1


def test_parse_en_and_low_confidence():
    r = sds_import.parse_supplier_sds(EN)
    assert r["sections_found"] == 3
    assert r["signal_word"] == "危险"
    assert r["needs_review"] is True
    empty = sds_import.parse_supplier_sds("hello world")
    assert empty["sections_found"] == 0 and empty["confidence"] == 0
