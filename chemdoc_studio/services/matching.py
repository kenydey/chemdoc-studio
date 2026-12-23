"""Pure matching logic for chemical substances (no Odoo dependency).

Used by the Odoo models and unit-tested standalone.
Scoring: exact name > alias exact > prefix > substring; CAS exact wins.
"""
import re

CAS_RE = re.compile(r"^\d{2,7}-\d{2}-\d$")


def is_cas(text):
    return bool(text and CAS_RE.match(text.strip()))


def normalize(text):
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def score_candidate(query, row):
    """row: dict with cas/name_zh/name_en/aliases. Returns int score, 0=no hit."""
    q = normalize(query)
    if not q:
        return 0
    if is_cas(query):
        return 1000 if row.get("cas") == query.strip() else 0
    names = [normalize(row.get("name_zh")), normalize(row.get("name_en"))]
    aliases = [normalize(a) for a in re.split(r"[;；\n]", row.get("aliases") or "") if a.strip()]
    best = 0
    for name in names:
        if not name:
            continue
        if name == q:
            best = max(best, 900)
        elif name.startswith(q):
            best = max(best, 700)
        elif q in name:
            best = max(best, 500)
    for alias in aliases:
        if alias == q:
            best = max(best, 850)
        elif alias.startswith(q):
            best = max(best, 650)
        elif q in alias:
            best = max(best, 450)
    # hazard-table rows (with category) rank slightly higher, per plan
    if best and row.get("hazard_category"):
        best += 10
    return best


def rank_candidates(query, rows, limit=20):
    scored = [(score_candidate(query, r), r) for r in rows]
    scored = [(s, r) for s, r in scored if s > 0]
    scored.sort(key=lambda x: (-x[0], len(x[1].get("name_zh") or ""), x[1].get("cas") or ""))
    return scored[:limit]


def classify_match(scored):
    """scored: [(score,row),...] sorted desc. Returns ('unique'|'ambiguous'|'none', row|None)."""
    if not scored:
        return ("none", None)
    top = scored[0][0]
    if len(scored) == 1 or top - scored[1][0] >= 100:
        return ("unique", scored[0][1])
    return ("ambiguous", None)
