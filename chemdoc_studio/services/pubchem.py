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
