{
    "name": "ChemDoc Studio - SDS, COA & GHS Labels from Formula",
    "version": "20.0.0.3.0",
    "category": "Manufacturing",
    "summary": "Formula/BOM-driven MSDS (SDS), COA and GHS label generation for chemical industry",
    "description": "ChemDoc Studio: CAS auto-matching on BOM lines and product master data, "
                   "131k substance database bundled, PubChem fallback, formula-driven "
                   "16-section MSDS, COA and GHS labels (later batches).",
    "author": "ChemDoc Studio",
    "license": "OPL-1",
    "depends": ["mrp", "product", "stock", "mail"],
    "data": [
        "security/security_groups.xml",
        "security/ir.model.access.csv",
        "security/record_rules.xml",
        "report/msds_report.xml",
        "views/chemical_substance_views.xml",
        "views/product_template_views.xml",
        "views/msds_formula_line_views.xml",
        "views/msds_document_views.xml",
        "views/mrp_bom_views.xml",
        "views/res_config_settings_views.xml",
        "wizard/cas_match_wizard_views.xml",
        "views/menu_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": True,
}
