# -*- coding: utf-8 -*-
"""DOCX media slot extraction, injection & cleanup helpers for bundle_builder."""

from __future__ import annotations

import hashlib, io, logging, posixpath, re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("document-service.bundle_builder")

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None  # type: ignore[assignment]

try:
    from .storage_helpers import STORAGE_DIR
except ImportError:
    from storage_helpers import STORAGE_DIR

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
                        raw_t = target.replace("\\", "/")
                        clean_t = raw_t.lstrip("/") if raw_t.startswith("/") else posixpath.normpath(posixpath.join("word", raw_t))
                        if not clean_t.startswith(".."):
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
                nl_pos = pg["text"].find("\n", match_pos + len(probe))
                insert_at = nl_pos if nl_pos >= 0 else len(pg["text"])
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
