# -*- coding: utf-8 -*-
"""OOXML (.docx) media locator: maps word/media/* entries to 1-based page & paragraph index."""

from __future__ import annotations

import logging
import zipfile
from typing import Any, Dict, List

try:
    from defusedxml import ElementTree as ET
except ImportError:  # pragma: no cover
    import xml.etree.ElementTree as ET  # type: ignore[no-redef]

logger = logging.getLogger("document-service.docx_media_locator")

_VIRTUAL_PAGE_CHARS = 1500


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _normalize_media_target(target: str) -> str:
    clean = str(target or "").strip().replace("\\", "/")
    if not clean:
        return ""
    if clean.startswith("/"):
        clean = clean.lstrip("/")
    elif not clean.startswith("word/"):
        clean = f"word/{clean.lstrip('./')}"
    parts: List[str] = []
    for seg in clean.split("/"):
        if not seg or seg == ".":
            continue
        if seg == "..":
            if parts:
                parts.pop()
            continue
        parts.append(seg)
    return "/".join(parts)


def _parse_rels_map(zf: zipfile.ZipFile, rels_path: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    try:
        raw = zf.read(rels_path)
    except KeyError:
        return out
    try:
        root = ET.fromstring(raw)
    except Exception as exc:
        logger.debug("Skip malformed rels %s: %s", rels_path, type(exc).__name__)
        return out
    for elem in root.iter():
        if _local_name(elem.tag) != "Relationship":
            continue
        rid = str(elem.attrib.get("Id") or "").strip()
        target = _normalize_media_target(elem.attrib.get("Target") or "")
        if rid and target.lower().startswith("word/media/"):
            out[rid] = target
    return out


def _extract_rel_ids(elem: Any) -> List[str]:
    rids: List[str] = []
    for node in elem.iter():
        lname = _local_name(node.tag)
        if lname not in ("blip", "imagedata"):
            continue
        for attr_k, attr_v in node.attrib.items():
            attr_l = _local_name(attr_k)
            if attr_l in ("embed", "link", "id") and attr_v:
                rids.append(str(attr_v).strip())
    return rids


def locate_docx_media(zf: zipfile.ZipFile) -> Dict[str, Dict[str, Any]]:
    """Map normalized `word/media/...` paths (lower-keyed too) to `{page, paragraphIndex}`."""
    result: Dict[str, Dict[str, Any]] = {}
    rels = _parse_rels_map(zf, "word/_rels/document.xml.rels")
    if rels:
        try:
            doc_xml = zf.read("word/document.xml")
            root = ET.fromstring(doc_xml)
        except Exception as exc:
            logger.debug("Skip malformed word/document.xml: %s", type(exc).__name__)
            root = None

        if root is not None:
            has_explicit_breaks = False
            for node in root.iter():
                lname = _local_name(node.tag)
                if lname == "lastRenderedPageBreak":
                    has_explicit_breaks = True
                    break
                if lname == "br":
                    for ak, av in node.attrib.items():
                        if _local_name(ak) == "type" and str(av).lower() == "page":
                            has_explicit_breaks = True
                            break
                    if has_explicit_breaks:
                        break

            explicit_page = 1
            char_count = 0
            para_idx = 0

            for node in root.iter():
                lname = _local_name(node.tag)
                if lname == "p":
                    para_idx += 1
                elif lname == "lastRenderedPageBreak":
                    explicit_page += 1
                elif lname == "br":
                    for ak, av in node.attrib.items():
                        if _local_name(ak) == "type" and str(av).lower() == "page":
                            explicit_page += 1
                            break
                elif lname == "t" and node.text:
                    char_count += len(node.text)
                elif lname in ("blip", "imagedata"):
                    cur_page = explicit_page if has_explicit_breaks else (1 + char_count // _VIRTUAL_PAGE_CHARS)
                    for rid in _extract_rel_ids(node):
                        media_path = rels.get(rid)
                        if not media_path:
                            continue
                        key = media_path.lower()
                        if key not in result:
                            result[key] = {
                                "page": max(1, int(cur_page)),
                                "paragraphIndex": max(1, int(para_idx)),
                                "mediaPath": media_path,
                            }

    # Fallback: header/footer embedded images default to page 1
    for name in zf.namelist():
        low = name.lower()
        if low.startswith("word/_rels/header") or low.startswith("word/_rels/footer"):
            hf_rels = _parse_rels_map(zf, name)
            for media_path in hf_rels.values():
                key = media_path.lower()
                if key not in result:
                    result[key] = {"page": 1, "paragraphIndex": 1, "mediaPath": media_path}

    return result
