# -*- coding: utf-8 -*-
"""External retrieval sources (plan sec. 16): EPA CTX / ECHA CLP / chemicals.

Pure, Odoo-free. Every client returns data or raises; the degradation
chain runner catches per-source failures, skips disabled/keyless sources
and never blocks generation (plan 16.4). API keys are passed in by the
ORM settings layer and are never logged or echoed in results.
"""
import json
import re
import time
import urllib.parse
import urllib.request

EPA_DEFAULT_BASE_URL = "https://api-ccte.epa.gov"
ECHA_DEFAULT_BASE_URL = "https://chem.echa.europa.eu"

_H_CODE_RE = re.compile(r"\bH\d{3}[A-Za-z]?\b")
_P_CODE_RE = re.compile(r"\bP\d{3}(?:\+P\d{3})*\b")


def _get_json(url, timeout, headers=None):
    req = urllib.request.Request(
        url, headers=dict({"User-Agent": "ChemDocStudio/20.0"},
                          **(headers or {})))
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


# -- EPA CTX (CompTox) -------------------------------------------------------
def epa_probe(base_url=EPA_DEFAULT_BASE_URL, api_key="", timeout=10):
    """Probe with a fixed DTXSID (water). Key errors vs network errors
    are reported distinctly; the key itself is never echoed."""
    if not api_key:
        return {"status": "no_key", "detail": "EPA CTX API key not set"}
    url = "%s/chemical/detail/search/by-dtxsid/DTXSID7021781" % \
        base_url.rstrip("/")
    start = time.time()
    try:
        _get_json(url, timeout, {"x-api-key": api_key})
        return {"status": "ok",
                "detail": "%.0f ms" % ((time.time() - start) * 1000)}
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return {"status": "key_error",
                    "detail": "HTTP %s (key rejected)" % exc.code}
        return {"status": "error", "detail": "HTTP %s" % exc.code}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error",
                "detail": "%s: %s" % (type(exc).__name__, exc)}


def epa_fetch_by_cas(cas, base_url=EPA_DEFAULT_BASE_URL, api_key="",
                     timeout=10):
    """CAS -> DTXSID -> hazard summary. Returns ghs_json-compatible dict
    with acute endpoints when ToxVal data is present; {} when unknown."""
    if not api_key:
        return {}
    headers = {"x-api-key": api_key}
    search = _get_json(
        "%s/chemical/search/equal/%s" % (base_url.rstrip("/"),
                                         urllib.parse.quote(cas)),
        timeout, headers)
    dtxsid = None
    if isinstance(search, list) and search:
        dtxsid = search[0].get("dtxsid") or search[0].get("DTXSID")
    if not dtxsid:
        return {}
    out = {"source": "epa_ctx", "dtxsid": dtxsid}
    try:
        hazard = _get_json(
            "%s/hazard/toxval/search/by-dtxsid/%s"
            % (base_url.rstrip("/"), dtxsid), timeout, headers)
    except Exception:  # noqa: BLE001 - partial data still useful
        hazard = []
    endpoints = parse_epa_toxval(hazard if isinstance(hazard, list) else [])
    out.update(endpoints)
    return out


def parse_epa_toxval(rows):
    """Extract lowest acute LD50/LC50 per route from ToxVal rows."""
    best = {}
    route_map = {"oral": "ld50_oral", "dermal": "ld50_dermal",
                 "inhalation": "lc50_inhalation"}
    for row in rows or []:
        route = str(row.get("exposureRoute") or "").lower()
        key = route_map.get(route)
        if not key:
            continue
        tox_type = str(row.get("toxvalType") or "").upper()
        if "LD50" not in tox_type and "LC50" not in tox_type:
            continue
        try:
            value = float(row.get("toxvalNumeric"))
        except (TypeError, ValueError):
            continue
        if value > 0 and (key not in best or value < best[key]):
            best[key] = value
    return best


# -- ECHA CLP ----------------------------------------------------------------
def echa_probe(base_url=ECHA_DEFAULT_BASE_URL, timeout=10):
    start = time.time()
    try:
        req = urllib.request.Request(
            base_url.rstrip("/") + "/",
            headers={"User-Agent": "ChemDocStudio/20.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = resp.status
        return {"status": "ok",
                "detail": "HTTP %s, %.0f ms"
                          % (code, (time.time() - start) * 1000)}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error",
                "detail": "%s: %s" % (type(exc).__name__, exc)}


def parse_echa_clp_text(text):
    """Extract H/P codes + signal word from ECHA CLP page text (pure)."""
    text = text or ""
    h_codes = sorted(set(_H_CODE_RE.findall(text)))
    p_codes = sorted(set(_P_CODE_RE.findall(text)))
    signal = ""
    if re.search(r"\bDanger\b|危险", text):
        signal = "危险"
    elif re.search(r"\bWarning\b|警告", text):
        signal = "警告"
    if not h_codes and not p_codes:
        return {}
    return {"source": "echa_clp", "h_codes": h_codes, "p_codes": p_codes,
            "signal_word": signal}


def echa_fetch_by_cas(cas, base_url=ECHA_DEFAULT_BASE_URL, timeout=10):
    """Best-effort CLP lookup; page structure changes degrade to {}."""
    url = "%s/substance-information/%s" % (base_url.rstrip("/"),
                                           urllib.parse.quote(cas))
    req = urllib.request.Request(
        url, headers={"User-Agent": "ChemDocStudio/20.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        text = resp.read().decode("utf-8", "ignore")
    return parse_echa_clp_text(re.sub(r"<[^>]+>", " ", text))


# -- chemicals (local library, optional dependency) ---------------------------
def chemicals_available():
    try:
        import chemicals  # noqa: F401
        return True
    except ImportError:
        return False


def chemicals_probe():
    if chemicals_available():
        return {"status": "ok", "detail": "chemicals library importable"}
    return {"status": "error",
            "detail": "chemicals library not installed (pip install "
                      "chemicals); source skipped"}


def chemicals_fetch_by_cas(cas):
    """Physical-property estimates from the chemicals library (MIT).
    Degrades to {} when the library is absent (plan risk item 2)."""
    try:
        from chemicals import identifiers, thermal
    except ImportError:
        return {}
    try:
        casrn = identifiers.CAS_from_any(cas)
    except Exception:  # noqa: BLE001
        return {}
    out = {"source": "chemicals"}
    for key, func in (("boiling_point_c", thermal.Tb),
                      ("melting_point_c", thermal.Tm),
                      ("flash_point_c", thermal.Tflash)):
        try:
            value = func(casrn)
        except Exception:  # noqa: BLE001
            value = None
        if value:
            out[key] = round(value - 273.15, 2)
    return out if len(out) > 1 else {}


# -- degradation chain ---------------------------------------------------------
def run_chain(cas, source_configs, fetchers):
    """Try enabled sources in priority order (plan 16.4).

    source_configs: [{name, enabled, priority, needs_key, has_key}]
    fetchers: {name: callable(cas) -> dict}
    Returns (merged_dict, attempts) where attempts logs per-source
    outcome without secrets. First non-empty result per field wins;
    failures skip to the next source and never raise.
    """
    merged, attempts = {}, []
    ordered = sorted(source_configs, key=lambda c: c.get("priority", 99))
    for cfg in ordered:
        name = cfg["name"]
        if not cfg.get("enabled"):
            attempts.append({"source": name, "status": "disabled"})
            continue
        if cfg.get("needs_key") and not cfg.get("has_key"):
            attempts.append({"source": name, "status": "no_key"})
            continue
        fetcher = fetchers.get(name)
        if fetcher is None:
            attempts.append({"source": name, "status": "unavailable"})
            continue
        try:
            result = fetcher(cas) or {}
        except Exception as exc:  # noqa: BLE001 - chain must not block
            attempts.append({"source": name, "status": "error",
                             "detail": type(exc).__name__})
            continue
        if not result:
            attempts.append({"source": name, "status": "empty"})
            continue
        attempts.append({"source": name, "status": "ok"})
        for key, value in result.items():
            if key not in merged and value not in (None, "", [], {}):
                merged[key] = value
    return merged, attempts
