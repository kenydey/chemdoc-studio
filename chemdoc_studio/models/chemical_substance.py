from odoo import api, fields, models

from ..services import matching


class ChemicalSubstance(models.Model):
    _name = "chemical.substance"
    _description = "Chemical Substance"
    _order = "name_zh, cas"

    cas = fields.Char("CAS Number", required=True, index=True)
    name_zh = fields.Char("Chinese Name", index=True)
    name_en = fields.Char("English Name", index=True)
    mf = fields.Char("Molecular Formula")
    aliases = fields.Text("Aliases")
    hazard_category = fields.Text("Hazard Category")
    ghs_json = fields.Text(
        "GHS Data (JSON)",
        help="Component GHS data for the GB 30000 engine: "
             "{ghs_classification: [...], h_codes: [...], "
             "acute_endpoints: [...], m_factor: ...}. Filled manually "
             "now; batch 2.5 auto-retrieval writes it.")
    source = fields.Selection(
        [("local", "Bundled Database"), ("pubchem", "PubChem"),
         ("manual", "Manual")], default="local", required=True)

    _sql_constraints = [
        ("cas_unique", "unique(cas)", "CAS number must be unique."),
    ]

    @api.model
    def search_candidates(self, query, limit=50):
        """Return [(score, record), ...] ranked by matching.score_candidate."""
        query = (query or "").strip()
        if not query:
            return []
        if matching.is_cas(query):
            rec = self.search([("cas", "=", query)], limit=1)
            return [(1000, rec)] if rec else []
        domain = ["|", "|", "|",
                  ("name_zh", "ilike", query),
                  ("name_en", "ilike", query),
                  ("aliases", "ilike", query),
                  ("cas", "ilike", query)]
        records = self.search(domain, limit=500)
        rows = {r.id: {"cas": r.cas, "name_zh": r.name_zh, "name_en": r.name_en,
                       "aliases": r.aliases, "hazard_category": r.hazard_category}
                for r in records}
        scored = [(matching.score_candidate(query, rows[r.id]), r) for r in records]
        scored = [(s, r) for s, r in scored if s > 0]
        if scored:
            scored.sort(key=lambda x: -x[0])
            return scored[:limit]
        # Batch 4 fuzzy fallback: typo-tolerant candidates for the
        # wizard only; fuzzy scores never auto-fill (classify_match).
        head = query[:1]
        records = self.search(
            ["|", "|", ("name_zh", "ilike", head),
             ("name_en", "ilike", head), ("aliases", "ilike", head)],
            limit=2000)
        rows = {r.id: {"cas": r.cas, "name_zh": r.name_zh,
                       "name_en": r.name_en, "aliases": r.aliases,
                       "hazard_category": r.hazard_category}
                for r in records}
        fuzzy = [(matching.fuzzy_score(query, rows[r.id]), r)
                 for r in records]
        fuzzy = [(s, r) for s, r in fuzzy if s > 0]
        fuzzy.sort(key=lambda x: (-x[0],
                                  len(x[1].name_zh or ""), x[1].cas or ""))
        return fuzzy[:limit]
