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

## Batch 1-2
- Formula table + one-way BOM sync (formula -> BOM only; BOM edits never
  write back; 100 kg base, 100% ±0.1 gate),
  MSDS invalidation on formula fingerprint change.
- GB 30000 classification engine port, 16-section MSDS builder,
  version/review/publish workflow, Chinese QWeb PDF, Sales published-only.

## Batch 2.5 (auto-retrieval, manifest 20.0.0.4.0)
- Bundled slim datasets (built by `tools/build_retrieval_data.py` from
  MSDS-Generator origin/main, sources embedded in each payload):
  OEL 2,576 rows (GBZ 2.1/EH40/OSHA/ACGIH/NIOSH/crosswalk, 37.5 KB gz),
  DNEL/PNEC 14,074 rows (ECHA/DGUV/NORMAN, 183 KB gz),
  transport 11,558 rows (GB 12268/ADR/IMDG/JT/T 617, 215 KB gz),
  ADR aquatic M-factor table, GHS01-09 pictogram PNG/SVG assets.
  Total data increment ~435 KB (plan estimate was 15-20 MB).
- ORM mirrors `chemical.oel` / `chemical.exposure` /
  `chemical.transport` + `chemical.retrieval.cache`; import on install
  and via 20.0.0.4.0 migration, idempotent (manual rows survive).
- Generation fills sections 8/11/12/14 from datasets + component GHS;
  gaps become pending items, never invented; mixture transport only
  asserted when component UN entries agree.
- External sources in Settings (enable/key-masked/base URL/timeout/
  priority/test-connection + test-all): PubChem GHS, EPA CTX, ECHA CLP,
  chemicals local library; degradation chain local -> priority sources
  -> pending, results cached and written back to `substance.ghs_json`.

## Batch 3 (COA + product detail + bilingual, manifest 20.0.0.5.0)
- COA: product-level template lines, batch COA linked to `stock.lot`
  (product-level allowed, marked), manual items (name/spec/result/unit/
  method), numeric spec auto-judgement (range/<=/>=/min/max), text spec
  manual verdict, draft->published lock (failing COA publishable,
  unjudged blocked), QWeb COA report with seal.
- Product Documents detail page: all products with MSDS status/version
  and COA status columns, MSDS/COA click-open buttons.
- Bilingual MSDS: English 16 sections (titles/labels/fixed texts,
  English H/P statements bundled 258 codes, EU CLP CC BY 4.0),
  per-language version sequence and supersede; company seal image +
  emergency phone on `res.company`, logo via external layout.
- Sales record rule extended to published COA only.

## Batch 3.5 (GHS labels, manifest 20.0.0.6.0)
- `ghs.label.template`: size presets/custom mm, layout
  (standard/small/transport), language (zh/en/bilingual), font size,
  element switches (pictograms/signal word/H/P/components/supplier/
  QR/logo/lot/production date/net content), default flag, product
  category scope, paperformat. Seeded: standard 100x150 zh (default),
  small 50x30, bilingual 100x150, transport 100x150.
- Label content comes ONLY from a published MSDS (hard rule, plan
  13.1): no published MSDS in the template language = print refused,
  bulk batches name every blocking product. Pictograms from bundled
  PNG assets; QR via native `/report/barcode/QR/`.
- Print entries: product form button, product list bulk action
  (Actions > Print GHS Labels), stock lot form (lot number on label),
  stock move line button; wizard picks template/products/lot/copies.
- `ghs.label.print.log` traceability: product/template/MSDS version/
  lot/copies/operator/source. Template edit technician/admin, Sales
  may print published products.

## Batch 4 (permissions audit + docs, manifest 20.0.0.7.0)
- Permission matrix audited statically; fixes: COA line record rule,
  Sales access to formula/COA template/OEL tables revoked, admin
  full access rows, settings/product action group guards in code,
  draft-COA status hidden from Sales, own-only label print log,
  root menu groups. See docs/PERMISSIONS_AND_MATCHING.md.
- Fuzzy matching fallback on zero hit (typo-tolerant candidates in
  wizard, never auto-fills); pinyin index evaluated and deferred.
- docs/DEPLOYMENT.md (install/upgrade/data update + batch 0-3.5
  acceptance checklist), docs/APP_STORE_CHECKLIST.md (icon,
  description page, name/trademark/data-rights checks pending).
