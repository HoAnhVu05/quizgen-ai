# -*- coding: utf-8 -*-
"""Inline Unicode text/scan page previewer for ModerationViolationModal."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("document-service.moderation_evidence_preview")

_PREVIEW_PAGE_RE = re.compile(r"(?:Trang|Page)\s+(\d{1,5})", re.IGNORECASE)
_PREVIEW_TILE_RE = re.compile(r"(?:Ô|ô|tile)\s*#?\s*(\d{1,3})")


def extract_location_chips_impl(
    doc: Any,
    split_fn: Callable[[str], Tuple[str, str]],
) -> List[Dict[str, Any]]:
    """Extract up to 3 compact location chips ('Trang 61', 'Ô #10') for quarantine list rows."""
    chips: List[Dict[str, Any]] = []
    seen: set[str] = set()
    raw_json = getattr(doc, "moderation_evidence_json", None)
    if raw_json:
        try:
            parsed = json.loads(raw_json)
            for item in (parsed.get("items") or []):
                if not isinstance(item, dict):
                    continue
                if item.get("tileIndex"):
                    label = f"Ô #{int(item['tileIndex'])}"
                    if label not in seen:
                        seen.add(label)
                        chips.append({"label": label, "page": item.get("page"), "tileIndex": int(item["tileIndex"])})
                elif item.get("page"):
                    label = f"Trang {int(item['page'])}"
                    if label not in seen:
                        seen.add(label)
                        chips.append({"label": label, "page": int(item["page"]), "tileIndex": None})
                if len(chips) >= 3:
                    return chips
        except Exception as err:
            logger.debug("Location chip parse skipped: %s", type(err).__name__)
    clean_reason, _ = split_fn(str(getattr(doc, "moderation_reason", None) or getattr(doc, "error_message", None) or ""))
    for t in _PREVIEW_TILE_RE.findall(clean_reason):
        label = f"Ô #{int(t)}"
        if label not in seen:
            seen.add(label)
            chips.append({"label": label, "page": None, "tileIndex": int(t)})
        if len(chips) >= 3:
            return chips
    for p in _PREVIEW_PAGE_RE.findall(clean_reason):
        label = f"Trang {int(p)}"
        if label not in seen:
            seen.add(label)
            chips.append({"label": label, "page": int(p), "tileIndex": None})
        if len(chips) >= 3:
            return chips
    return chips

try:
    from .pre_screener_text import _split_into_virtual_pages
except ImportError:
    def _split_into_virtual_pages(full_text: str, page_chars: int = 1500) -> List[str]:
        clean = (full_text or "").strip()
        if not clean:
            return []
        return [clean[i:i + page_chars] for i in range(0, len(clean), page_chars)]

from .moderation_evidence_visual import render_scanned_pdf_page_b64


def extract_inline_preview_pages(
    phys_path: Optional[Path],
    ext: str,
    target_pages: List[int],
    *,
    normalize_fn: Callable[[str], str],
    max_pages: int = 6,
    max_chars: int = 2400,
) -> List[Dict[str, Any]]:
    """Extract safe inline Unicode text/scan previews ONLY for explicitly violated target_pages."""
    if not phys_path or not phys_path.is_file():
        return []
    clean_targets = sorted({int(p) for p in target_pages if isinstance(p, int) and p > 0})[:max_pages]
    if not clean_targets:
        return []
    ext_l = (ext or phys_path.suffix).lower().lstrip(".")
    out: List[Dict[str, Any]] = []
    try:
        if ext_l == "pdf":
            import fitz
            with fitz.open(str(phys_path)) as pdf_doc:
                total = len(pdf_doc)
                rendered_scans = 0
                for pno in clean_targets:
                    if 1 <= pno <= total:
                        raw_txt = (pdf_doc[pno - 1].get_text("text") or "").strip()
                        txt = normalize_fn(raw_txt)[:max_chars]
                        page_entry: Dict[str, Any] = {"page": pno, "text": txt}
                        if not txt and rendered_scans < 3:
                            img_b64 = render_scanned_pdf_page_b64(pdf_doc, pno)
                            if img_b64:
                                page_entry["imageBase64"] = img_b64
                                rendered_scans += 1
                        out.append(page_entry)
        elif ext_l == "docx":
            import io, zipfile
            try:
                import docx as py_docx
                d = py_docx.Document(str(phys_path))
                blocks = [p.text.strip() for p in d.paragraphs if p.text and p.text.strip()]
                for tbl in d.tables[:20]:
                    for row in tbl.rows[:30]:
                        line = " | ".join(c.text.strip() for c in row.cells if c.text and c.text.strip())
                        if line:
                            blocks.append(line)
                full_text = "\n\n".join(blocks)
            except Exception:
                with zipfile.ZipFile(io.BytesIO(phys_path.read_bytes())) as zf:
                    xml_raw = zf.read("word/document.xml").decode("utf-8", errors="ignore")
                    xml_raw = re.sub(r"</w:p>", "\n\n", xml_raw)
                    full_text = re.sub(r"<[^>]+>", " ", xml_raw)
                    full_text = re.sub(r"[ \t]+", " ", full_text).strip()
            v_pages = _split_into_virtual_pages(full_text) or ([full_text] if full_text else [])
            for pno in clean_targets:
                if 1 <= pno <= len(v_pages):
                    out.append({"page": pno, "text": normalize_fn(v_pages[pno - 1])[:max_chars]})
        elif ext_l == "txt":
            raw_txt = phys_path.read_text(encoding="utf-8", errors="replace")
            v_pages = _split_into_virtual_pages(raw_txt) or ([raw_txt] if raw_txt else [])
            for pno in clean_targets:
                if 1 <= pno <= len(v_pages):
                    out.append({"page": pno, "text": normalize_fn(v_pages[pno - 1])[:max_chars]})
    except Exception as exc:
        logger.debug("Inline preview extraction failed for %s: %s", phys_path.name, exc)
    return out
