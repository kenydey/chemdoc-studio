# -*- coding: utf-8 -*-
"""SDS consistency validation (batch 5, plan sec. 14).

Pre-publish gate: classification <-> H/P <-> pictograms <-> signal
word <-> transport, plus 16-section completeness. Errors block
publishing; warnings are shown for review. Pure logic over the
assessment dict + sections list stored on msds.document.
"""
import re

# H-code prefix -> expected pictogram (subset with unambiguous mapping;
# precedence rules in the engine may legitimately drop GHS07, so
# missing GHS07 is a warning, missing others an error).
EXPECTED_PICTOGRAM = [
    (re.compile(r"^H22[0-8]$"), "GHS02"),   # flammable
    (re.compile(r"^H27[0-2]$"), "GHS03"),   # oxidising
    (re.compile(r"^H280$|^H281$"), "GHS04"),  # gas under pressure
    (re.compile(r"^H314$|^H318$"), "GHS05"),  # corrosion
    (re.compile(r"^H30[0-2]$|^H31[0-2]$|^H33[0-2]$"), None),  # acute: cat-dependent
    (re.compile(r"^H34[0-9]$|^H35[0-9]$|^H36[0-9]$|^H37[0-9]$"), "GHS08"),
    (re.compile(r"^H4[0-9]{2}$"), "GHS09"),  # aquatic
]
DANGER_H = re.compile(r"^H(224|225|226|300|301|310|311|314|318|330|331|340|350|360)$")


def check_consistency(assessment, sections, known_hp=None):
    """Return (errors, warnings) as lists of strings."""
    errors, warnings = [], []
    assessment = assessment or {}
    label = assessment.get("label") or {}
    h_codes = [str(c).strip() for c in label.get("h_codes") or []]
    p_codes = [str(c).strip() for c in label.get("p_codes") or []]
    pictograms = [str(p).strip() for p in label.get("pictograms") or []]
    signal = (label.get("signal_word") or "").strip()
    hazards = assessment.get("hazards") or []

    if assessment.get("input_valid") is False:
        errors.append("Classification input is invalid.")
    if hazards and not h_codes:
        errors.append("Hazards classified but no H statements on label.")
    if h_codes and not p_codes:
        warnings.append("H statements present but no P statements.")
    if h_codes and not signal:
        errors.append("H statements present but signal word is empty.")
    if any(DANGER_H.match(c) for c in h_codes) and signal == "警告":
        errors.append("Danger-level H statements with signal word "
                      "警告 (expected 危险).")
    if not h_codes and signal:
        warnings.append("Signal word set but no H statements.")
    if h_codes and not pictograms:
        errors.append("H statements present but no pictograms.")
    for code in h_codes:
        for pattern, pic in EXPECTED_PICTOGRAM:
            if pic and pattern.match(code) and pic not in pictograms:
                errors.append("%s expects pictogram %s, missing."
                              % (code, pic))
            if pattern.match(code):
                break
    for pic in pictograms:
        if not re.match(r"^GHS0[1-9]$", pic):
            errors.append("Unknown pictogram code: %s" % pic)
    if known_hp is not None:
        for code in h_codes + [p for c in p_codes for p in c.split("+")]:
            if code and code not in known_hp:
                warnings.append("Statement text not in library: %s" % code)
    # transport: flammable/aquatic hazards should have transport data
    transport = assessment.get("transport") or {}
    if any(c.startswith(("H22", "H41")) for c in h_codes) \
            and not transport:
        warnings.append("Flammable/aquatic hazard but transport "
                        "section data is empty (待确认).")
    # sections completeness
    numbers = set()
    for sec in sections or []:
        if isinstance(sec, dict):
            num = sec.get("number") or sec.get("section")
            if num:
                try:
                    numbers.add(int(num))
                except (TypeError, ValueError):
                    pass
    if sections and numbers and numbers != set(range(1, 17)):
        missing = sorted(set(range(1, 17)) - numbers)
        errors.append("MSDS sections incomplete, missing: %s"
                      % ", ".join(str(m) for m in missing))
    unresolved = assessment.get("unresolved") or []
    if unresolved:
        warnings.append("%d unresolved classification item(s) pending "
                        "review." % len(unresolved))
    return errors, warnings
