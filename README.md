# ChemDoc Studio — SDS, COA & GHS Labels from Formula

Odoo 20 addon (Community/Enterprise compatible, OPL-1) for chemical industry:
formula/BOM-driven MSDS (SDS), COA and GHS label generation.

## Batch 0 (this delivery)
- `chemical.substance` model + bundled substance database
  (`chemdoc_studio/data/substances.json.gz`, 131,587 rows, 5.0 MB gz,
  merged from MSDS-Generator common_chemicals + hazard table), imported by
  `post_init_hook` in batches; pg_trgm indexes when available.
- CAS auto-matching on `mrp.bom.line` and `product.template`
  (CAS exact / Chinese / English / alias, relevance ranking,
  ambiguous or zero-hit opens candidate wizard).
- Settings page (Settings > ChemDoc Studio): PubChem enable/base URL/timeout,
  test-connection probe; EPA CTX key field reserved (masked).
- PubChem fallback on explicit click, results cached into substance table.

## Not yet verified
- Not installed on a real Odoo 20 instance (no instance in build sandbox):
  view inheritance anchors (`product.product_template_only_form_view`,
  `mrp.mrp_bom_line_form_view`), settings app block syntax, and import
  duration on PostgreSQL need verification on target instance (batch 0
  acceptance step 1 per plan).

## Standalone tests
`python3 -m unittest discover -s tests_standalone -v`
