# -*- coding: utf-8 -*-
"""Structured moderation evidence builder, fallback resolver & inline page previewer."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("document-service.moderation_evidence")

try:
    from .pre_screener_text import _split_into_virtual_pages
except ImportError:
    def _split_into_virtual_pages(full_text: str, page_chars: int = 1500) -> List[str]:
        clean = (full_text or "").strip()
        if not clean:
            return []
        return [clean[i:i + page_chars] for i in range(0, len(clean), page_chars)]

from .moderation_evidence_visual import (
    enrich_evidence_with_visual_thumbnails,
    render_scanned_pdf_page_b64,
)

_PAGE_RE = re.compile(r"(?:Trang|Page)\s+(\d{1,5})", re.IGNORECASE)
_MAX_CACHED_EVIDENCE_BYTES = 1_800_000
_TILE_RE = re.compile(r"(?:Ô|ô|tile)\s*#?\s*(\d{1,3})")


def _parse_page_number(raw: Any) -> Optional[int]:
    if raw is None:
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    text = str(raw).strip()
    m = re.match(r"(\d+)", text)
    if m:
        val = int(m.group(1))
        return val if val > 0 else None
    return None


def build_moderation_evidence(
    profile: Optional[Dict[str, Any]],
    screen_res: Optional[Dict[str, Any]],
    blocked_sim_hit: Optional[Tuple[str, float]] = None,
) -> Dict[str, Any]:
    """Build normalized moderation evidence payload from profile, screening result & similarity hit."""
    prof = profile if isinstance(profile, dict) else {}
    res = screen_res if isinstance(screen_res, dict) else {}
    items: List[Dict[str, Any]] = []

    if blocked_sim_hit:
        ref_name, sim_pct = blocked_sim_hit
        items.append({
            "type": "repeat_similar",
            "page": None,
            "tileIndex": None,
            "matchedTerm": str(ref_name or "")[:120],
            "snippet": f"Nội dung trùng khớp ~{float(sim_pct or 0):.1f}% với tệp vi phạm đã bị chặn trước đó ('{ref_name}').",
            "score": int(min(100, max(0, round(float(sim_pct or 0))))),
            "note": f"Tái tải tương đồng tệp cấm (~{float(sim_pct or 0):.1f}%)",
        })

    kw_items = list(prof.get("keyword_context_items") or [])
    for kw in kw_items[:12]:
        if not isinstance(kw, dict):
            continue
        page_num = _parse_page_number(kw.get("page"))
        term = str(kw.get("term") or "").strip()[:120]
        snippet = str(kw.get("snippet") or "").strip()[:700]
        tag = str(kw.get("tag") or "từ ngữ không phù hợp").strip()
        items.append({
            "type": "keyword",
            "page": page_num,
            "tileIndex": None,
            "matchedTerm": term,
            "snippet": snippet,
            "score": int(res.get("moderation_confidence") or 90),
            "note": (f"Trang {page_num} — phát hiện {tag}" if page_num else f"Phát hiện {tag}"),
        })

    violating_cells = list(res.get("violatingCells") or [])
    violating_thumbs = list(res.get("violatingImageThumbs") or [])
    if violating_cells or violating_thumbs:
        count = max(len(violating_cells), len(violating_thumbs), 1)
        for idx in range(min(count, 6)):
            cell_raw = violating_cells[idx] if idx < len(violating_cells) else None
            tile_num = _parse_page_number(cell_raw)
            thumb = violating_thumbs[idx] if idx < len(violating_thumbs) else None
            page_num = _parse_page_number(thumb.get("page")) if isinstance(thumb, dict) else None
            thumb_b64 = thumb.get("thumbnailBase64") if isinstance(thumb, dict) else (thumb if isinstance(thumb, str) else None)
            item_score = int(thumb.get("score") or res.get("moderation_confidence") or 90) if isinstance(thumb, dict) else int(res.get("moderation_confidence") or 90)
            note_parts = []
            if page_num:
                note_parts.append(f"Trang {page_num}")
            if tile_num:
                note_parts.append(f"Ô #{tile_num}")
            loc_prefix = " · ".join(note_parts) if note_parts else "Ảnh nhúng"
            entry: Dict[str, Any] = {
                "type": "visual_image",
                "page": page_num,
                "tileIndex": tile_num,
                "matchedTerm": "",
                "snippet": str(res.get("moderation_reason") or "Phát hiện hình ảnh nhạy cảm / không phù hợp học thuật.")[:400],
                "score": item_score,
                "note": f"{loc_prefix} — phát hiện hình ảnh vi phạm",
            }
            if thumb_b64:
                entry["thumbnailBase64"] = str(thumb_b64)
            items.append(entry)

    emb_texts = list(prof.get("embedding_suspicious_texts") or res.get("embedding_suspicious_texts") or [])
    emb_pages = list(prof.get("embedding_suspicious_pages") or [])
    if not items and (prof.get("embedding_risk") in ("high", "suspect") or emb_texts):
        for idx, txt in enumerate(emb_texts[:4]):
            p_num = _parse_page_number(emb_pages[idx]) if idx < len(emb_pages) else None
            score_val = int(min(99, max(50, round(float(prof.get("embedding_top_neg_prob") or 0.78) * 100))))
            items.append({
                "type": "embedding",
                "page": p_num,
                "tileIndex": None,
                "matchedTerm": "",
                "snippet": str(txt or "")[:650],
                "score": score_val,
                "note": (f"Trang {p_num} — nghi vấn ngữ nghĩa phi học thuật" if p_num else "Nghi vấn ngữ nghĩa phi học thuật"),
            })

    return {
        "summary": str(res.get("moderation_reason") or "Tài liệu không đạt tiêu chuẩn kiểm duyệt học liệu.")[:600],
        "category": str(res.get("moderation_category") or "unrelated_junk"),
        "totalPages": int(prof.get("total_pages") or res.get("total_pages") or 0),
        "items": items,
    }


def _parse_reason_locations(reason: str, category: str, confidence: int) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if not reason:
        return items
    pages = sorted({int(m) for m in _PAGE_RE.findall(reason) if int(m) > 0})[:6]
    tiles = sorted({int(m) for m in _TILE_RE.findall(reason) if int(m) > 0})[:6]
    if tiles:
        for t in tiles:
            items.append({
                "type": "visual_image",
                "page": pages[0] if pages else None,
                "tileIndex": t,
                "matchedTerm": "",
                "snippet": reason[:400],
                "score": confidence,
                "note": f"Ô #{t} — vị trí trích từ kết quả kiểm duyệt",
            })
    elif pages:
        for p in pages:
            items.append({
                "type": "keyword",
                "page": p,
                "tileIndex": None,
                "matchedTerm": "",
                "snippet": reason[:400],
                "score": confidence,
                "note": f"Trang {p} — vị trí trích từ lý do chặn",
            })
    elif "sha-256" in reason.lower() or category == "repeat_evasion_similar":
        items.append({
            "type": "duplicate_hash",
            "page": None,
            "tileIndex": None,
            "matchedTerm": "",
            "snippet": reason[:400],
            "score": confidence,
            "note": "Trùng lặp dấu vân tay tệp vi phạm",
        })
    return items


def _save_evidence_safely(doc: Any, evidence: Dict[str, Any], db: Any) -> None:
    if db is None or not evidence.get("items"):
        return
    try:
        serialized = json.dumps(evidence, ensure_ascii=False)
        if len(serialized.encode("utf-8")) > _MAX_CACHED_EVIDENCE_BYTES:
            return
        doc.moderation_evidence_json = serialized
        db.commit()
    except Exception as save_err:
        logger.debug("Failed caching fallback evidence for %s: %s", getattr(doc, "id", ""), save_err)
        try:
            db.rollback()
        except Exception as rb_err:
            logger.debug("Rollback warning: %s", rb_err)


def resolve_fallback_evidence(doc: Any, phys_path: Optional[Path] = None, db: Any = None) -> Dict[str, Any]:
    """Return stored evidence JSON or synthesize & cache fallback evidence for legacy quarantined docs."""
    ext = (phys_path.suffix if phys_path else Path(str(getattr(doc, "name", "") or "")).suffix).lower().lstrip(".")
    raw_json = getattr(doc, "moderation_evidence_json", None)
    if raw_json:
        try:
            parsed = json.loads(raw_json)
            if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
                if phys_path and phys_path.is_file() and enrich_evidence_with_visual_thumbnails(parsed, phys_path, ext):
                    _save_evidence_safely(doc, parsed, db)
                return parsed
        except Exception as err:
            logger.debug("Invalid moderation_evidence_json on %s: %s", getattr(doc, "id", ""), err)

    reason = str(getattr(doc, "moderation_reason", None) or getattr(doc, "error_message", None) or "")
    category = str(getattr(doc, "moderation_category", None) or "unrelated_junk")
    confidence = int(getattr(doc, "moderation_confidence", None) or 80)
    total_pages = int(getattr(doc, "total_pages", None) or 0)
    evidence: Dict[str, Any] = {
        "summary": reason[:600] or "Tài liệu không đạt tiêu chuẩn kiểm duyệt học liệu.",
        "category": category,
        "totalPages": total_pages,
        "items": [],
    }

    if db is not None and getattr(doc, "file_hash", None):
        try:
            from .models import BlockedDocumentHashDB
            bh = db.query(BlockedDocumentHashDB).filter_by(file_hash=doc.file_hash).first()
            if bh:
                evidence["items"].append({
                    "type": "duplicate_hash",
                    "page": None,
                    "tileIndex": None,
                    "matchedTerm": str(bh.filename or bh.file_hash[:12]),
                    "snippet": str(bh.reason or f"Trùng mã băm SHA-256 với tệp cấm '{bh.filename}'."),
                    "score": 100,
                    "note": "Trùng mã băm SHA-256 tệp đã bị cấm",
                })
        except Exception as bh_err:
            logger.debug("BlockedDocumentHashDB lookup skipped: %s", bh_err)

    # On-demand fast keyword scan if physical file still exists on disk
    if not evidence["items"] and phys_path and phys_path.is_file():
        ext = phys_path.suffix.lower().lstrip(".")
        if ext in ("pdf", "docx", "txt"):
            try:
                from .pre_screener_profile import scan_full_text_and_image_profile
                raw_bytes = phys_path.read_bytes()
                prof = scan_full_text_and_image_profile(raw_bytes, ext, getattr(doc, "name", phys_path.name), run_embedding=False)
                if prof.get("keyword_context_items"):
                    built = build_moderation_evidence(prof, {
                        "moderation_reason": reason,
                        "moderation_category": category,
                        "moderation_confidence": confidence,
                    })
                    evidence["items"] = built["items"]
                    evidence["totalPages"] = int(prof.get("total_pages") or total_pages)
            except Exception as scan_err:
                logger.debug("Fallback evidence scan failed for %s: %s", getattr(doc, "id", ""), scan_err)

    if not evidence["items"]:
        evidence["items"] = _parse_reason_locations(reason, category, confidence)

    if phys_path and phys_path.is_file():
        enrich_evidence_with_visual_thumbnails(evidence, phys_path, ext)

    _save_evidence_safely(doc, evidence, db)
    return evidence


def extract_location_chips(doc: Any) -> List[Dict[str, Any]]:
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
        except Exception:
            pass
    reason = str(getattr(doc, "moderation_reason", None) or getattr(doc, "error_message", None) or "")
    for t in _TILE_RE.findall(reason):
        label = f"Ô #{int(t)}"
        if label not in seen:
            seen.add(label)
            chips.append({"label": label, "page": None, "tileIndex": int(t)})
        if len(chips) >= 3:
            return chips
    for p in _PAGE_RE.findall(reason):
        label = f"Trang {int(p)}"
        if label not in seen:
            seen.add(label)
            chips.append({"label": label, "page": int(p), "tileIndex": None})
        if len(chips) >= 3:
            return chips
    return chips


def extract_inline_preview_pages(
    phys_path: Optional[Path],
    ext: str,
    target_pages: List[int],
    *,
    max_pages: int = 6,
    max_chars: int = 2400,
) -> List[Dict[str, Any]]:
    """Extract safe inline text snippets for target pages so .docx/.pdf can be inspected without downloading."""
    if not phys_path or not phys_path.is_file():
        return []
    ext_l = (ext or phys_path.suffix).lower().lstrip(".")
    clean_targets = sorted({int(p) for p in target_pages if isinstance(p, int) and p > 0})[:max_pages]
    out: List[Dict[str, Any]] = []
    try:
        if ext_l == "pdf":
            import fitz
            with fitz.open(str(phys_path)) as pdf_doc:
                total = len(pdf_doc)
                picks = clean_targets or list(range(1, min(total, 3) + 1))
                rendered_scans = 0
                for pno in picks[:max_pages]:
                    if 1 <= pno <= total:
                        txt = (pdf_doc[pno - 1].get_text("text") or "").strip()[:max_chars]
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
            picks = clean_targets or list(range(1, min(len(v_pages), 3) + 1))
            for pno in picks[:max_pages]:
                if 1 <= pno <= len(v_pages):
                    out.append({"page": pno, "text": v_pages[pno - 1][:max_chars]})
        elif ext_l == "txt":
            raw_txt = phys_path.read_text(encoding="utf-8", errors="replace")
            v_pages = _split_into_virtual_pages(raw_txt) or ([raw_txt] if raw_txt else [])
            picks = clean_targets or list(range(1, min(len(v_pages), 3) + 1))
            for pno in picks[:max_pages]:
                if 1 <= pno <= len(v_pages):
                    out.append({"page": pno, "text": v_pages[pno - 1][:max_chars]})
    except Exception as exc:
        logger.debug("Inline preview extraction failed for %s: %s", phys_path.name, exc)
    return out
