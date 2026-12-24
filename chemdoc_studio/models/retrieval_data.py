# -*- coding: utf-8 -*-
"""ORM mirrors of bundled retrieval datasets (plan 12.1) + cache (12.2).

Rows are imported from data/*.json.gz by hooks.import_retrieval_data
(post-init and 20.0.0.4.0 migration). Generation reads the pure service
layer (same rows); these models give users a searchable in-Odoo view
and a place for manual corrections (source=manual rows survive
re-import: import only adds missing keys).
"""
from odoo import fields, models


class ChemicalOel(models.Model):
    _name = "chemical.oel"
    _description = "Occupational Exposure Limit"
    _order = "cas, source, limit_type"

    cas = fields.Char("CAS Number", required=True, index=True)
    source = fields.Char("Standard / Source", required=True, index=True)
    region = fields.Char("Region")
    limit_type = fields.Char("Limit Type")
    value = fields.Char("Limit Value", required=True)
    name = fields.Char("Substance Name")
    note = fields.Text("Note")


class ChemicalExposure(models.Model):
    _name = "chemical.exposure"
    _description = "DNEL / PNEC Exposure Value"
    _order = "cas, kind, detail"

    cas = fields.Char("CAS Number", required=True, index=True)
    kind = fields.Selection([("DNEL", "DNEL"), ("PNEC", "PNEC")],
                            required=True)
    detail = fields.Char("Route / Compartment")
    value = fields.Char("Value", required=True)
    source = fields.Char("Source")
    name = fields.Char("Substance Name")


class ChemicalTransport(models.Model):
    _name = "chemical.transport"
    _description = "Dangerous Goods Transport Entry"
    _order = "mode, un_number"

    mode = fields.Selection(
        [("GB12268", "GB 12268"), ("ADR", "ADR"), ("IMDG", "IMDG"),
         ("JTT617", "JT/T 617")], required=True, index=True)
    un_number = fields.Char("UN Number", required=True, index=True)
    name_cn = fields.Char("Chinese Name")
    name_en = fields.Char("English Name")
    hazard_class = fields.Char("Hazard Class")
    sub_risk = fields.Char("Subsidiary Risk / Labels")
    packing_group = fields.Char("Packing Group")
    marine_pollutant = fields.Boolean("Marine Pollutant")
    notes = fields.Char("Notes")
    special_provisions = fields.Char("Special Provisions")
    limited_quantity = fields.Char("Limited Quantity")
    excepted_quantity = fields.Char("Excepted Quantity")
    packaging = fields.Text("Packaging Instructions")
    special_packaging = fields.Char("Special Packaging Provisions")
    tank = fields.Text("Tank Instructions")
    tank_special = fields.Text("Tank Special Provisions")
    hazard_id = fields.Char("Hazard Identification Number")
    transport_category = fields.Char("Transport Category")


class ChemicalRetrievalCache(models.Model):
    _name = "chemical.retrieval.cache"
    _description = "External Retrieval Cache"
    _order = "cas, source"

    cas = fields.Char("CAS Number", required=True, index=True)
    source = fields.Char("Source", required=True)
    payload_json = fields.Text("Payload (JSON)")
    retrieved_date = fields.Date("Retrieved On", required=True)

    _sql_constraints = [
        ("cas_source_unique", "unique(cas, source)",
         "One cache entry per CAS and source."),
    ]
