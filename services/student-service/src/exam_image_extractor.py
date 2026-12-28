"""Trích xuất, render trang PDF và tự cắt ảnh/sơ đồ cho đề thi tải lên trong Kênh học tập."""

from __future__ import annotations

import io
import os
import re
import uuid
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    from defusedxml import ElementTree as ET
except ImportError:
    import xml.etree.ElementTree as ET  # nosec B405

_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_SAFE_DRAFT_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


def get_media_root() -> Path:
    env_dir = (os.getenv("ASSIGNMENT_MEDIA_DIR") or "").strip()
    if env_dir:
        return Path(env_dir)
    app_data = Path("/app/data")
    if app_data.exists():
        return app_data / "assignment_media"
    return Path(__file__).resolve().parents[1] / "data" / "assignment_media"


def resolve_media_path(draft_id: str, filename: str) -> Path:
    clean_draft = str(draft_id or "").strip()
    clean_file = str(filename or "").strip()
    if not _SAFE_DRAFT_RE.match(clean_draft) or not _SAFE_SEGMENT_RE.match(clean_file) or ".." in clean_file:
        raise ValueError("Đường dẫn tệp ảnh không hợp lệ.")
    base_dir = (get_media_root() / clean_draft).resolve()
    target = (base_dir / clean_file).resolve()
    if target.parent != base_dir or not target.is_file():
        raise FileNotFoundError("Không tìm thấy tệp ảnh.")
    return target


def save_draft_image(draft_id: str, label_hint: str, img_bytes: bytes) -> Optional[str]:
    """Xác thực, tối ưu kích thước và lưu ảnh vào /app/data/assignment_media/<draft_id>/."""
    if not img_bytes or not _SAFE_DRAFT_RE.match(str(draft_id or "").strip()):
        return None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(img_bytes)) as im:
            im.load()
            if im.width < 12 or im.height < 12:
                return None
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
            if im.width > 1400:
                new_h = max(12, int(im.height * (1400.0 / im.width)))
                im = im.resize((1400, new_h), Image.Resampling.LANCZOS)
            out_buf = io.BytesIO()
            im.save(out_buf, format="WEBP", quality=88, method=4)
            webp_bytes = out_buf.getvalue()
    except Exception:
        return None

    safe_prefix = re.sub(r"[^A-Za-z0-9_-]+", "_", label_hint or "img").strip("_")[:24] or "img"
    fname = f"{safe_prefix}_{uuid.uuid4().hex[:6]}.webp"
    dest_dir = get_media_root() / draft_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    (dest_dir / fname).write_bytes(webp_bytes)
    return f"/api/v1/student/assignments/media/{draft_id}/{fname}"


def crop_normalized_box(
    page_bytes: bytes,
    box_2d: List[float],
    pad_pct: float = 0.02,
) -> Optional[bytes]:
    """Cắt ảnh theo tọa độ chuẩn hóa [ymin, xmin, ymax, xmax] trên thang 0..1000."""
    if not page_bytes or not isinstance(box_2d, (list, tuple)) or len(box_2d) != 4:
        return None
    try:
        ymin, xmin, ymax, xmax = [float(v) for v in box_2d]
    except (TypeError, ValueError):
        return None

    ymin = max(0.0, min(1000.0, ymin))
    xmin = max(0.0, min(1000.0, xmin))
    ymax = max(0.0, min(1000.0, ymax))
    xmax = max(0.0, min(1000.0, xmax))
    if xmax <= xmin + 10.0 or ymax <= ymin + 10.0:
        return None

    try:
        from PIL import Image

        with Image.open(io.BytesIO(page_bytes)) as im:
            im.load()
            w, h = im.size
            if w < 40 or h < 40:
                return None
            pad_x = pad_pct * 1000.0
            pad_y = pad_pct * 1000.0
            left = int(max(0.0, (xmin - pad_x) / 1000.0 * w))
            top = int(max(0.0, (ymin - pad_y) / 1000.0 * h))
            right = int(min(float(w), (xmax + pad_x) / 1000.0 * w))
            bottom = int(min(float(h), (ymax + pad_y) / 1000.0 * h))
            if right - left < 24 or bottom - top < 24:
                return None
            cropped = im.crop((left, top, right, bottom))
            buf = io.BytesIO()
            cropped.save(buf, format="PNG")
            return buf.getvalue()
    except Exception:
        return None


def render_pdf_pages(raw_bytes: bytes, max_pages: int = 12, dpi: int = 160) -> List[bytes]:
    """Render từng trang PDF thành ảnh PNG để AI nhận diện cả hình bitmap lẫn sơ đồ vector."""
    if not raw_bytes:
        return []
    try:
        import pymupdf

        pages: List[bytes] = []
        with pymupdf.open(stream=raw_bytes, filetype="pdf") as doc:
            limit = min(len(doc), max_pages)
            zoom = dpi / 72.0
            mat = pymupdf.Matrix(zoom, zoom)
            for idx in range(limit):
                pix = doc[idx].get_pixmap(matrix=mat, alpha=False)
                pages.append(pix.tobytes("png"))
        return pages
    except Exception:
        return []


def _parse_docx_rels(zf: zipfile.ZipFile) -> Dict[str, bytes]:
    """Đọc word/_rels/document.xml.rels để ánh xạ rId -> bytes ảnh trong word/media/*."""
    rels_map: Dict[str, bytes] = {}
    rels_path = "word/_rels/document.xml.rels"
    if rels_path not in zf.namelist():
        return rels_map
    rels_bytes = zf.read(rels_path)
    if b"<!doctype" in rels_bytes.lower() or b"<!entity" in rels_bytes.lower():
        return rels_map
    root = ET.fromstring(rels_bytes)
    for rel in root:
        rid = rel.attrib.get("Id") or ""
        target = (rel.attrib.get("Target") or "").lstrip("/")
        if not rid or not target:
            continue
        zip_target = target if target.startswith("word/") else f"word/{target}"
        if zip_target in zf.namelist() and "/media/" in zip_target:
            rels_map[rid] = zf.read(zip_target)
    return rels_map


def _omml_to_latex(node: Any, m_ns: str) -> str:
    """Chuyển đổi nhanh cấu trúc công thức Word OMML (<m:oMath>) sang LaTeX."""
    tag = node.tag
    if tag == f"{m_ns}t":
        return node.text or ""
    if tag == f"{m_ns}f":
        num = node.find(f"{m_ns}num")
        den = node.find(f"{m_ns}den")
        n_txt = _omml_to_latex(num, m_ns) if num is not None else ""
        d_txt = _omml_to_latex(den, m_ns) if den is not None else ""
        return f"\\frac{{{n_txt}}}{{{d_txt}}}"
    if tag == f"{m_ns}sSup":
        e = node.find(f"{m_ns}e")
        sup = node.find(f"{m_ns}sup")
        return f"{_omml_to_latex(e, m_ns) if e is not None else ''}^{{{_omml_to_latex(sup, m_ns) if sup is not None else ''}}}"
    if tag == f"{m_ns}sSub":
        e = node.find(f"{m_ns}e")
        sub = node.find(f"{m_ns}sub")
        return f"{_omml_to_latex(e, m_ns) if e is not None else ''}_{{{_omml_to_latex(sub, m_ns) if sub is not None else ''}}}"
    if tag == f"{m_ns}rad":
        e = node.find(f"{m_ns}e")
        return f"\\sqrt{{{_omml_to_latex(e, m_ns) if e is not None else ''}}}"
    return "".join(_omml_to_latex(ch, m_ns) for ch in node)


def extract_docx_text_and_images(raw_bytes: bytes) -> Tuple[str, Dict[str, bytes]]:
    """Trích xuất văn bản, đánh dấu và ảnh gốc theo đúng thứ tự xuất hiện trong .docx."""
    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    m_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
    r_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    a_ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    v_ns = "{urn:schemas-microsoft-com:vml}"

    lines: List[str] = []
    images_by_ref: Dict[str, bytes] = {}
    rid_to_ref: Dict[str, str] = {}
    img_counter = 0

    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        if "word/document.xml" not in zf.namelist():
            raise ValueError("Tệp .docx không hợp lệ (thiếu word/document.xml).")
        xml_bytes = zf.read("word/document.xml")
        xml_lower = xml_bytes.lower()
        if b"<!doctype" in xml_lower or b"<!entity" in xml_lower:
            raise ValueError("Tệp .docx chứa khai báo XML không an toàn.")

        rels_map = _parse_docx_rels(zf)
        root = ET.fromstring(xml_bytes)
        body = root.find(f"{w_ns}body")
        if body is None:
            return "", {}

        def _collect_element_images(node: Any) -> List[str]:
            nonlocal img_counter
            refs: List[str] = []
            for blip in node.findall(f".//{a_ns}blip"):
                rid = blip.attrib.get(f"{r_ns}embed") or ""
                if rid in rels_map:
                    if rid not in rid_to_ref:
                        img_counter += 1
                        ref_key = f"img_{img_counter}"
                        rid_to_ref[rid] = ref_key
                        images_by_ref[ref_key] = rels_map[rid]
                    refs.append(f"[IMAGE_REF: {rid_to_ref[rid]}]")
            for imdata in node.findall(f".//{v_ns}imagedata"):
                rid = imdata.attrib.get(f"{r_ns}id") or ""
                if rid in rels_map:
                    if rid not in rid_to_ref:
                        img_counter += 1
                        ref_key = f"img_{img_counter}"
                        rid_to_ref[rid] = ref_key
                        images_by_ref[ref_key] = rels_map[rid]
                    refs.append(f"[IMAGE_REF: {rid_to_ref[rid]}]")
            return refs

        for child in body:
            if child.tag == f"{w_ns}p":
                p_parts: List[str] = []
                for run in child.findall(f".//{w_ns}r"):
                    rpr = run.find(f"{w_ns}rPr")
                    is_marked = False
                    if rpr is not None:
                        u_el = rpr.find(f"{w_ns}u")
                        color_el = rpr.find(f"{w_ns}color")
                        hl_el = rpr.find(f"{w_ns}highlight")
                        if u_el is not None and u_el.attrib.get(f"{w_ns}val", "single") != "none":
                            is_marked = True
                        if hl_el is not None:
                            is_marked = True
                        if color_el is not None:
                            val = (color_el.attrib.get(f"{w_ns}val") or "").upper()
                            if val and val not in ("000000", "AUTO"):
                                is_marked = True
                    t_txt = "".join(t.text or "" for t in run.findall(f".//{w_ns}t"))
                    if t_txt:
                        p_parts.append(f"[ĐÁNH DẤU: {t_txt}]" if is_marked else t_txt)
                math_parts = [
                    f"${_omml_to_latex(om, m_ns).strip()}$"
                    for om in child.findall(f".//{m_ns}oMath")
                    if _omml_to_latex(om, m_ns).strip()
                ]
                if math_parts:
                    p_parts.append(" " + " ".join(math_parts) + " ")
                img_refs = _collect_element_images(child)
                line = ("".join(p_parts).strip() + (" " + " ".join(img_refs) if img_refs else "")).strip()
                if line:
                    lines.append(line)
            elif child.tag == f"{w_ns}tbl":
                for row in child.findall(f".//{w_ns}tr"):
                    cells: List[str] = []
                    for tc in row.findall(f".//{w_ns}tc"):
                        txt = "".join(t.text or "" for t in tc.findall(f".//{w_ns}t")).strip()
                        tc_math = " ".join(
                            f"${_omml_to_latex(om, m_ns).strip()}$"
                            for om in tc.findall(f".//{m_ns}oMath")
                            if _omml_to_latex(om, m_ns).strip()
                        )
                        if tc_math:
                            txt = f"{txt} {tc_math}".strip()
                        img_refs = _collect_element_images(tc)
                        cell_txt = (txt + (" " + " ".join(img_refs) if img_refs else "")).strip()
                        if cell_txt:
                            cells.append(cell_txt)
                    if cells:
                        lines.append(" | ".join(cells))

    return "\n".join(lines), images_by_ref
