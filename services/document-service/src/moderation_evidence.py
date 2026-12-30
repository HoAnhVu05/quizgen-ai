# -*- coding: utf-8 -*-
"""Structured moderation evidence builder, fallback resolver & inline page previewer."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("document-service.moderation_evidence")

EVIDENCE_VERSION = 2

try:
    from .pre_screener_text import _LEGACY_VN_CHAR_RE, _split_into_virtual_pages
except ImportError:
    _LEGACY_VN_CHAR_RE = re.compile(r"[ÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝàáâãèéêìíòóôõùúý]")

    def _split_into_virtual_pages(full_text: str, page_chars: int = 1500) -> List[str]:
        clean = (full_text or "").strip()
        if not clean:
            return []
        return [clean[i:i + page_chars] for i in range(0, len(clean), page_chars)]

try:
    from .font_engine import UniversalFontEngine
except ImportError:
    try:
        from font_engine import UniversalFontEngine
    except ImportError:
        UniversalFontEngine = None  # type: ignore[assignment]

from .moderation_evidence_preview import (
    extract_inline_preview_pages as _extract_inline_preview_impl,
    extract_location_chips_impl as _extract_location_chips_impl,
)
from .moderation_evidence_visual import (
    enrich_evidence_with_visual_thumbnails,
    render_scanned_pdf_page_b64,
)

_PAGE_RE = re.compile(r"(?:Trang|Page)\s+(\d{1,5})", re.IGNORECASE)
_MAX_CACHED_EVIDENCE_BYTES = 1_800_000
_TILE_RE = re.compile(r"(?:Ô|ô|tile)\s*#?\s*(\d{1,3})")
_STRIKE_NOTICE_RE = re.compile(
    r"(?:\n+|\s*\.\s*|\s+)(Cảnh báo\b[^\n]*?(?:\+\d+\s*điểm|tổng\s*24h\s*:|vi phạm\s*trong\s*24h|tạm khóa)[^\n]*)",
    re.IGNORECASE,
)


def _normalize_legacy_vn(text: str) -> str:
    clean = str(text or "")
    if not clean or UniversalFontEngine is None:
        return clean
    if _LEGACY_VN_CHAR_RE.search(clean):
        try:
            return str(UniversalFontEngine.normalize_vietnamese_text(clean) or clean)
        except Exception as err:
            logger.debug("UniversalFontEngine normalize skipped: %s", type(err).__name__)
    return clean


def split_reason_and_strike(raw_reason: str) -> Tuple[str, str]:
    """Separate strike warning penalty suffix from core moderation reason summary."""
    text = _normalize_legacy_vn(str(raw_reason or "")).strip()
    if not text:
        return "", ""
    m = _STRIKE_NOTICE_RE.search(text)
    if m:
        strike_notice = m.group(1).strip().strip(".")
        summary = text[: m.start()].strip().rstrip(". ;:")
        if summary:
            summary = f"{summary}."
        return summary, strike_notice
    # Also check standalone newline containing strike notice
    if "\n" in text:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        strike_lines = [ln for ln in lines if "tổng 24h" in ln.lower() or re.search(r"\+\d+\s*điểm", ln)]
        if strike_lines:
            clean_lines = [ln for ln in lines if ln not in strike_lines]
            return " ".join(clean_lines).strip(), " ".join(strike_lines).strip()
    return text, ""


def _is_duplicate_hash_reason(reason: str, category: str) -> bool:
    if str(category or "").strip().lower() == "repeat_evasion_similar":
        return True
    low = str(reason or "").lower()
    return any(tok in low for tok in ("sha-256", "trùng lặp", "đã bị cấm trước đó", "trùng mã băm"))


def _parse_page_number(raw: Any) -> Optional[int]:
    if raw is None:
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    text = str(raw).strip()
    m = re.search(r"(\d+)", text)
    if m:
        val = int(m.group(1))
        return val if val > 0 else None
    return None


def build_moderation_evidence(
    profile: Optional[Dict[str, Any]],
    screen_res: Optional[Dict[str, Any]],
    blocked_sim_hit: Optional[Tuple[str, float]] = None,
) -> Dict[str, Any]:
    """Build normalized moderation evidence payload (v2) from profile, screening result & similarity hit."""
    prof = profile if isinstance(profile, dict) else {}
    res = screen_res if isinstance(screen_res, dict) else {}
    clean_summary, strike_notice = split_reason_and_strike(str(res.get("moderation_reason") or ""))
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
        term = _normalize_legacy_vn(str(kw.get("term") or "").strip())[:120]
        snippet = _normalize_legacy_vn(str(kw.get("snippet") or "").strip())[:700]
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
    if not violating_cells and not any(isinstance(t, dict) and _parse_page_number(t.get("tileIndex")) for t in violating_thumbs):
        violating_cells = [int(m) for m in _TILE_RE.findall(clean_summary) if int(m) > 0][:6]
    if violating_cells or violating_thumbs:
        count = max(len(violating_cells), len(violating_thumbs), 1)
        seen_tiles: set[int] = set()
        for idx in range(min(count, 6)):
            thumb = violating_thumbs[idx] if idx < len(violating_thumbs) else None
            cell_raw = violating_cells[idx] if idx < len(violating_cells) else None
            tile_num = _parse_page_number(cell_raw) or (
                _parse_page_number(thumb.get("tileIndex")) if isinstance(thumb, dict) else None
            )
            if tile_num is not None:
                if tile_num in seen_tiles:
                    continue
                seen_tiles.add(tile_num)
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
                "snippet": "" if thumb_b64 else clean_summary[:400],
                "score": item_score,
                "note": f"{loc_prefix} — phát hiện hình ảnh vi phạm",
            }
            if thumb_b64:
                entry["thumbnailBase64"] = str(thumb_b64)
            if isinstance(thumb, dict) and thumb.get("mediaPath"):
                entry["mediaPath"] = str(thumb["mediaPath"])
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
                "snippet": _normalize_legacy_vn(str(txt or ""))[:650],
                "score": score_val,
                "note": (f"Trang {p_num} — nghi vấn ngữ nghĩa phi học thuật" if p_num else "Nghi vấn ngữ nghĩa phi học thuật"),
            })

    return {
        "evidenceVersion": EVIDENCE_VERSION,
        "summary": (clean_summary or "Tài liệu không đạt tiêu chuẩn kiểm duyệt học liệu.")[:600],
        "strikeNotice": strike_notice[:300],
        "category": str(res.get("moderation_category") or "unrelated_junk"),
        "totalPages": int(prof.get("total_pages") or res.get("total_pages") or 0),
        "items": items,
    }


def _parse_reason_locations(reason: str, category: str, confidence: int) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    clean_reason, _ = split_reason_and_strike(reason)
    if not clean_reason:
        return items
    pages = sorted({int(m) for m in _PAGE_RE.findall(clean_reason) if int(m) > 0})[:6]
    tiles = sorted({int(m) for m in _TILE_RE.findall(clean_reason) if int(m) > 0})[:6]
    if tiles:
        for t in tiles:
            items.append({
                "type": "visual_image",
                "page": pages[0] if pages else None,
                "tileIndex": t,
                "matchedTerm": "",
                "snippet": "",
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
                "snippet": "",
                "score": confidence,
                "note": f"Trang {p} — vị trí trích từ lý do chặn",
            })
    elif _is_duplicate_hash_reason(clean_reason, category):
        items.append({
            "type": "duplicate_hash",
            "page": None,
            "tileIndex": None,
            "matchedTerm": "",
            "snippet": clean_reason[:400],
            "score": confidence,
            "note": "Trùng lặp dấu vân tay tệp vi phạm",
        })
    return items


def _save_evidence_safely(doc: Any, evidence: Dict[str, Any], db: Any) -> None:
    if db is None or not isinstance(evidence, dict):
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


def _is_cached_evidence_valid(parsed: Any, raw_reason: str, category: str) -> bool:
    if not isinstance(parsed, dict) or not isinstance(parsed.get("items"), list):
        return False
    if int(parsed.get("evidenceVersion") or 0) < EVIDENCE_VERSION:
        return False
    items = parsed["items"]
    if any(isinstance(it, dict) and it.get("type") == "duplicate_hash" for it in items) and not _is_duplicate_hash_reason(raw_reason, category):
        return False
    reason_tiles = {int(m) for m in _TILE_RE.findall(str(raw_reason or "")) if int(m) > 0}
    if reason_tiles:
        visual_items = [it for it in items if isinstance(it, dict) and it.get("type") == "visual_image"]
        if visual_items and all(_parse_page_number(it.get("tileIndex")) is None for it in visual_items):
            return False
    return True


def resolve_fallback_evidence(doc: Any, phys_path: Optional[Path] = None, db: Any = None) -> Dict[str, Any]:
    """Return stored evidence JSON (v2) or re-synthesize & cache clean evidence for legacy docs."""
    ext = (phys_path.suffix if phys_path else Path(str(getattr(doc, "name", "") or "")).suffix).lower().lstrip(".")
    reason = str(getattr(doc, "moderation_reason", None) or getattr(doc, "error_message", None) or "")
    category = str(getattr(doc, "moderation_category", None) or "unrelated_junk")
    confidence = int(getattr(doc, "moderation_confidence", None) or 80)
    total_pages = int(getattr(doc, "total_pages", None) or 0)

    raw_json = getattr(doc, "moderation_evidence_json", None)
    if raw_json:
        try:
            parsed = json.loads(raw_json)
            if _is_cached_evidence_valid(parsed, reason, category):
                if phys_path and phys_path.is_file() and enrich_evidence_with_visual_thumbnails(parsed, phys_path, ext):
                    _save_evidence_safely(doc, parsed, db)
                return parsed
            if isinstance(parsed, dict) and (parsed.get("violatingImageThumbs") or parsed.get("violatingCells")):
                migrated = build_moderation_evidence(
                    {"total_pages": total_pages},
                    {**parsed, "moderation_reason": reason or parsed.get("reason") or "", "moderation_category": category, "moderation_confidence": confidence},
                )
                if phys_path and phys_path.is_file():
                    enrich_evidence_with_visual_thumbnails(migrated, phys_path, ext)
                _save_evidence_safely(doc, migrated, db)
                return migrated
        except Exception as err:
            logger.debug("Invalid moderation_evidence_json on %s: %s", getattr(doc, "id", ""), err)

    clean_summary, strike_notice = split_reason_and_strike(reason)
    evidence: Dict[str, Any] = {
        "evidenceVersion": EVIDENCE_VERSION,
        "summary": clean_summary[:600] or "Tài liệu không đạt tiêu chuẩn kiểm duyệt học liệu.",
        "strikeNotice": strike_notice[:300],
        "category": category,
        "totalPages": total_pages,
        "items": [],
    }

    is_dup_reason = _is_duplicate_hash_reason(clean_summary, category)
    if is_dup_reason and db is not None and getattr(doc, "file_hash", None):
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

    reason_items = _parse_reason_locations(clean_summary, category, confidence) if not evidence["items"] else []
    has_visual_from_reason = any(it.get("type") == "visual_image" for it in reason_items)

    # On-demand fast keyword scan if physical file exists and we don't already have visual/dup hits
    if not evidence["items"] and not has_visual_from_reason and phys_path and phys_path.is_file():
        scan_ext = phys_path.suffix.lower().lstrip(".")
        if scan_ext in ("pdf", "docx", "txt"):
            try:
                from .pre_screener_profile import scan_full_text_and_image_profile
                raw_bytes = phys_path.read_bytes()
                prof = scan_full_text_and_image_profile(raw_bytes, scan_ext, getattr(doc, "name", phys_path.name), run_embedding=False)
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
        evidence["items"] = reason_items

    if phys_path and phys_path.is_file():
        enrich_evidence_with_visual_thumbnails(evidence, phys_path, ext)

    _save_evidence_safely(doc, evidence, db)
    return evidence


def extract_location_chips(doc: Any) -> List[Dict[str, Any]]:
    """Extract up to 3 compact location chips ('Trang 61', 'Ô #10') for quarantine list rows."""
    return _extract_location_chips_impl(doc, split_reason_and_strike)


def extract_inline_preview_pages(
    phys_path: Optional[Path],
    ext: str,
    target_pages: List[int],
    *,
    max_pages: int = 6,
    max_chars: int = 2400,
) -> List[Dict[str, Any]]:
    """Extract safe inline Unicode text/scan previews ONLY for explicitly violated target_pages."""
    return _extract_inline_preview_impl(
        phys_path,
        ext,
        target_pages,
        normalize_fn=_normalize_legacy_vn,
        max_pages=max_pages,
        max_chars=max_chars,
    )
