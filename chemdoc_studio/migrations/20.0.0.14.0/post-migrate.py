def migrate(cr, version):
    if not version:
        return
    # Existing formula lines: link substance from raw material product if
    # missing, then fill CAS and the new display names from the substance.
    cr.execute("""
        UPDATE msds_formula_line l
           SET substance_id = p.substance_id
          FROM product_template p
         WHERE p.id = l.raw_product_id
           AND l.substance_id IS NULL
           AND p.substance_id IS NOT NULL
    """)
    cr.execute("""
        UPDATE msds_formula_line l
           SET substance_id = s.id
          FROM chemical_substance s
         WHERE l.substance_id IS NULL
           AND l.cas_number IS NOT NULL
           AND lower(trim(l.cas_number)) = lower(s.cas)
    """)
    cr.execute("""
        UPDATE msds_formula_line l
           SET cas_number = s.cas,
               substance_name_zh = s.name_zh,
               substance_name_en = s.name_en
          FROM chemical_substance s
         WHERE s.id = l.substance_id
    """)
