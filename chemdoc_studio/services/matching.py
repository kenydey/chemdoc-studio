"""Pure matching logic for chemical substances (no Odoo dependency).

Used by the Odoo models and unit-tested standalone.
Scoring: exact name > alias exact > prefix > substring; CAS exact wins.
"""
import difflib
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
    if top <= FUZZY_MAX_SCORE:
        return ("ambiguous", None)  # fuzzy hit: human must confirm
    if len(scored) == 1 or top - scored[1][0] >= 100:
        return ("unique", scored[0][1])
    return ("ambiguous", None)


# -- batch 4: fuzzy fallback (zero-hit only, never auto-fills) ----------
# Pinyin needs a transliteration table for 131k rows; not bundled (see
# docs/PERMISSIONS_AND_MATCHING.md). Edit-distance + shared-character
# fallback covers typos like a wrong final character without new deps.
FUZZY_MAX_SCORE = 300  # below every exact/prefix/substring tier (>=450)


def fuzzy_score(query, row):
    """Typo-tolerant score in (0, FUZZY_MAX_SCORE]; 0 = not similar."""
    q = normalize(query)
    if not q or is_cas(query):
        return 0
    best = 0.0
    names = [normalize(row.get("name_zh")), normalize(row.get("name_en"))]
    names += [normalize(a) for a in
              re.split(r"[;；\n]", row.get("aliases") or "") if a.strip()]
    for name in names:
        if not name:
            continue
        ratio = difflib.SequenceMatcher(None, q, name).ratio()
        # shared-character overlap rescues short CJK names where one
        # wrong character halves the difflib ratio (2-char name: 0.5)
        shared = len(set(q) & set(name)) / max(len(set(q)), 1)
        best = max(best, ratio, shared * 0.8 if len(q) <= 4 else 0)
    if best < 0.5:
        return 0
    return int(FUZZY_MAX_SCORE * best)


def rank_fuzzy(query, rows, limit=20):
    scored = [(fuzzy_score(query, r), r) for r in rows]
    scored = [(s, r) for s, r in scored if s > 0]
    scored.sort(key=lambda x: (-x[0], len(x[1].get("name_zh") or ""),
                               x[1].get("cas") or ""))
    return scored[:limit]
