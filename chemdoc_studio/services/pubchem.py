"""PubChem PUG REST client (pure, no Odoo dependency)."""
import json
import urllib.parse
import urllib.request

DEFAULT_BASE_URL = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"


def _get_json(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": "ChemDocStudio/20.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def probe(base_url=DEFAULT_BASE_URL, timeout=10):
    """Connectivity probe: look up water. Returns dict(status, detail)."""
    url = "%s/compound/name/water/property/MolecularFormula/JSON" % base_url.rstrip("/")
    try:
        data = _get_json(url, timeout)
        props = data["PropertyTable"]["Properties"][0]
        return {"status": "ok", "detail": "MolecularFormula=%s" % props.get("MolecularFormula")}
    except Exception as exc:  # noqa: BLE001 - probe must report, not raise
        return {"status": "error", "detail": "%s: %s" % (type(exc).__name__, exc)}


def search_by_name(name, base_url=DEFAULT_BASE_URL, timeout=10, limit=10):
    """Return list of dicts: cas/name_en/mf/cid. CAS via synonyms endpoint."""
    q = urllib.parse.quote(name.strip())
    url = ("%s/compound/name/%s/property/MolecularFormula,IUPACName/JSON?MaxRecords=%d"
           % (base_url.rstrip("/"), q, limit))
    data = _get_json(url, timeout)
    results = []
    for props in data.get("PropertyTable", {}).get("Properties", []):
        cid = props.get("CID")
        cas = _cas_for_cid(cid, base_url, timeout) if cid else None
        results.append({
            "cid": cid,
            "cas": cas,
            "name_en": props.get("IUPACName") or name,
            "name_zh": "",
            "mf": props.get("MolecularFormula") or "",
            "aliases": "",
            "hazard_category": "",
            "source": "pubchem",
        })
    return results


def _cas_for_cid(cid, base_url, timeout):
    import re
    url = "%s/compound/cid/%s/synonyms/JSON" % (base_url.rstrip("/"), cid)
    try:
        data = _get_json(url, timeout)
        for syn in data["InformationList"]["Information"][0].get("Synonym", []):
            if re.match(r"^\d{2,7}-\d{2}-\d$", syn.strip()):
                return syn.strip()
    except Exception:  # noqa: BLE001
        return None
    return None


def parse_ghs_section(pug_view):
    """Parse PubChem PUG View GHS Classification section (pure).

    Returns {h_codes, p_codes, signal_word, pictograms, source} or {}.
    """
    import re
    texts = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "String" and isinstance(value, str):
                    texts.append(value)
                elif key == "URL" and isinstance(value, str):
                    texts.append(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(pug_view or {})
    blob = "\n".join(texts)
    h_codes = sorted(set(re.findall(r"\bH\d{3}[A-Za-z]?\b", blob)))
    p_codes = sorted(set(re.findall(r"\bP\d{3}(?:\+P\d{3})*\b", blob)))
    pictograms = sorted(set(re.findall(r"GHS0[1-9]", blob)))
    signal = ""
    if re.search(r"\bDanger\b", blob):
        signal = "危险"
    elif re.search(r"\bWarning\b", blob):
        signal = "警告"
    if not h_codes and not pictograms:
        return {}
    return {"source": "pubchem", "h_codes": h_codes, "p_codes": p_codes,
            "signal_word": signal, "pictograms": pictograms}


def fetch_ghs_by_cas(cas, base_url=DEFAULT_BASE_URL, timeout=10):
    """CAS -> CID -> PUG View GHS section. {} when unknown."""
    q = urllib.parse.quote(cas.strip())
    data = _get_json("%s/compound/name/%s/cids/JSON" % (base_url.rstrip("/"), q),
                     timeout)
    cids = (data.get("IdentifierList") or {}).get("CID") or []
    if not cids:
        return {}
    view_base = base_url.rstrip("/").replace("/rest/pug", "/rest/pug_view")
    view = _get_json(
        "%s/data/compound/%s/JSON?heading=GHS+Classification"
        % (view_base, cids[0]), timeout)
    return parse_ghs_section(view)
