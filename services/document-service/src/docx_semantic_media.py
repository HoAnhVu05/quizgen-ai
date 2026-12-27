# -*- coding: utf-8 -*-
"""DOCX footnotes, SmartArt, MathType count & embedded images helpers."""

from __future__ import annotations

import hashlib
import io
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from .docx_semantic_omml import _W_NS, _find_child, _get_val_attr, _local_tag
except ImportError:
    from docx_semantic_omml import _W_NS, _find_child, _get_val_attr, _local_tag


def extract_docx_footnotes_and_endnotes(
    file_bytes: bytes,
    decode_run_fn: Callable[[str, str], str],
    style_fonts: Optional[Dict[str, str]] = None,
    default_font: str = "",
) -> List[str]:
    """Trích xuất nội dung Chú thích cuối trang (footnotes.xml) và cuối tài liệu (endnotes.xml) kèm giải mã font/OMML."""
    notes: List[str] = []
    if not file_bytes or not file_bytes.startswith(b"PK\x03\x04"):
        return notes
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            names = set(zf.namelist())
            for xml_name, tag_name, prefix in (
                ("word/footnotes.xml", "footnote", "[Chú thích]"),
                ("word/endnotes.xml", "endnote", "[Chú thích cuối]"),
            ):
                if xml_name not in names:
                    continue
                try:
                    root = ET.fromstring(zf.read(xml_name))
                except Exception:
                    continue
                for note_el in root:
                    if _local_tag(note_el) != tag_name:
                        continue
                    ntype = _get_val_attr(note_el, "type")
                    nid = _get_val_attr(note_el, "id")
                    if ntype in ("separator", "continuationSeparator") or nid in ("-1", "0"):
                        continue
                    note_paras = []
                    for child in note_el:
                        if _local_tag(child) == "p":
                            _mn = f"{__package__}.docx_semantic_helper" if __package__ else "docx_semantic_helper"
                            pt = sys.modules[_mn]._extract_xml_p_element_with_omml(
                                child,
                                decode_run_fn=decode_run_fn,
                                style_fonts=style_fonts,
                                default_font=default_font,
                            )
                            if pt:
                                note_paras.append(pt)
                    joined = " ".join(note_paras).strip()
                    if joined:
                        label = f"{prefix} ({nid})" if nid else prefix
                        notes.append(f"{label} {joined}")
    except Exception:
        return notes
    return notes


def extract_docx_smartart_blocks(file_bytes: bytes) -> List[str]:
    """Trích xuất văn bản bên trong sơ đồ SmartArt (`word/diagrams/data*.xml`)."""
    blocks: List[str] = []
    if not file_bytes or not file_bytes.startswith(b"PK\x03\x04"):
        return blocks
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            diag_files = sorted(
                n for n in zf.namelist() if n.lower().startswith("word/diagrams/data") and n.lower().endswith(".xml")
            )
            for df in diag_files[:20]:
                try:
                    root = ET.fromstring(zf.read(df))
                except Exception:
                    continue
                node_texts: List[str] = []
                seen = set()
                for pt in root.iter():
                    if _local_tag(pt) != "pt":
                        continue
                    if _get_val_attr(pt, "type") in ("pres", "parTrans", "sibTrans"):
                        continue
                    t_el = _find_child(pt, "t")
                    if t_el is None:
                        continue
                    texts = [
                        (el.text or "").strip()
                        for el in t_el.iter()
                        if _local_tag(el) == "t" and (el.text or "").strip()
                    ]
                    joined = re.sub(r"\s+", " ", " ".join(texts)).strip()
                    if joined and joined not in seen:
                        seen.add(joined)
                        node_texts.append(joined)
                if node_texts:
                    blocks.append("[Sơ đồ SmartArt] " + " • ".join(node_texts))
    except Exception:
        return blocks
    return blocks


def count_docx_unsupported_mathtype(file_bytes: bytes) -> int:
    """
    Đếm công thức MathType cũ / OLE nhúng dạng `.wmf`/`.emf` không thể tự chuyển sang văn bản/LaTeX.
    Dùng để cảnh báo minh bạch cho người dùng biết vùng công thức đó bị bỏ qua.
    """
    if not file_bytes or not file_bytes.startswith(b"PK\x03\x04"):
        return 0
    ole_eq_count = 0
    wmf_emf_count = 0
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            for info in zf.infolist():
                low = (info.filename or "").lower()
                if low.startswith("word/media/") and (low.endswith(".wmf") or low.endswith(".emf")):
                    if info.file_size >= 400:
                        wmf_emf_count += 1
            if "word/document.xml" in zf.namelist():
                doc_xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
                ole_eq_count = len(re.findall(r'ProgID="Equation(?:\.[^"]*)?"', doc_xml, flags=re.IGNORECASE))
    except Exception:
        return 0
    if ole_eq_count > 0:
        return max(ole_eq_count, wmf_emf_count) if wmf_emf_count > 0 else ole_eq_count
    return wmf_emf_count


def extract_docx_embedded_images(
    doc: Any,
    extract_images_dir: Any,
    document_id: str,
    filter_fn: Callable[..., bool],
    all_text: str,
    max_images: int = 80,
) -> List[Dict[str, Any]]:
    """Tách ảnh minh họa thật trong word/media/ (bỏ icon nhỏ, lưu đĩa & tạo metadata ảnh cho RAG)."""
    if not extract_images_dir or doc is None:
        return []
    part = getattr(doc, "part", None)
    rel_parts = getattr(part, "related_parts", None)
    if not isinstance(rel_parts, dict):
        return []

    out_dir = Path(extract_images_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    seen_sha = set()
    captions = re.findall(
        r"(?:Hình|Sơ đồ|Biểu đồ|Đồ thị|Figure|Fig\.|Diagram|Chart)\s+[0-9A-Za-z\.\-]+[^\n\r]{0,90}",
        all_text or "",
        re.IGNORECASE,
    )

    for rel_part in rel_parts.values():
        if len(results) >= max_images:
            break
        ctype = str(getattr(rel_part, "content_type", "") or "").lower()
        if not ctype.startswith("image/"):
            continue
        ext = ctype.split("/", 1)[1].split(";")[0].strip()
        if ext in ("x-wmf", "x-emf", "wmf", "emf", "svg+xml"):
            continue
        if ext == "jpeg":
            ext = "jpg"
        blob = getattr(rel_part, "blob", None)
        if not blob or len(blob) < 1200:
            continue
        sha = hashlib.sha256(blob).hexdigest()[:16]
        if sha in seen_sha:
            continue

        w, h = 0, 0
        try:
            import io as _io
            from PIL import Image
            with Image.open(_io.BytesIO(blob)) as pil_im:
                w, h = pil_im.size
        except Exception:
            continue

        if filter_fn(img_bytes=blob, width=w, height=h, page_idx=1, total_pages=5, page_text=all_text):
            continue

        seen_sha.add(sha)
        img_idx = len(results) + 1
        fname = f"{document_id}_docx_img{img_idx}.{ext}"
        saved_path = out_dir / fname
        saved_path.write_bytes(blob)
        caption = (
            re.sub(r"\s+", " ", captions[img_idx - 1]).strip()[:120]
            if img_idx - 1 < len(captions)
            else f"Hình minh họa Word #{img_idx}"
        )
        results.append({
            "id": f"img-{document_id}-docx-{img_idx}",
            "url": f"/api/v1/documents/images/{fname}",
            "path": str(saved_path),
            "page": 1,
            "page_number": 1,
            "width": w,
            "height": h,
            "sha256": sha,
            "caption": caption,
        })

    return results
