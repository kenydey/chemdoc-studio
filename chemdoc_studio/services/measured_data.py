# -*- coding: utf-8 -*-
"""Measured product data -> classification mixture_properties
(batch 5, plan sec. 14). Measured values override component-derived
estimates in the GB 30000 engine (flash point decides Flam. Liq.
category, viscosity gates aspiration, pH feeds corrosion checks).
Only non-empty values are passed; nothing is invented.
"""

# product field -> engine/section key
FIELD_MAP = {
    "measured_flash_point_c": "flash_point_c",
    "measured_boiling_point_c": "boiling_point_c",
    "measured_ph": "ph",
    "measured_viscosity_mm2_s": "kinematic_viscosity_mm2_s",
    "measured_relative_density": "relative_density",
    "measured_appearance": "appearance",
    "measured_odor": "odor",
    "measured_solubility": "solubility",
    "measured_physical_state": "mixture_physical_state",
    # mixture test data (Stage 3): direct evidence overrides component additivity
    "measured_mixture_skin_corr": "mixture_skin_corr_category",
    "measured_mixture_skin_irrit": "mixture_skin_irrit_category",
    "measured_mixture_eye_dam": "mixture_eye_dam_category",
    "measured_mixture_eye_irrit": "mixture_eye_irrit_category",
    "measured_mixture_ld50_oral": "mixture_ld50_oral",
    "measured_mixture_ld50_dermal": "mixture_ld50_dermal",
    "measured_mixture_lc50_inhalation": "mixture_lc50_inhalation",
    "measured_mixture_inhalation_form": "mixture_inhalation_form",
    "measured_oxidizing_category": "oxidizing_category",
    "measured_oxidizing_form": "oxidizing_form",
    "measured_corrosive_to_metals": "corrosive_to_metals",
    "measured_flammable_solid_category": "flammable_solid_category",
    "measured_self_heating_category": "self_heating_category",
    "measured_water_reactive_category": "water_reactive_category",
}


def mixture_properties(values):
    """values: {product_field: value} -> engine mixture_properties."""
    props = {}
    for field, key in FIELD_MAP.items():
        value = (values or {}).get(field)
        if value in (None, "", False):
            continue
        props[key] = value
    return props


def validate_measured(values):
    """Sanity ranges; returns error strings (empty = ok)."""
    errors = []
    v = values or {}
    ph = v.get("measured_ph")
    if ph not in (None, "", False) and not 0 <= float(ph) <= 14:
        errors.append("Measured pH must be within 0-14.")
    for field in ("measured_viscosity_mm2_s",
                  "measured_relative_density"):
        val = v.get(field)
        if val not in (None, "", False) and float(val) <= 0:
            errors.append("%s must be positive." % field)
    return errors
