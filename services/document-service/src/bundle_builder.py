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


try:
    from .bundle_builder_docx import (
        _CORRUPT_GLYPH_RE,
        _LEGACY_DIAG_TAG_RE,
        _SLOT_RE,
        _clean_figure_labels,
        _extract_docx_ordered_media_slots,
        _inject_docx_slots_into_pages,
        _is_micro_or_decorative,
        _local_tag,
        cleanup_worker_artifacts,
    )
except ImportError:
    from bundle_builder_docx import (
        _CORRUPT_GLYPH_RE,
        _LEGACY_DIAG_TAG_RE,
        _SLOT_RE,
        _clean_figure_labels,
        _extract_docx_ordered_media_slots,
        _inject_docx_slots_into_pages,
        _is_micro_or_decorative,
        _local_tag,
        cleanup_worker_artifacts,
    )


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
        for p_idx in range(len(raw_pages)):
            page_num = int(raw_pages[p_idx].get("page_number") or (p_idx + 1))
            if not (0 <= page_num - 1 < len(doc)):
                continue
            pg_obj = doc[page_num - 1]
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

            # page_num computed above from raw_pages[p_idx]["page_number"]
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
        worker_page_imgs: List[Dict[str, Any]] = []
        replaced_page_with_worker_figs = False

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
                    worker_page_imgs.append({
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
                    if is_full_replace or sid.startswith("pdf_p_"):
                        replaced_page_with_worker_figs = True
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

        # Khi Worker đã crop lại hình trên trang PDF, thay thế ảnh fast-pass cũ để tránh lặp đôi hình trên cùng trang
        combined_imgs = worker_page_imgs if replaced_page_with_worker_figs else (page_imgs + worker_page_imgs)
        seen_sha = set()
        dedup_imgs = []
        for im in combined_imgs:
            s_val = str(im.get("sha256") or im.get("id") or "")
            if s_val and s_val in seen_sha:
                continue
            if s_val:
                seen_sha.add(s_val)
            dedup_imgs.append(im)

        merged_item: Dict[str, Any] = {
            "page_number": page_num,
            "text": re.sub(r"\n{3,}", "\n\n", txt).strip(),
            "images": dedup_imgs,
        }
        if page_item.get("toc_bookmarks"):
            merged_item["toc_bookmarks"] = page_item["toc_bookmarks"]
        merged_pages.append(merged_item)

    return merged_pages

