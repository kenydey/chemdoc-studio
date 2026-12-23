# -*- coding: utf-8 -*-
"""Batch 5 review-reminder date logic tests."""
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "chemdoc_studio"))
from services import review_reminder as rr  # noqa: E402


def test_due_date_and_leap():
    assert rr.review_due_date(datetime.date(2026, 12, 23), 5) == \
        datetime.date(2031, 12, 23)
    assert rr.review_due_date(datetime.date(2028, 2, 29), 5) == \
        datetime.date(2033, 2, 28)
    assert rr.review_due_date(None) is None


def test_status_and_reminder_gate():
    today = datetime.date(2026, 12, 23)
    assert rr.due_status(datetime.date(2026, 12, 1), today) == "overdue"
    assert rr.due_status(datetime.date(2027, 2, 1), today) == "due_soon"
    assert rr.due_status(datetime.date(2030, 1, 1), today) == "ok"
    assert rr.needs_reminder("published", datetime.date(2026, 12, 1),
                             today)
    assert not rr.needs_reminder("superseded",
                                 datetime.date(2026, 12, 1), today)
