"""Nanopublication records and serializers (TriG / JSON-LD / JSON)."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
from typing import Any, Dict, List

PREFIXES = {
    "np": "http://www.nanopub.org/nschema#",
    "prov": "http://www.w3.org/ns/prov#",
    "pav": "http://purl.org/pav/",
    "dct": "http://purl.org/dc/terms/",
    "sio": "http://semanticscience.org/resource/",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "ex": "https://w3id.org/paper-nanopub/",
}

REL_IRI = {
    "OUTPERFORMS": "ex:OUTPERFORMS",
    "SHOWS": "ex:SHOWS",
    "IMPROVES": "ex:IMPROVES",
    "REDUCES": "ex:REDUCES",
    "INCREASES": "ex:INCREASES",
    "ACHIEVES": "ex:ACHIEVES",
    "CAUSES": "ex:CAUSES",
    "EVALUATES": "ex:EVALUATES",
    "HAS": "ex:HAS",
    "CORRELATES_WITH": "ex:CORRELATES_WITH",
    "USES": "ex:USES",
    "PROPOSES": "ex:PROPOSES",
    "IS_A": "ex:IS_A",
    "COMPARED_WITH": "ex:COMPARED_WITH",
    "PREDICTS": "ex:PREDICTS",
    "LEARNS": "ex:LEARNS",
    "GENERATES": "ex:GENERATES",
    "ENABLES": "ex:ENABLES",
    "GENERALIZES": "ex:GENERALIZES",
    "ENCODES": "ex:ENCODES",
    "UNKNOWN": "ex:UNKNOWN",
}


def base_iri(paper: Dict[str, Any]) -> str:
    seed = f"{paper.get('title','')}|{paper.get('sha256','')}"
    h = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
    return f"https://w3id.org/paper-nanopub/{h}/"


def literal(text: str) -> str:
    s = (text or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", " ")
    return f'"{s}"'


def slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", text or "").strip("-")
    return (s[:40] or "x").lower()


def build_records(claims: List[Dict[str, Any]], paper: Dict[str, Any],
                  extraction: Dict[str, Any]) -> List[Dict[str, Any]]:
    base = base_iri(paper)
    created = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d")
    out: List[Dict[str, Any]] = []
    for c in claims:
        ev = c.get("evidence") or {}
        val = c.get("value") or {}
        rec = {
            "id": f"NP{int(c['id'][1:]):04d}",
            "iri": f"{base}NP{int(c['id'][1:]):04d}",
            "assertion": {
                "id": f"{base}NP{int(c['id'][1:]):04d}#assertion",
                "claim_id": c["id"],
                "text": c["text"],
                "subject": c.get("subject") or "",
                "relation": c.get("relation") or "UNKNOWN",
                "object": c.get("object") or "",
                "value": val.get("raw") or "",
                "unit": val.get("unit") or "",
                "condition": c.get("condition") or "",
                "polarity": c.get("polarity") or "positive",
                "comparison": c.get("comparison") or "",
                "subject_resolved": bool(c.get("subject_resolved")),
                "frame_confidence": c.get("frame_confidence") or 0.0,
            },
            "provenance": {
                "id": f"{base}NP{int(c['id'][1:]):04d}#provenance",
                "evidence_quote": ev.get("quote") or "",
                "page": ev.get("page") or c.get("page"),
                "paragraph": ev.get("para") or c.get("para"),
                "section": ev.get("section") or c.get("section"),
                "section_title": c.get("section_title") or "",
                "verified": bool(ev.get("verified")),
                "verify_mode": ev.get("verify_mode") or "",
                "support": ev.get("support") or "none",
                "support_confidence": ev.get("support_confidence") or 0.0,
                "support_reasons": ev.get("support_reasons") or [],
                "relation_match": bool(ev.get("relation_match")),
                "subject_hit": ev.get("subject_hit"),
                "polarity_match": bool(ev.get("polarity_match")),
                "source_file": paper.get("source_file") or "",
                "source_sha256": paper.get("sha256") or "",
                "extraction_method": extraction.get("method") or "",
                "extraction_version": extraction.get("version") or "",
            },
            "pubinfo": {
                "id": f"{base}NP{int(c['id'][1:]):04d}#pubinfo",
                "created": created,
                "creator": "paper-nanopub",
                "license": "https://creativecommons.org/licenses/by/4.0/",
                "paper_title": paper.get("title") or "",
                "paper_year": paper.get("year") or "",
                "paper_doi": paper.get("doi") or "",
            },
        }
        out.append(rec)
    return out


def to_trig(records: List[Dict[str, Any]], paper: Dict[str, Any]) -> str:
    lines = [f"@prefix {k}: <{v}> ." for k, v in PREFIXES.items()]
    lines.append("")
    for rec in records:
        np_iri = f"<{rec['iri']}>"
        head, asrt, prov, pub = (f"<{rec['iri']}#Head>", f"<{rec['assertion']['id']}>",
                                 f"<{rec['provenance']['id']}>", f"<{rec['pubinfo']['id']}>")
        a = rec["assertion"]
        p = rec["provenance"]
        i = rec["pubinfo"]
        lines.append(f"{head} {{")
        lines.append(f"  {np_iri} a np:Nanopublication ;")
        lines.append(f"    np:hasAssertion {asrt} ;")
        lines.append(f"    np:hasProvenance {prov} ;")
        lines.append(f"    np:hasPublicationInfo {pub} .")
        lines.append("}")
        lines.append(f"{asrt} {{")
        lines.append(f"  {asrt} a sio:SIO_000994 ;")
        lines.append(f"    ex:claimText {literal(a['text'])} ;")
        lines.append(f"    ex:subject {literal(a['subject'])} ;")
        lines.append(f"    ex:relation {REL_IRI.get(a['relation'], 'ex:UNKNOWN')} ;")
        lines.append(f"    ex:object {literal(a['object'])} ;")
        if a["value"]:
            lines.append(f"    ex:value {literal(a['value'])} ;")
        if a["unit"]:
            lines.append(f"    ex:unit {literal(a['unit'])} ;")
        if a["condition"]:
            lines.append(f"    ex:condition {literal(a['condition'])} ;")
        if a["comparison"]:
            lines.append(f"    ex:comparison {literal(a['comparison'])} ;")
        lines.append(f"    ex:polarity {literal(a['polarity'])} .")
        lines.append("}")
        lines.append(f"{prov} {{")
        lines.append(f"  {asrt} prov:wasDerivedFrom {literal(p['source_file'])} ;")
        lines.append(f"    prov:wasGeneratedBy ex:paper-nanopub ;")
        lines.append(f"    ex:evidenceQuote {literal(p['evidence_quote'])} ;")
        lines.append(f"    ex:page \"{p['page']}\"^^xsd:integer ;")
        lines.append(f"    ex:paragraph {literal(p['paragraph'] or '')} ;")
        lines.append(f"    ex:support {literal(p['support'])} ;")
        lines.append(f"    ex:supportConfidence \"{p['support_confidence']}\"^^xsd:decimal ;")
        if p.get("support_reasons"):
            lines.append(f"    ex:supportReasons {literal('; '.join(p['support_reasons']))} ;")
        lines.append(f"    ex:relationMatch \"{'true' if p['relation_match'] else 'false'}\"^^xsd:boolean ;")
        lines.append(f"    ex:verified \"{'true' if p['verified'] else 'false'}\"^^xsd:boolean .")
        lines.append("}")
        lines.append(f"{pub} {{")
        lines.append(f"  {np_iri} pav:createdOn \"{i['created']}\"^^xsd:date ;")
        lines.append(f"    pav:createdBy ex:paper-nanopub ;")
        lines.append(f"    dct:license <{i['license']}> ;")
        lines.append(f"    ex:paperTitle {literal(i['paper_title'])} ;")
        if i["paper_year"]:
            lines.append(f"    ex:paperYear \"{i['paper_year']}\" ;")
        if i["paper_doi"]:
            lines.append(f"    ex:paperDoi {literal(i['paper_doi'])} ;")
        lines.append(f"    ex:sourceSha256 {literal(paper.get('sha256') or '')} .")
        lines.append("}")
        lines.append("")
    return "\n".join(lines)


def to_jsonld(records: List[Dict[str, Any]], paper: Dict[str, Any]) -> Dict[str, Any]:
    ctx = {
        "np": PREFIXES["np"], "prov": PREFIXES["prov"], "pav": PREFIXES["pav"],
        "dct": PREFIXES["dct"], "xsd": PREFIXES["xsd"], "ex": PREFIXES["ex"],
        "hasAssertion": {"@id": "np:hasAssertion", "@type": "@id"},
        "hasProvenance": {"@id": "np:hasProvenance", "@type": "@id"},
        "hasPublicationInfo": {"@id": "np:hasPublicationInfo", "@type": "@id"},
        "claimText": "ex:claimText", "subject": "ex:subject", "object": "ex:object",
        "relation": {"@id": "ex:relation", "@type": "@id"},
        "value": "ex:value", "unit": "ex:unit", "condition": "ex:condition",
        "polarity": "ex:polarity", "evidenceQuote": "ex:evidenceQuote",
        "page": {"@id": "ex:page", "@type": "xsd:integer"},
        "paragraph": "ex:paragraph", "support": "ex:support",
        "supportConfidence": "ex:supportConfidence", "supportReasons": "ex:supportReasons",
        "relationMatch": {"@id": "ex:relationMatch", "@type": "xsd:boolean"},
        "subjectHit": {"@id": "ex:subjectHit", "@type": "xsd:boolean"},
        "polarityMatch": {"@id": "ex:polarityMatch", "@type": "xsd:boolean"},
        "subjectResolved": {"@id": "ex:subjectResolved", "@type": "xsd:boolean"},
        "frameConfidence": "ex:frameConfidence",
        "verified": {"@id": "ex:verified", "@type": "xsd:boolean"},
        "sourceFile": "ex:sourceFile", "sourceSha256": "ex:sourceSha256",
        "paperTitle": "ex:paperTitle", "paperYear": "ex:paperYear", "paperDoi": "ex:paperDoi",
        "created": {"@id": "pav:createdOn", "@type": "xsd:date"},
        "license": {"@id": "dct:license", "@type": "@id"},
    }
    graph = []
    for rec in records:
        a, p, i = rec["assertion"], rec["provenance"], rec["pubinfo"]
        graph.append({
            "@id": rec["iri"], "@type": "np:Nanopublication",
            "hasAssertion": {"@id": a["id"], "@type": "sio:SIO_000994",
                             "claimText": a["text"], "subject": a["subject"],
                             "relation": {"@id": REL_IRI.get(a["relation"], "ex:UNKNOWN")},
                             "object": a["object"], "value": a["value"], "unit": a["unit"],
                             "condition": a["condition"], "polarity": a["polarity"],
                             "subject_resolved": a["subject_resolved"],
                             "frame_confidence": a["frame_confidence"]},
            "hasProvenance": {"@id": p["id"], "evidenceQuote": p["evidence_quote"],
                              "page": p["page"], "paragraph": p["paragraph"],
                              "section": p["section"], "support": p["support"],
                              "support_confidence": p["support_confidence"],
                              "support_reasons": p["support_reasons"],
                              "relation_match": p["relation_match"],
                              "subject_hit": p["subject_hit"],
                              "polarity_match": p["polarity_match"],
                              "verified": p["verified"], "sourceFile": p["source_file"],
                              "sourceSha256": p["source_sha256"]},
            "hasPublicationInfo": {"@id": i["id"], "created": i["created"],
                                   "license": i["license"], "paperTitle": i["paper_title"],
                                   "paperYear": i["paper_year"], "paperDoi": i["paper_doi"]},
        })
    return {"@context": ctx, "@graph": graph}
