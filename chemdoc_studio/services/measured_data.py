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
    # Stage 5: physical / health / eco mixture tests (Generator parity)
    "measured_flammable_gas_category": "flammable_gas_category",
    "measured_lower_flame_limit": "lower_flame_limit",
    "measured_upper_flame_limit": "upper_flame_limit",
    "measured_aerosol_category": "aerosol_category",
    "measured_gas_under_pressure": "gas_under_pressure",
    "measured_explosive_division": "explosive_division",
    "measured_explosive_compatibility_group": "explosive_compatibility_group",
    "measured_desensitized_explosive_category": "desensitized_explosive_category",
    "measured_self_reactive_category": "self_reactive_category",
    "measured_organic_peroxide_category": "organic_peroxide_category",
    "measured_pyrophoric_liquid": "pyrophoric_liquid",
    "measured_pyrophoric_solid": "pyrophoric_solid",
    "measured_mixture_stot_se_category": "mixture_stot_se_category",
    "measured_mixture_stot_re_category": "mixture_stot_re_category",
    "measured_mixture_skin_sens_category": "mixture_skin_sens_category",
    "measured_mixture_resp_sens_category": "mixture_resp_sens_category",
    "measured_mixture_carc_category": "mixture_carc_category",
    "measured_mixture_muta_category": "mixture_muta_category",
    "measured_mixture_repr_category": "mixture_repr_category",
    "measured_mixture_aspiration_category": "mixture_aspiration_category",
    "measured_mixture_ec50_acute": "mixture_ec50_acute",
    "measured_mixture_noec_chronic": "mixture_noec_chronic",
    # evidence metadata (kept in mixture assessment for review)
    "measured_data_source": "source",
    "measured_test_method": "method",
    "measured_test_date": "test_date",
    "measured_test_report_no": "report_id",
    "measured_lab": "laboratory",
    "measured_notes": "notes",
}

EVIDENCE_FIELDS = (
    "measured_data_source", "measured_test_method", "measured_test_date",
    "measured_test_report_no", "measured_lab",
)


def has_mixture_tests(values):
    """True when any direct mixture test category/endpoint is filled."""
    keys = (
        "measured_mixture_skin_corr", "measured_mixture_skin_irrit",
        "measured_mixture_eye_dam", "measured_mixture_eye_irrit",
        "measured_mixture_ld50_oral", "measured_mixture_ld50_dermal",
        "measured_mixture_lc50_inhalation", "measured_oxidizing_category",
        "measured_corrosive_to_metals", "measured_flammable_solid_category",
        "measured_self_heating_category", "measured_water_reactive_category",
        "measured_flammable_gas_category", "measured_lower_flame_limit",
        "measured_upper_flame_limit", "measured_aerosol_category",
        "measured_gas_under_pressure", "measured_explosive_division",
        "measured_desensitized_explosive_category",
        "measured_self_reactive_category",
        "measured_organic_peroxide_category", "measured_pyrophoric_liquid",
        "measured_pyrophoric_solid", "measured_mixture_stot_se_category",
        "measured_mixture_stot_re_category",
        "measured_mixture_skin_sens_category",
        "measured_mixture_resp_sens_category", "measured_mixture_carc_category",
        "measured_mixture_muta_category", "measured_mixture_repr_category",
        "measured_mixture_aspiration_category",
        "measured_mixture_ec50_acute", "measured_mixture_noec_chronic",
    )
    values = values or {}
    for key in keys:
        val = values.get(key)
        if val not in (None, "", False, 0, 0.0):
            return True
    return False


def missing_evidence(values):
    labels = {
        "measured_data_source": "数据来源",
        "measured_test_method": "试验方法/标准",
        "measured_test_date": "试验日期",
        "measured_test_report_no": "试验报告编号",
    }
    values = values or {}
    return [label for field, label in labels.items()
            if values.get(field) in (None, "", False)]


def mixture_properties(values):
    """values: {product_field: value} -> engine mixture_properties."""
    props = {}
    for field, key in FIELD_MAP.items():
        value = (values or {}).get(field)
        if value in (None, "", False):
            continue
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        if value is False:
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
                  "measured_relative_density", "measured_mixture_ec50_acute",
                  "measured_mixture_noec_chronic"):
        val = v.get(field)
        if val not in (None, "", False) and float(val) <= 0:
            errors.append("%s must be positive." % field)
    for field in ("measured_lower_flame_limit", "measured_upper_flame_limit"):
        val = v.get(field)
        if val not in (None, "", False) and not 0 <= float(val) <= 100:
            errors.append("%s must be within 0-100%%." % field)
    lfl = v.get("measured_lower_flame_limit")
    ufl = v.get("measured_upper_flame_limit")
    if lfl not in (None, "", False) and ufl not in (None, "", False):
        if float(lfl) > float(ufl):
            errors.append("LFL must not be greater than UFL.")
    return errors
