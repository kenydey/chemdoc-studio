# -*- coding: utf-8 -*-
"""MSDS document workflow: pure state-machine + fingerprint logic.

States (plan section 7): draft -> review -> published -> superseded.
Published content is locked; a formula change or a newer published
version supersedes it. Kept Odoo-free so it is standalone-testable;
models/msds_document.py enforces the same rules at the ORM layer.
"""
import hashlib
import json

STATES = ("draft", "review", "published", "superseded")

# action -> (allowed source states, target state)
TRANSITIONS = {
    "submit_review": (("draft",), "review"),
    "reject": (("review",), "draft"),
    "publish": (("review",), "published"),
    "supersede": (("published",), "superseded"),
}

# actions restricted to technician/admin (plan section 9); sales: none.
RESTRICTED_ACTIONS = frozenset(TRANSITIONS)


def can_transition(state, action):
    allowed, _target = TRANSITIONS.get(action, ((), None))
    return state in allowed


def next_state(state, action):
    """Target state, or None if the transition is not allowed."""
    allowed, target = TRANSITIONS.get(action, ((), None))
    return target if state in allowed else None


def is_locked(state):
    """Published/superseded content must not be edited in place."""
    return state in ("published", "superseded")


def next_version(existing_versions):
    """Next integer version given the versions already used (any state)."""
    used = [int(v) for v in existing_versions or [] if v]
    return max(used) + 1 if used else 1


def document_fingerprint(sections, classification, formula_fingerprint):
    """Sign-off fingerprint over generated content + formula identity.

    Order-insensitive for dict keys (json sort_keys); any change to a
    section text, the classification result or the formula changes it.
    """
    payload = json.dumps(
        {"sections": sections, "classification": classification,
         "formula": formula_fingerprint or ""},
        ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
