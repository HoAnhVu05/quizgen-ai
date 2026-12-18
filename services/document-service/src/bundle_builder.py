# -*- coding: utf-8 -*-
"""
Media Slot Anchor Cache & Distributed Worker Bundle Packager (`bundle_builder.py`).

Chức năng:
1. Lưu bản bóc tách gốc có neo vị trí `[[MEDIA_SLOT:{slot_id}]]` vào `/app/data/parsed_cache/{doc_id}.raw_pages_slots.json`.
2. Đóng gói các phần Server chưa xử lý hoàn hảo thành 1 tệp nén duy nhất `{doc_id}_{run_id}_bundle.zip`:
   - `manifest.json` (doc_id, run_id, scan_language, danh sách slots & vị trí/caption gợi ý)
   - `slots/{slot_id}.{ext}`:
     + Trang PDF scan / trang CMap lỗi / trang Toán vỡ (`selective_vision_needed`) hoặc có ảnh nhúng
     + Công thức Word MathType cũ (`.wmf` / `.emf`) nguyên bản để Windows Worker render -> LaTeX OCR
     + Ảnh nhúng Word / PDF (đã lọc icon < 20x16px, kẻ sọc, mã vạch ISBN & khử trùng SHA-256)
3. Khi Worker gửi kết quả về (`apply_worker_patch_to_slots`), mở đúng bản gốc còn neo `[[MEDIA_SLOT:...]]`,
   ghép text / LaTeX / Markdown Table / thẻ Figure + ảnh crop vào đúng 100% vị trí ban đầu.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    fitz = None  # type: ignore[assignment]

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None  # type: ignore[assignment]

try:
    from .storage_helpers import EXTRACTED_IMAGES_DIR, STORAGE_DIR
except ImportError:
    from storage_helpers import EXTRACTED_IMAGES_DIR, STORAGE_DIR

logger = logging.getLogger("document-service.bundle_builder")

DATA_DIR = STORAGE_DIR.parent
PARSED_CACHE_DIR = DATA_DIR / "parsed_cache"
WORKER_BUNDLES_DIR = DATA_DIR / "worker_bundles"

_SLOT_RE = re.compile(r"\[\[MEDIA_SLOT:([A-Za-z0-9_\-]+)\]\]")
_LEGACY_DIAG_TAG_RE = re.compile(r"^\[Từ khóa sơ đồ trang[^\]]*\]$", re.IGNORECASE)
_CORRUPT_GLYPH_RE = re.compile(r"[\ufffd\ue000-\uefff\uf100-\uf8df\u25a0\u25a1\u25ac\u25ad\u25ae\u25af]")


def _clean_figure_labels(raw_labels: str) -> str:
    """Loại bỏ ký tự nhiễu/ký hiệu đơn lẻ và khử trùng lặp nhãn OCR trên hình minh họa."""
    if not raw_labels:
        return ""
    seen: set = set()
    cleaned: List[str] = []
    for part in str(raw_labels).split(","):
        tok = re.sub(r"[\ufffd\ue000-\uefff\uf100-\uf8df\u25a0\u25a1\u25ac\u25ad\u25ae\u25af○●▶◀▲▼►◄→←↔↑↓]", "", part).strip()
        # Bỏ các ký tự Hán/Nhật/Hàn đơn lẻ bị OCR nhầm từ dấu '+' hoặc trục tọa độ (vd: '十')
        if not tok or len(tok) <= 1 or re.fullmatch(r"[\u4e00-\u9fff\W_]+", tok):
            continue
        low = tok.lower()
        if low in seen:
            continue
        seen.add(low)
        cleaned.append(tok)
    return ", ".join(cleaned[:12])[:220]
_CAPTION_HINT_RE = re.compile(
    r"(?:Hình|Sơ đồ|Biểu đồ|Đồ thị|Figure|Fig\.?|Diagram|Chart)\s+[0-9A-Za-z\.\-]+[^\n\r]{0,90}",
    re.IGNORECASE,
)


def _local_tag(el: ET.Element) -> str:
    tag = str(getattr(el, "tag", "") or "")
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _is_micro_or_decorative(blob: bytes, ext: str) -> bool:
    """Giữ cả công thức nhỏ (>= 20x16 px), chỉ loại icon vi mô < 20x16 hoặc dải kẻ > 10:1."""
    if not blob or len(blob) < 350:
        return True
    clean_ext = ext.lower().lstrip(".")
    if clean_ext in ("wmf", "emf"):
        # Công thức MathType OLE .wmf/.emf chỉ cần >= 350 byte là giữ để Worker Windows render
        return False
    if Image is None:
        return len(blob) < 800
    try:
        with Image.open(io.BytesIO(blob)) as im:
            w, h = im.size
            if w < 20 or h < 16:
                return True
            if max(w / max(1, h), h / max(1, w)) > 10.5:
                return True
    except Exception:
        return True
    return False


def _extract_docx_ordered_media_slots(
    file_bytes: bytes,
) -> List[Dict[str, Any]]:
    """
    Duyệt `word/document.xml` theo đúng thứ tự đoạn văn để tìm toàn bộ ảnh & MathType OLE (.wmf/.emf)
    kèm ngữ cảnh chữ đứng sát trước/sau và gợi ý chú thích (caption).
    """
    if not file_bytes or not file_bytes.startswith(b"PK\x03\x04"):
        return []

    slots: List[Dict[str, Any]] = []
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            names_lower = {n.lower(): n for n in zf.namelist()}
            doc_xml_name = names_lower.get("word/document.xml")
            rels_xml_name = names_lower.get("word/_rels/document.xml.rels")
            if not doc_xml_name or not rels_xml_name:
                return []

            rels_map: Dict[str, str] = {}
            try:
                rels_root = ET.fromstring(zf.read(rels_xml_name))
                for rel in rels_root:
                    rid = rel.attrib.get("Id") or ""
                    target = rel.attrib.get("Target") or ""
                    if rid and target:
                        clean_t = target.lstrip("/")
                        if not clean_t.lower().startswith("word/"):
                            clean_t = f"word/{clean_t}"
                        rels_map[rid] = clean_t
            except Exception:
                return []

            root = ET.fromstring(zf.read(doc_xml_name))
            body = None
            for ch in root:
                if _local_tag(ch) == "body":
                    body = ch
                    break
            if body is None:
                return []

            seen_hashes: Dict[str, int] = {}
            raw_entries: List[Dict[str, Any]] = []
            body_blocks = list(body)
            body_para_texts: List[str] = []
            for block in body_blocks:
                p_texts = [
                    (el.text or "").strip()
                    for el in block.iter()
                    if _local_tag(el) == "t" and (el.text or "").strip()
                ]
                body_para_texts.append(re.sub(r"\s+", " ", " ".join(p_texts)).strip())

            probe_seen_in_body: Dict[str, int] = {}
            for p_idx, block in enumerate(body_blocks):
                para_text = body_para_texts[p_idx]
                probe_key = para_text[:45].strip()
                probe_occ = probe_seen_in_body.get(probe_key, 0)
                if len(probe_key) >= 12:
                    probe_seen_in_body[probe_key] = probe_occ + 1

                prev_ctx = ""
                for j in range(p_idx - 1, -1, -1):
                    if body_para_texts[j]:
                        prev_ctx = body_para_texts[j][-80:]
                        break
                next_ctx = ""
                for j in range(p_idx + 1, len(body_para_texts)):
                    if body_para_texts[j]:
                        next_ctx = body_para_texts[j][:80]
                        break

                # Chỉ duyệt `<mc:Choice>` bên trong `<mc:AlternateContent>` (tránh nhân đôi slot ảnh từ `<mc:Fallback>`)
                found_rids: List[Tuple[str, bool]] = []
                seen_rids_in_block: set = set()

                def _walk_media_rids(node: Any) -> None:
                    ln = _local_tag(node)
                    if ln == "AlternateContent":
                        choice_el = next((ch for ch in node if _local_tag(ch) == "Choice"), None)
                        target_children = [choice_el] if choice_el is not None else list(node)
                        for ch in target_children:
                            _walk_media_rids(ch)
                        return
                    if ln in ("blip", "imagedata", "OLEObject"):
                        is_ole = ln in ("imagedata", "OLEObject")
                        for attr_k, attr_v in node.attrib.items():
                            ak = attr_k.rsplit("}", 1)[-1]
                            if ak in ("embed", "id") and attr_v in rels_map:
                                key_pair = (attr_v, is_ole)
                                if key_pair not in seen_rids_in_block:
                                    seen_rids_in_block.add(key_pair)
                                    found_rids.append(key_pair)
                    for ch in node:
                        _walk_media_rids(ch)

                _walk_media_rids(block)

                for rid, is_ole in found_rids:
                    media_path = rels_map.get(rid, "")
                    actual_name = names_lower.get(media_path.lower())
                    if not actual_name:
                        continue
                    blob = zf.read(actual_name)
                    ext = Path(actual_name).suffix.lower().lstrip(".") or "png"
                    if ext not in ("png", "jpg", "jpeg", "webp", "bmp", "gif", "wmf", "emf"):
                        continue
                    if _is_micro_or_decorative(blob, ext):
                        continue
                    sha = hashlib.sha256(blob).hexdigest()[:16]
                    seen_hashes[sha] = seen_hashes.get(sha, 0) + 1
                    raw_entries.append({
                        "para_idx": p_idx,
                        "para_text": para_text,
                        "probe_occ": probe_occ,
                        "prev_ctx": prev_ctx,
                        "next_ctx": next_ctx,
                        "ext": "jpg" if ext == "jpeg" else ext,
                        "blob": blob,
                        "sha": sha,
                        "is_ole": is_ole or ext in ("wmf", "emf"),
                    })

            # Khử ảnh lặp nhiều lần (header/footer logo lặp >= 3 lần)
            for idx, entry in enumerate(raw_entries):
                if seen_hashes.get(entry["sha"], 0) >= 3 and not entry["is_ole"]:
                    continue
                slot_id = f"docx_s{len(slots) + 1:03d}"
                cap = ""
                if entry["para_text"]:
                    m = _CAPTION_HINT_RE.search(entry["para_text"])
                    if m:
                        cap = m.group(0).strip()
                slots.append({
                    "slotId": slot_id,
                    "kind": "mathtype_wmf" if entry["ext"] in ("wmf", "emf") else "embedded_image",
                    "ext": entry["ext"],
                    "blob": entry["blob"],
                    "sha": entry["sha"],
                    "paraIdx": entry["para_idx"],
                    "probeOccurrence": entry["probe_occ"],
                    "prevContext": entry["prev_ctx"],
                    "nextContext": entry["next_ctx"],
                    "anchorContext": entry["para_text"][:160],
                    "caption": cap,
                    "pageNumber": 1,
                })
    except Exception as exc:
        logger.warning("[BundleBuilder] DOCX slot extraction warning: %s", exc)
    return slots


def _inject_docx_slots_into_pages(
    pages: List[Dict[str, Any]],
    docx_slots: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Chèn thẻ neo `[[MEDIA_SLOT:...]]` vào các pseudo-page DOCX tại gần vị trí đoạn văn chứa ảnh."""
    if not pages or not docx_slots:
        return [dict(p) for p in pages]

    cloned_pages = [
        {
            "page_number": int(p.get("page_number") or idx + 1),
            "text": str(p.get("text") or ""),
            "images": list(p.get("images") or []),
        }
        for idx, p in enumerate(pages)
    ]
    total_pages = len(cloned_pages)
    max_p_idx = max([int(s.get("paraIdx", 0)) for s in docx_slots] + [1])

    cursor_page_idx = 0
    cursor_offset = 0
    prev_para_idx = -1
    prev_insert_page = 0
    prev_insert_offset = 0

    for s in docx_slots:
        anchor_tok = f"[[MEDIA_SLOT:{s['slotId']}]]"
        p_idx_val = int(s.get("paraIdx", -1))

        # Nhiều slot nằm trong cùng 1 đoạn văn: nối tiếp ngay sau slot trước đó
        if p_idx_val >= 0 and p_idx_val == prev_para_idx:
            pg = cloned_pages[prev_insert_page]
            insert_str = f"\n{anchor_tok}"
            pg["text"] = pg["text"][:prev_insert_offset] + insert_str + pg["text"][prev_insert_offset:]
            prev_insert_offset += len(insert_str)
            cursor_page_idx = prev_insert_page
            cursor_offset = prev_insert_offset
            s["pageNumber"] = pg["page_number"]
            continue

        ctx = str(s.get("anchorContext") or "").strip()
        prev_snip = str(s.get("prevContext") or "").strip()[-35:]
        next_snip = str(s.get("nextContext") or "").strip()[:35]
        target_occ = max(0, int(s.get("probeOccurrence") or 0))
        placed = False

        if ctx and len(ctx) >= 12:
            probe = ctx[:45].strip()
            match_page_idx: Optional[int] = None
            match_pos: Optional[int] = None

            # 1) Ưu tiên khớp theo ngữ cảnh đoạn trước/sau từ vị trí con trỏ tiến tới
            if len(prev_snip) >= 10 or len(next_snip) >= 10:
                for p_i in range(cursor_page_idx, total_pages):
                    pg_txt = cloned_pages[p_i]["text"]
                    search_from = cursor_offset if p_i == cursor_page_idx else 0
                    while True:
                        pos = pg_txt.find(probe, search_from)
                        if pos < 0:
                            break
                        ctx_ok = False
                        if len(prev_snip) >= 10:
                            win_before = pg_txt[max(0, pos - 240):pos]
                            if prev_snip in win_before:
                                ctx_ok = True
                        if not ctx_ok and len(next_snip) >= 10:
                            after_start = pos + len(probe)
                            win_after = pg_txt[after_start:after_start + 240]
                            if next_snip in win_after:
                                ctx_ok = True
                        if ctx_ok:
                            match_page_idx = p_i
                            match_pos = pos
                            break
                        search_from = pos + len(probe)
                    if match_page_idx is not None:
                        break

            # 2) Fallback: đếm số lần xuất hiện của probe từ đầu và đảm bảo không lùi trước cursor
            if match_page_idx is None:
                occ_counter = 0
                first_after_cursor: Optional[Tuple[int, int]] = None
                for p_i, pg in enumerate(cloned_pages):
                    pg_txt = pg["text"]
                    search_from = 0
                    while True:
                        pos = pg_txt.find(probe, search_from)
                        if pos < 0:
                            break
                        is_after_cursor = (p_i > cursor_page_idx) or (p_i == cursor_page_idx and pos >= cursor_offset)
                        if is_after_cursor and first_after_cursor is None:
                            first_after_cursor = (p_i, pos)
                        if occ_counter == target_occ and is_after_cursor:
                            match_page_idx = p_i
                            match_pos = pos
                            break
                        occ_counter += 1
                        search_from = pos + len(probe)
                    if match_page_idx is not None:
                        break
                if match_page_idx is None and first_after_cursor is not None:
                    match_page_idx, match_pos = first_after_cursor

            if match_page_idx is not None and match_pos is not None:
                pg = cloned_pages[match_page_idx]
                insert_at = match_pos + len(probe)
                insert_str = f"\n{anchor_tok}"
                pg["text"] = pg["text"][:insert_at] + insert_str + pg["text"][insert_at:]
                s["pageNumber"] = pg["page_number"]
                cursor_page_idx = match_page_idx
                cursor_offset = insert_at + len(insert_str)
                prev_para_idx = p_idx_val
                prev_insert_page = match_page_idx
                prev_insert_offset = cursor_offset
                placed = True

        if not placed:
            target_p = min(
                total_pages - 1,
                max(cursor_page_idx, int((int(s.get("paraIdx", 0)) / max(1, max_p_idx)) * max(0, total_pages - 1))),
            )
            pg = cloned_pages[target_p]
            base_txt = pg["text"]
            new_txt = (base_txt + f"\n{anchor_tok}").strip()
            pg["text"] = new_txt
            s["pageNumber"] = pg["page_number"]
            cursor_page_idx = target_p
            cursor_offset = len(new_txt)
            prev_para_idx = p_idx_val
            prev_insert_page = target_p
            prev_insert_offset = cursor_offset

    return cloned_pages


def _extract_pdf_hard_page_slots(
    file_bytes: bytes,
    pages: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Xác định các trang PDF cần GPU Worker nâng cấp sâu:
    - Trang ít text / lỗi chính tả nặng (scan hoặc CMap vỡ mà Tesseract làm tạm)
    - Trang có công thức toán / bảng vỡ dòng (`selective_vision_needed`)
    - Trang có ảnh raster cần tách gọn vùng Figure (`page.get_images()`)
    Gắn neo `[[MEDIA_SLOT:pdf_p_{page_number}]]` ở bản cache gốc cho Worker vá lại chuẩn.
    """
    raw_pages = [
        {
            "page_number": int(p.get("page_number") or idx + 1),
            "text": str(p.get("text") or ""),
            "images": list(p.get("images") or []),
        }
        for idx, p in enumerate(pages)
    ]
    slots: List[Dict[str, Any]] = []
    if fitz is None or not hasattr(fitz, "open") or not file_bytes:
        return raw_pages, slots

    try:
        from .pdf_semantic_helper import assess_page_selective_vision_need
        from .vietnamese_lexical_scorer import VietnameseLexicalScorer
    except ImportError:
        from pdf_semantic_helper import assess_page_selective_vision_need
        from vietnamese_lexical_scorer import VietnameseLexicalScorer

    doc = None
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        total_pages = min(len(doc), len(raw_pages))
        for p_idx in range(total_pages):
            pg_obj = doc[p_idx]
            pg_text = raw_pages[p_idx]["text"]
            ev = VietnameseLexicalScorer.assess_text(pg_text) if len(pg_text.strip()) >= 20 else {"needs_ocr": True, "corrupted_ratio": 1.0}
            has_corrupt_glyphs = len(_CORRUPT_GLYPH_RE.findall(pg_text)) >= 2
            needs_deep_ocr = (
                len(pg_text.strip()) < 45
                or bool(ev.get("needs_ocr"))
                or float(ev.get("corrupted_ratio") or 0.0) > 0.04
                or has_corrupt_glyphs
            )
            has_images = bool(pg_obj.get_images(full=False))
            is_hard_math = False
            try:
                pg_dict = pg_obj.get_text("dict") or {}
                is_hard_math = assess_page_selective_vision_need(pg_text, pg_dict, found_table_count=0)
            except Exception:
                pass

            if not (needs_deep_ocr or is_hard_math or has_images):
                continue

            # Render trang ~170 DPI (nhưng giới hạn cạnh dài tối đa 1760px để không làm vỡ RAM/PaddleX với trang scan khổ lớn)
            try:
                rect = pg_obj.rect
                max_pts = max(1.0, float(max(rect.width, rect.height)))
                zoom = min(170.0 / 72.0, 1760.0 / max_pts)
                pix = pg_obj.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False, annots=False)
                png_bytes = pix.tobytes("png")
                pix = None
            except Exception:
                continue

            page_num = raw_pages[p_idx]["page_number"]
            slot_id = f"pdf_p_{page_num:04d}"
            # Kiến trúc bất biến: Chỉ dùng full_page_replace khi văn bản gốc bị scan/thiếu/vỡ font;
            # trang PDF số đã có text sạch (kể cả khi chứa công thức) luôn giữ prose gốc, chỉ bổ sung hình & công thức.
            mode = "full_page_replace" if needs_deep_ocr else "figure_and_formula_augment"
            slot_modes = raw_pages[p_idx].setdefault("slotModes", {})
            slot_modes[slot_id] = mode
            if mode == "full_page_replace":
                # Lưu fallback text hiện tại trong manifest để nếu Worker lỗi thì giữ, còn bản gốc neo [[MEDIA_SLOT:...]]
                raw_pages[p_idx]["fallbackText"] = pg_text
                raw_pages[p_idx]["text"] = f"[[MEDIA_SLOT:{slot_id}]]"
            else:
                # Trang chữ sạch nhưng có ảnh: giữ text sạch, cắm neo cuối trang để Worker bổ sung mô tả ảnh / figure crop
                # Không gán fallbackText = pg_text để tránh nhân đôi nội dung nếu slot bỏ trống hoặc lỗi
                raw_pages[p_idx]["fallbackText"] = ""
                raw_pages[p_idx]["text"] = f"{pg_text}\n[[MEDIA_SLOT:{slot_id}]]".strip()

            slots.append({
                "slotId": slot_id,
                "kind": "pdf_page",
                "mode": mode,
                "ext": "png",
                "blob": png_bytes,
                "pageNumber": page_num,
                "existingTextHint": pg_text[:400],
            })
    except Exception as exc:
        logger.warning("[BundleBuilder] PDF slot inspection warning: %s", exc)
    finally:
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass

    return raw_pages, slots


def build_and_save_worker_bundle(
    document_id: str,
    run_id: str,
    ext: str,
    file_bytes: bytes,
    parsed_pages: List[Dict[str, Any]],
    scan_language: str = "auto",
) -> Dict[str, Any]:
    """
    Tạo và lưu:
    1) `parsed_cache/{doc_id}.raw_pages_slots.json` chứa cấu trúc gốc kèm thẻ `[[MEDIA_SLOT:...]]`
    2) `worker_bundles/{doc_id}_{run_id}_bundle.zip` nếu tài liệu có slot cần Worker GPU nâng cấp.
    Trả về `{"hasBundle": bool, "bundlePath": Optional[str], "totalSlots": int, "tempPages": List[Dict]}`.
    """
    PARSED_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    WORKER_BUNDLES_DIR.mkdir(parents=True, exist_ok=True)
    clean_ext = (ext or "").strip().lower().lstrip(".")

    slots: List[Dict[str, Any]] = []
    if clean_ext == "docx":
        docx_slots = _extract_docx_ordered_media_slots(file_bytes)
        raw_pages_slots = _inject_docx_slots_into_pages(parsed_pages, docx_slots)
        slots = docx_slots
    elif clean_ext == "pdf":
        raw_pages_slots, pdf_slots = _extract_pdf_hard_page_slots(file_bytes, parsed_pages)
        slots = pdf_slots
    else:
        raw_pages_slots = [dict(p) for p in parsed_pages]

    cache_file = PARSED_CACHE_DIR / f"{document_id}.raw_pages_slots.json"
    bundle_path: Optional[str] = None

    if slots:
        cache_payload = {
            "documentId": document_id,
            "runId": run_id,
            "run_id": run_id,
            "ext": clean_ext,
            "scanLanguage": scan_language,
            "createdAt": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
            "pages": raw_pages_slots,
            "slotIds": [s["slotId"] for s in slots],
        }
        cache_file.write_text(json.dumps(cache_payload, ensure_ascii=False), encoding="utf-8")

        bundle_file = WORKER_BUNDLES_DIR / f"{document_id}_{run_id}_bundle.zip"
        manifest_slots = []
        with zipfile.ZipFile(bundle_file, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for s in slots:
                rel_path = f"slots/{s['slotId']}.{s['ext']}"
                zf.writestr(rel_path, s["blob"])
                manifest_slots.append({
                    "slotId": s["slotId"],
                    "kind": s["kind"],
                    "mode": s.get("mode", "replace"),
                    "ext": s["ext"],
                    "file": rel_path,
                    "pageNumber": int(s.get("pageNumber") or 1),
                    "caption": s.get("caption") or "",
                    "anchorContext": s.get("anchorContext") or "",
                    "existingTextHint": s.get("existingTextHint") or "",
                })
            manifest = {
                "documentId": document_id,
                "runId": run_id,
                "ext": clean_ext,
                "scanLanguage": scan_language,
                "totalSlots": len(manifest_slots),
                "slots": manifest_slots,
            }
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        bundle_path = str(bundle_file)
    else:
        if cache_file.exists():
            try:
                cache_file.unlink()
            except Exception:
                pass

    return {
        "hasBundle": bool(slots and bundle_path),
        "bundlePath": bundle_path,
        "totalSlots": len(slots),
        "rawCachePath": str(cache_file) if slots else None,
    }


def apply_worker_patch_to_slots(
    document_id: str,
    run_id: str,
    slot_results: Dict[str, Dict[str, Any]],
    cropped_figures_map: Dict[str, bytes],
) -> Optional[List[Dict[str, Any]]]:
    """
    Ghép kết quả Worker trả về đúng 100% vị trí `[[MEDIA_SLOT:...]]` trong `raw_pages_slots.json`.
    Lưu các ảnh `Figure` đã crop vào `EXTRACTED_IMAGES_DIR` và gán đúng trang/chunk tương ứng.
    """
    cache_file = PARSED_CACHE_DIR / f"{document_id}.raw_pages_slots.json"
    if not cache_file.exists():
        return None
    try:
        payload = json.loads(cache_file.read_text(encoding="utf-8"))
    except Exception:
        return None

    stored_run_id = str(payload.get("runId") or payload.get("run_id") or "").strip()
    incoming_run_id = str(run_id or "").strip()
    if stored_run_id and stored_run_id != incoming_run_id:
        logger.warning("[BundleBuilder] Stale runId patch ignored for %s (stored=%s, incoming=%s)", document_id, stored_run_id, incoming_run_id)
        return None

    EXTRACTED_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    raw_pages = payload.get("pages") or []
    merged_pages: List[Dict[str, Any]] = []

    for page_item in raw_pages:
        page_num = int(page_item.get("page_number") or 1)
        txt = str(page_item.get("text") or "")
        fallback_txt = str(page_item.get("fallbackText") or "")
        slot_modes = page_item.get("slotModes") or {}
        page_imgs = list(page_item.get("images") or [])

        # Nếu là trang PDF full_page_replace và có slot pdf_p_XXXX
        slot_matches = _SLOT_RE.findall(txt)
        for sid in slot_matches:
            res = slot_results.get(sid)
            token = f"[[MEDIA_SLOT:{sid}]]"
            is_full_replace = (slot_modes.get(sid) == "full_page_replace") or (
                sid.startswith("pdf_p_") and txt.strip() == token
            )
            if not isinstance(res, dict):
                # Fallback nếu Worker bỏ sót slot này (chỉ khôi phục fallback_txt khi full_page_replace)
                repl = fallback_txt if is_full_replace else ""
                txt = txt.replace(token, repl, 1)
                continue

            res_kind = str(res.get("resultType") or "text").lower()
            out_text = str(res.get("text") or "").strip()
            if not is_full_replace and out_text and _LEGACY_DIAG_TAG_RE.match(out_text):
                out_text = ""
            figs = res.get("figures") or []

            # Lưu các ảnh Figure cắt gọn từ trang scan hoặc ảnh nhúng được giữ lại
            fig_tags: List[str] = []
            for f_idx, fig in enumerate(figs):
                if not isinstance(fig, dict):
                    continue
                fig_file_key = str(fig.get("file") or "")
                fig_bytes = cropped_figures_map.get(fig_file_key)
                cap = str(fig.get("caption") or "").strip() or f"Hình minh họa trang {page_num} (#{f_idx + 1})"
                ocr_labels = _clean_figure_labels(str(fig.get("labels") or ""))
                desc = str(fig.get("description") or "").strip()

                if fig_bytes and len(fig_bytes) >= 150:
                    safe_fname = f"{document_id}_w_{sid}_fig{f_idx + 1}.png"
                    saved_path = EXTRACTED_IMAGES_DIR / safe_fname
                    saved_path.write_bytes(fig_bytes)
                    sha = hashlib.sha256(fig_bytes).hexdigest()[:16]
                    page_imgs.append({
                        "id": f"img-{document_id}-{sid}-{f_idx + 1}",
                        "url": f"/api/v1/documents/images/{safe_fname}",
                        "path": str(saved_path),
                        "page": page_num,
                        "page_number": page_num,
                        "width": int(fig.get("width") or 0),
                        "height": int(fig.get("height") or 0),
                        "sha256": sha,
                        "caption": cap[:180],
                    })
                label_part = f" | Từ khóa trên hình: {ocr_labels}" if ocr_labels else ""
                desc_part = f" | Mô tả: {desc}" if desc else ""
                fig_tags.append(f"[HÌNH VẼ: {cap}{label_part}{desc_part}]")

            if res_kind == "figure" and fig_tags and not out_text:
                replacement = "\n".join(fig_tags)
            elif fig_tags:
                replacement = (out_text + "\n" + "\n".join(fig_tags)).strip()
            else:
                replacement = out_text if out_text else (fallback_txt if is_full_replace else "")

            txt = txt.replace(token, replacement, 1)

        # Khử trùng ảnh theo sha256 trên cùng trang
        seen_sha = set()
        dedup_imgs = []
        for im in page_imgs:
            s_val = str(im.get("sha256") or im.get("id") or "")
            if s_val and s_val in seen_sha:
                continue
            if s_val:
                seen_sha.add(s_val)
            dedup_imgs.append(im)

        merged_pages.append({
            "page_number": page_num,
            "text": re.sub(r"\n{3,}", "\n\n", txt).strip(),
            "images": dedup_imgs,
        })

    return merged_pages


def cleanup_worker_artifacts(document_id: str, bundle_path: Optional[str] = None) -> None:
    """Dọn sạch bundle.zip & parsed_cache khi tài liệu bị xóa/hủy hoặc nâng cấp xong."""
    if bundle_path:
        try:
            bp = Path(bundle_path)
            if bp.exists():
                bp.unlink()
        except Exception:
            pass
    try:
        if WORKER_BUNDLES_DIR.exists():
            for f in WORKER_BUNDLES_DIR.glob(f"{document_id}_*_bundle.zip"):
                try:
                    f.unlink()
                except Exception:
                    pass
    except Exception:
        pass
    try:
        cf = PARSED_CACHE_DIR / f"{document_id}.raw_pages_slots.json"
        if cf.exists():
            cf.unlink()
    except Exception:
        pass
