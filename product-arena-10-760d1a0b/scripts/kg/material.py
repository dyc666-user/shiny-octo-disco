"""Parse case materials into a unified paragraph inventory.

Supported inputs (auto-detected, all under the case input directory):

- ``primary-material.json`` / ``secondary-material.json`` / ``material.json``:
  JSON full texts.  Any object with a text-ish field (``text``/``content``/
  ``paragraph``/``body``) and an optional id-ish field (``id``/``paragraph_id``/
  ``pid``) becomes a paragraph; lists of plain strings are numbered.
- ``corpus-manifest.json``: source list with doi/authors/hash/license, used for
  the ``sources`` block.  The root DOI/title/authors belong to the FIRST paper
  only and are never applied to other sources.
- ``*.xml`` (JATS): ``<p>`` elements; ``@id`` when present, else sequential.
  Section titles are taken from ancestor ``<sec>/<title>``.
- ``*.pdf``: text-layer extraction via pdftotext (fallback chain in
  ``pdf_extract``); paragraphs get synthetic ids ``<src>.pNNNN`` and pages are
  recorded as extractor pages, never claimed as original print pages.
- ``*.txt`` / ``*.md``: one block per blank-line-separated chunk.

Every paragraph carries: ``source_id``, ``source_title``, ``paragraph_id``,
``section``, ``text``, plus optional ``page`` (PDF fallback only) and
``position_kind`` (``jats-paragraph`` | ``extractor-page`` | ``block``).
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

TEXT_KEYS = ("text", "content", "paragraph", "body", "value")
ID_KEYS = ("paragraph_id", "pid", "id", "p_id", "anchor")
TITLE_KEYS = ("section", "section_title", "heading", "sec")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _clean(text: str) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return t


def _first_key(d: Dict[str, Any], keys) -> Optional[str]:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return k
    return None


def _walk_json(node: Any, out: List[Dict[str, Any]], section: str, counter: List[int],
               skip_keys: Tuple[str, ...] = ("references", "bibliography", "refs")) -> None:
    """Collect paragraph-like objects from arbitrary JSON shapes."""
    if isinstance(node, dict):
        tk = _first_key(node, TEXT_KEYS)
        if tk and isinstance(node[tk], str) and len(_clean(node[tk])) >= 20:
            ik = _first_key(node, ID_KEYS)
            counter[0] += 1
            pid = str(node[ik]) if ik else f"p{counter[0]:04d}"
            sec = str(node.get(_first_key(node, TITLE_KEYS) or "") or section or "")
            out.append({"paragraph_id": pid, "section": sec, "text": _clean(node[tk])})
            return
        sk = _first_key(node, TITLE_KEYS)
        new_section = str(node.get(sk)) if sk and isinstance(node.get(sk), str) else section
        for k, v in node.items():
            if k in skip_keys:
                continue
            _walk_json(v, out, new_section, counter, skip_keys)
    elif isinstance(node, list):
        for item in node:
            if isinstance(item, str) and len(_clean(item)) >= 40:
                counter[0] += 1
                out.append({"paragraph_id": f"p{counter[0]:04d}", "section": section or "",
                            "text": _clean(item)})
            else:
                _walk_json(item, out, section, counter, skip_keys)


def parse_json_material(path: str) -> List[Dict[str, Any]]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    out: List[Dict[str, Any]] = []
    _walk_json(data, out, "", [0])
    return out


def parse_jats_xml(path: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    tree = ET.parse(path)
    root = tree.getroot()

    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    def walk(el, section: str, counter: List[int]):
        if local(el.tag) == "p":
            text = _clean("".join(el.itertext()))
            if len(text) >= 20:
                counter[0] += 1
                pid = el.get("id") or f"p{counter[0]:04d}"
                out.append({"paragraph_id": str(pid), "section": section, "text": text})
            return
        sec = section
        if local(el.tag) == "sec":
            for child in el:
                if local(child.tag) == "title":
                    sec = _clean("".join(child.itertext()))
                    break
        for child in el:
            walk(child, sec, counter)

    walk(root, "", [0])
    return out


def parse_text_file(path: str) -> List[Dict[str, Any]]:
    with open(path, encoding="utf-8", errors="ignore") as fh:
        raw = fh.read()
    out: List[Dict[str, Any]] = []
    for i, chunk in enumerate(re.split(r"\n\s*\n", raw), 1):
        t = _clean(chunk)
        if len(t) >= 40:
            out.append({"paragraph_id": f"b{i:04d}", "section": "", "text": t})
    return out


def load_manifest(path: str) -> List[Dict[str, Any]]:
    """Read corpus-manifest.json into a normalized source list (best effort)."""
    if not path or not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return []
    items = data if isinstance(data, list) else None
    if items is None and isinstance(data, dict):
        for k in ("sources", "materials", "papers", "items", "entries", "documents"):
            if isinstance(data.get(k), list):
                items = data[k]
                break
        if items is None:
            items = [data]
    out: List[Dict[str, Any]] = []
    for i, it in enumerate(items or [], 1):
        if not isinstance(it, dict):
            continue
        out.append({
            "source_id": str(it.get("source_id") or it.get("id") or it.get("key") or f"S{i}"),
            "doi": it.get("doi"),
            "title": it.get("title"),
            "authors": it.get("authors"),
            "license": it.get("license") or it.get("licence"),
            "sha256": it.get("sha256") or it.get("hash") or it.get("source_hash"),
            "file": it.get("file") or it.get("path"),
        })
    return out


MATERIAL_JSON = ("primary-material.json", "secondary-material.json")


def discover_materials(input_dir: str) -> List[Dict[str, Any]]:
    """Find material files; JSON materials first, then JATS XML, then PDF, then txt/md."""
    found: List[Dict[str, Any]] = []
    seen = set()

    def add(path: str, kind: str, source_id: str):
        ap = os.path.abspath(path)
        if ap in seen or not os.path.exists(ap):
            return
        seen.add(ap)
        found.append({"path": ap, "kind": kind, "source_id": source_id,
                      "file": os.path.basename(ap), "sha256": sha256_file(ap)})

    named = []
    for p in sorted(glob.glob(os.path.join(input_dir, "*-material.json"))):
        named.append(p)
    for i, p in enumerate(named):
        # source_id comes from the filename stem, not discovery order:
        # primary-material.json -> primary, secondary-material.json -> secondary,
        # so an incremental input holding only the secondary file still aligns
        sid = os.path.basename(p)[: -len("-material.json")] or f"doc{i + 1}"
        add(p, "json", sid)

    if not found:
        for p in sorted(glob.glob(os.path.join(input_dir, "**", "*.json"), recursive=True)):
            base = os.path.basename(p).lower()
            if base in ("case.json", "corpus-manifest.json") or base.startswith("result"):
                continue
            add(p, "json", f"doc{len(found) + 1}")

    for p in sorted(glob.glob(os.path.join(input_dir, "**", "*.xml"), recursive=True)):
        add(p, "jats", f"xml{len(found) + 1}")
    for p in sorted(glob.glob(os.path.join(input_dir, "**", "*.pdf"), recursive=True)):
        add(p, "pdf", f"pdf{len(found) + 1}")
    for p in sorted(glob.glob(os.path.join(input_dir, "**", "*.txt"), recursive=True)) + \
            sorted(glob.glob(os.path.join(input_dir, "**", "*.md"), recursive=True)):
        base = os.path.basename(p).lower()
        if base in ("task.md", "readme.md") or base.endswith("_notes.md"):
            continue
        add(p, "text", f"txt{len(found) + 1}")
    return found


def load_paragraphs(materials: List[Dict[str, Any]], work_dir: str,
                    titles: Optional[Dict[str, str]] = None) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Parse every material into the unified inventory."""
    warnings: List[str] = []
    inventory: List[Dict[str, Any]] = []
    for m in materials:
        kind = m["kind"]
        paras: List[Dict[str, Any]] = []
        try:
            if kind == "json":
                paras = parse_json_material(m["path"])
            elif kind == "jats":
                paras = parse_jats_xml(m["path"])
                for p in paras:
                    p["position_kind"] = "jats-paragraph"
            elif kind == "pdf":
                from . import pdf_extract
                paras, pw = pdf_extract.parse_pdf(m["path"], os.path.join(work_dir, "extract"))
                warnings.extend(pw)
                for p in paras:
                    p["position_kind"] = "extractor-page"
            else:
                paras = parse_text_file(m["path"])
                for p in paras:
                    p["position_kind"] = "block"
        except Exception as exc:
            warnings.append(f"{m['file']}: parse failed: {exc}")
            continue
        if kind == "json":
            for p in paras:
                p.setdefault("position_kind", "jats-paragraph")
        title = (titles or {}).get(m["source_id"]) or os.path.splitext(m["file"])[0]
        for p in paras:
            p["source_id"] = m["source_id"]
            p["source_title"] = title
            p["source_file"] = m["file"]
        inventory.extend(paras)
        if not paras:
            warnings.append(f"{m['file']}: no paragraphs extracted")
    return inventory, warnings


def manifest_titles(manifest: List[Dict[str, Any]]) -> Dict[str, str]:
    """Map probable source ids to titles without ever mixing papers up."""
    out: Dict[str, str] = {}
    for row in manifest:
        if row.get("title") and row.get("source_id"):
            out[row["source_id"]] = str(row["title"])
    return out
