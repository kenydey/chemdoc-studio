# -*- coding: utf-8 -*-
"""MSDS review-due reminder logic (batch 5, plan sec. 14).

Published MSDS gets a review-due date = approval + N years
(configurable in Settings, default 5). The daily cron creates a
mail.activity when due within the warning window or overdue.
Pure date logic, Odoo-free.
"""
import datetime

DEFAULT_REVIEW_YEARS = 5
DEFAULT_WARN_DAYS = 90


def review_due_date(approved_date, years=DEFAULT_REVIEW_YEARS):
    if not approved_date:
        return None
    if isinstance(approved_date, datetime.datetime):
        approved_date = approved_date.date()
    try:
        return approved_date.replace(year=approved_date.year + int(years))
    except ValueError:  # Feb 29
        return approved_date.replace(year=approved_date.year + int(years),
                                     day=28)


def due_status(due_date, today, warn_days=DEFAULT_WARN_DAYS):
    """'overdue' | 'due_soon' | 'ok' | 'unknown'."""
    if not due_date:
        return "unknown"
    if isinstance(due_date, datetime.datetime):
        due_date = due_date.date()
    if isinstance(today, datetime.datetime):
        today = today.date()
    if due_date < today:
        return "overdue"
    if (due_date - today).days <= int(warn_days):
        return "due_soon"
    return "ok"


def needs_reminder(state, due_date, today, warn_days=DEFAULT_WARN_DAYS):
    return state == "published" and due_status(
        due_date, today, warn_days) in ("overdue", "due_soon")
