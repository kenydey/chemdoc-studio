from odoo import api, fields, models

from ..services import matching


class ChemicalSubstance(models.Model):
    _name = "chemical.substance"
    _description = "Chemical Substance"
    _order = "name_zh, cas"
    _rec_name = "name_zh"
    _rec_names_search = ["name_zh", "name_en", "cas", "aliases"]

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

    def write(self, vals):
        res = super().write(vals)
        if (set(vals) & {"ghs_json", "hazard_category", "name_zh",
                         "name_en", "cas"}
                and not self.env.context.get("chemdoc_syncing")):
            lines = self.env["msds.formula.line"].sudo().search([
                "|", ("substance_id", "in", self.ids),
                ("raw_product_id.substance_id", "in", self.ids)])
            parents = lines.mapped("product_tmpl_id")
            if parents:
                self.env["msds.formula.line"].sudo().with_context(
                    chemdoc_recomputing_hazard=True
                )._chemdoc_recompute_hazard_status(parents)
        return res

    @api.depends("name_zh", "name_en", "cas")
    def _compute_display_name(self):
        for rec in self:
            parts = [str(p).strip() for p in (rec.name_zh, rec.name_en, rec.cas)
                     if p]
            rec.display_name = " | ".join(parts) or ("chemical.substance,%s" % rec.id)

    _sql_constraints = [
        ("cas_unique", "unique(cas)", "CAS number must be unique."),
    ]

    @api.model
    def name_search(self, name='', domain=None, operator='ilike', limit=100):
        """Ranked search for many2one dropdowns: exact CAS / names first."""
        domain = list(domain or [])
        if not name:
            return super().name_search(name=name, domain=domain,
                                       operator=operator, limit=limit)
        scored = self.search_candidates(name, limit=200)
        if not scored:
            return []
        ids = [rec.id for _score, rec in scored]
        records = self.search([("id", "in", ids)] + domain)
        by_id = {rec.id: rec for rec in records}
        result = []
        for _score, rec in scored:
            rec = by_id.get(rec.id)
            if rec:
                result.append((rec.id, rec.display_name))
                if limit and len(result) >= limit:
                    break
        return result

    @api.model
    def search_candidates(self, query, limit=50):
        """Return [(score, record), ...] ranked by matching.score_candidate."""
        query = (query or "").strip()
        if not query:
            return []
        if matching.is_cas(query):
            rec = self.search([("cas", "=ilike", query)], limit=1)
            return [(1000, rec)] if rec else []
        # Exact matches first (short, indexed queries), then prefix and substring.
        exact = self.search([
            "|", "|", ("name_zh", "=ilike", query),
            ("name_en", "=ilike", query), ("aliases", "=ilike", query),
        ], limit=max(limit, 50))
        prefix = self.search([
            "|", "|", ("name_zh", "=ilike", query + "%"),
            ("name_en", "=ilike", query + "%"),
            ("aliases", "=ilike", query + "%"),
        ], limit=500)
        pool = {r.id: r for r in exact}
        pool.update({r.id: r for r in prefix})
        records = self.search([
            "|", "|", "|",
            ("name_zh", "ilike", query),
            ("name_en", "ilike", query),
            ("aliases", "ilike", query),
            ("cas", "ilike", query),
        ], limit=500)
        pool.update({r.id: r for r in records})
        records = list(pool.values())
        rows = {r.id: {"cas": r.cas, "name_zh": r.name_zh, "name_en": r.name_en,
                       "aliases": r.aliases, "hazard_category": r.hazard_category}
                for r in records}
        scored = [(matching.score_candidate(query, rows[r.id]), r) for r in records]
        scored = [(s, r) for s, r in scored if s > 0]
        if scored:
            scored.sort(key=lambda x: (-x[0],
                                       len(x[1].name_zh or ""),
                                       x[1].cas or ""))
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
