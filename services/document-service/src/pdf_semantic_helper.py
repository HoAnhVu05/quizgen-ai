# -*- coding: utf-8 -*-
"""
PDF Semantic Helper (Phase 1 Pure CPU, 0 token + Selective Vision Triage):
- Trích xuất bảng cấu trúc (Table -> Markdown) từ PyMuPDF page.find_tables().
- Lọc trùng span nằm bên trong bảng để không nhân đôi chữ.
- Khoanh vùng & kết xuất sơ đồ/đồ thị vector (page.get_drawings()) thành PNG sắc nét.
- Khớp chú thích (Hình X / Sơ đồ Y / Biểu đồ Z) gần nhất theo tọa độ không gian (spatial bbox).
- Chấm điểm trang "khó" (toán phân số vỡ dòng / bảng không viền) để gọi Vision OCR chọn lọc nếu cần.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from .font_engine import UniversalFontEngine as _PdfTblFontEngine
except ImportError:
    try:
        from font_engine import UniversalFontEngine as _PdfTblFontEngine
    except ImportError:
        _PdfTblFontEngine = None  # type: ignore[assignment]

_CAPTION_LINE_RE = re.compile(
    r"^(?:Hình|Sơ\s*đồ|Biểu\s*đồ|Đồ\s*thị|Figure|Fig\.?|Diagram|Chart)\s+[0-9A-Za-z\.\-]+",
    re.IGNORECASE,
)


def is_bbox_inside_any(
    span_bbox: Tuple[float, float, float, float],
    excluded_bboxes: Sequence[Tuple[float, float, float, float]],
    margin: float = 2.0,
) -> bool:
    """Trả về True nếu tâm của span nằm trong bất kỳ vùng bbox loại trừ nào (ví dụ bảng Markdown)."""
    if not excluded_bboxes:
        return False
    cx = (span_bbox[0] + span_bbox[2]) / 2.0
    cy = (span_bbox[1] + span_bbox[3]) / 2.0
    for bx0, by0, bx1, by1 in excluded_bboxes:
        if (bx0 - margin) <= cx <= (bx1 + margin) and (by0 - margin) <= cy <= (by1 + margin):
            return True
    return False


def _format_table_rows_markdown(rows: List[List[Any]]) -> str:
    """Chuyển ma trận ô bảng thành Markdown Table sạch, bỏ hàng/cột rỗng hoàn toàn."""
    cleaned_matrix: List[List[str]] = []
    for row in rows or []:
        if not isinstance(row, (list, tuple)):
            continue
        cells: List[str] = []
        for cell in row:
            txt = "" if cell is None else str(cell)
            if _PdfTblFontEngine is not None and txt:
                txt = _PdfTblFontEngine.normalize_vietnamese_text(txt)
                txt = _PdfTblFontEngine.clean_symbol_font_chars(txt)
                txt = _PdfTblFontEngine.sanitize_control_chars(txt)
            txt = re.sub(r"\s+", " ", txt.replace("\r", " ").replace("\n", " ")).strip()
            txt = txt.replace("|", "&#124;")
            cells.append(txt)
        if any(c for c in cells):
            cleaned_matrix.append(cells)

    if len(cleaned_matrix) < 2:
        return ""

    max_cols = max(len(r) for r in cleaned_matrix)
    if max_cols < 2:
        return ""

    # Lọc bỏ các cột trống hoàn toàn trên mọi dòng
    non_empty_cols = [
        c_idx for c_idx in range(max_cols)
        if any(c_idx < len(r) and r[c_idx] for r in cleaned_matrix)
    ]
    if len(non_empty_cols) < 2:
        return ""

    norm_rows: List[List[str]] = []
    for r in cleaned_matrix:
        projected = [(r[c_idx] if c_idx < len(r) and r[c_idx] else "-") for c_idx in non_empty_cols]
        norm_rows.append(projected)

    md_lines = [
        "| " + " | ".join(norm_rows[0]) + " |",
        "| " + " | ".join(["---"] * len(non_empty_cols)) + " |",
    ]
    for data_row in norm_rows[1:]:
        md_lines.append("| " + " | ".join(data_row) + " |")
    return "\n".join(md_lines)


def extract_pdf_tables_with_bboxes(page: Any) -> List[Dict[str, Any]]:
    """
    Gọi page.find_tables() an toàn (hỗ trợ cả mock test không có find_tables).
    Trả về danh sách {"bbox": (x0,y0,x1,y1), "y_mid": float, "markdown": str}.
    """
    find_fn = getattr(page, "find_tables", None)
    if not callable(find_fn):
        return []
    # Bảng có viền kẻ trên PDF tối thiểu cần >= 4 nét vẽ vector; bỏ qua trang thuần văn bản giúp giảm ~90% RAM/CPU của PyMuPDF
    draw_fn = getattr(page, "get_drawings", None)
    if callable(draw_fn):
        try:
            drawings = draw_fn() or []
            if len(drawings) < 4 or len(drawings) > 1500:
                return []
        except Exception:
            pass
    try:
        finder = find_fn()
        raw_tables = getattr(finder, "tables", None) or []
    except Exception:
        return []

    results: List[Dict[str, Any]] = []
    for tbl in raw_tables:
        try:
            bbox = tuple(float(v) for v in (getattr(tbl, "bbox", None) or (0, 0, 0, 0)))
            if len(bbox) != 4:
                continue
            rows = tbl.extract()
            md = _format_table_rows_markdown(rows)
            if not md:
                continue
            results.append({
                "bbox": bbox,
                "y_mid": (bbox[1] + bbox[3]) / 2.0,
                "markdown": md,
            })
        except Exception:
            continue

    results.sort(key=lambda item: (item["y_mid"], item["bbox"][0]))
    return results


def match_nearest_caption_from_blocks(
    page_dict: Dict[str, Any],
    target_bbox: Optional[Tuple[float, float, float, float]],
    fallback_text: str,
    page_num: int,
    fallback_idx: int,
) -> str:
    """Tìm chú thích Hình/Sơ đồ/Biểu đồ gần bbox nhất trên trang, fallback về regex toàn trang."""
    candidates: List[Tuple[float, str]] = []
    if target_bbox and isinstance(page_dict, dict):
        tx0, ty0, tx1, ty1 = target_bbox
        t_cx = (tx0 + tx1) / 2.0
        for block in page_dict.get("blocks", []):
            if block.get("type", 0) != 0:
                continue
            b_lines = []
            for line in block.get("lines", []):
                l_txt = "".join((sp.get("text") or "") for sp in line.get("spans", []))
                l_txt = re.sub(r"\s+", " ", l_txt).strip()
                if l_txt:
                    b_lines.append(l_txt)
            if not b_lines:
                continue
            first_line = b_lines[0]
            if not _CAPTION_LINE_RE.match(first_line):
                continue
            bb = block.get("bbox") or (0.0, 0.0, 0.0, 0.0)
            bx0, by0, bx1, by1 = float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])
            b_cx = (bx0 + bx1) / 2.0

            # Ưu tiên chú thích ngay dưới hình hoặc ngay trên hình có giao nhau theo chiều ngang
            if by0 >= ty1 - 14.0:
                v_dist = max(0.0, by0 - ty1)
            elif by1 <= ty0 + 14.0:
                v_dist = max(0.0, ty0 - by1) + 25.0  # hơi ưu tiên chú thích nằm dưới
            else:
                v_dist = abs((by0 + by1) / 2.0 - (ty0 + ty1) / 2.0) + 60.0

            if v_dist <= 130.0:
                h_penalty = abs(b_cx - t_cx) * 0.25
                joined_cap = re.sub(r"\s+", " ", " ".join(b_lines[:2])).strip()[:120]
                candidates.append((v_dist + h_penalty, joined_cap))

    if candidates:
        candidates.sort(key=lambda c: c[0])
        return candidates[0][1]

    m = re.search(
        r"(?:Hình|Sơ đồ|Biểu đồ|Đồ thị|Figure|Fig\.|Diagram|Chart)\s+[0-9A-Za-z\.\-]+[^\n\r]{0,90}",
        fallback_text or "",
        re.IGNORECASE,
    )
    if m:
        return re.sub(r"\s+", " ", m.group(0)).strip()[:120]
    return f"Hình sơ đồ / minh họa trang {page_num} (#{fallback_idx})"


def _rect_iou(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    ix0 = max(a[0], b[0])
    iy0 = max(a[1], b[1])
    ix1 = min(a[2], b[2])
    iy1 = min(a[3], b[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    area_a = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / min(area_a, area_b)


def extract_pdf_vector_diagrams(
    page: Any,
    page_dict: Dict[str, Any],
    extract_images_dir: Any,
    document_id: str,
    page_idx: int,
    existing_img_bboxes: Sequence[Tuple[float, float, float, float]],
    excluded_table_bboxes: Sequence[Tuple[float, float, float, float]],
    clean_text: str,
    img_start_idx: int = 1,
    max_per_page: int = 2,
) -> List[Dict[str, Any]]:
    """
    Gom nhóm nét vẽ vector (đồ thị, sơ đồ khối, mạch điện) trên trang PDF thành ảnh PNG sắc nét (0 token).
    Bỏ qua khung viền trang, đường gạch chân, và vùng đã có ảnh raster hoặc bảng.
    """
    draw_fn = getattr(page, "get_drawings", None)
    pix_fn = getattr(page, "get_pixmap", None)
    if not callable(draw_fn) or not callable(pix_fn) or not extract_images_dir:
        return []

    try:
        rect = page.rect
        pw = float(rect.width or 595.0)
        ph = float(rect.height or 842.0)
        drawings = draw_fn() or []
    except Exception:
        return []

    if len(drawings) < 4 or len(drawings) > 1200:
        return []

    boxes: List[List[float]] = []  # [x0, y0, x1, y1, count]
    for d in drawings:
        r = d.get("rect")
        if r is None:
            continue
        x0, y0, x1, y1 = float(r.x0), float(r.y0), float(r.x1), float(r.y1)
        w = x1 - x0
        h = y1 - y0
        if w <= 1.5 and h <= 1.5:
            continue
        # Bỏ khung viền bao cả trang
        if w > pw * 0.88 and h > ph * 0.85:
            continue
        boxes.append([x0, y0, x1, y1, 1.0])

    if len(boxes) < 4 or len(boxes) > 400:
        return []

    # Gom cụm các nét vẽ gần nhau (pad 16pt, giới hạn 8 lượt chống O(N^3))
    pad = 16.0
    changed = True
    passes = 0
    while changed and len(boxes) > 1 and passes < 8:
        passes += 1
        changed = False
        merged: List[List[float]] = []
        used = [False] * len(boxes)
        for i in range(len(boxes)):
            if used[i]:
                continue
            cur = boxes[i][:]
            used[i] = True
            for j in range(i + 1, len(boxes)):
                if used[j]:
                    continue
                b = boxes[j]
                if not (
                    cur[2] + pad < b[0]
                    or b[2] + pad < cur[0]
                    or cur[3] + pad < b[1]
                    or b[3] + pad < cur[1]
                ):
                    cur[0] = min(cur[0], b[0])
                    cur[1] = min(cur[1], b[1])
                    cur[2] = max(cur[2], b[2])
                    cur[3] = max(cur[3], b[3])
                    cur[4] += b[4]
                    used[j] = True
                    changed = True
            merged.append(cur)
        boxes = merged

    candidates: List[Tuple[float, Tuple[float, float, float, float]]] = []
    for x0, y0, x1, y1, count in boxes:
        w = x1 - x0
        h = y1 - y0
        if count < 4 or w < 95.0 or h < 70.0:
            continue
        if w > pw * 0.90 and h > ph * 0.82:
            continue
        bbox = (x0, y0, x1, y1)
        if any(_rect_iou(bbox, ex) > 0.35 for ex in existing_img_bboxes):
            continue
        if any(_rect_iou(bbox, tb) > 0.35 for tb in excluded_table_bboxes):
            continue
        candidates.append((w * h, bbox))

    if not candidates:
        return []

    candidates.sort(key=lambda item: item[0], reverse=True)
    out_dir = Path(extract_images_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    saved_results: List[Dict[str, Any]] = []

    try:
        import fitz
    except Exception:
        return []

    for idx_in_page, (_area, bbox) in enumerate(candidates[:max_per_page]):
        try:
            clip = fitz.Rect(
                max(0.0, bbox[0] - 6.0),
                max(0.0, bbox[1] - 6.0),
                min(pw, bbox[2] + 6.0),
                min(ph, bbox[3] + 6.0),
            )
            pix = pix_fn(clip=clip, dpi=180, alpha=False)
            try:
                img_bytes = pix.tobytes("png")
                pix_w, pix_h = int(pix.width), int(pix.height)
            finally:
                pix = None
            if not img_bytes or len(img_bytes) < 1800:
                continue
            sha = hashlib.sha256(img_bytes).hexdigest()[:16]
            seq_num = img_start_idx + idx_in_page
            fname = f"{document_id}_p{page_idx + 1}_vec{seq_num}.png"
            target_file = out_dir / fname
            target_file.write_bytes(img_bytes)
            cap = match_nearest_caption_from_blocks(
                page_dict,
                bbox,
                clean_text,
                page_idx + 1,
                seq_num,
            )
            saved_results.append({
                "id": f"img-{document_id}-p{page_idx + 1}-vec{seq_num}",
                "url": f"/api/v1/documents/images/{fname}",
                "path": str(target_file),
                "page": page_idx + 1,
                "page_number": page_idx + 1,
                "width": pix_w,
                "height": pix_h,
                "sha256": sha,
                "caption": cap,
            })
        except Exception:
            continue

    return saved_results


def assess_page_selective_vision_need(
    clean_text: str,
    page_dict: Dict[str, Any],
    found_table_count: int = 0,
) -> bool:
    """
    Chấm điểm trang PDF "khó" cần gọi Selective Vision OCR fallback:
    1) Nhiều công thức toán bị xé dòng theo tọa độ (phân số/chỉ số trên-dưới rời rạc không có $...$).
    2) Nghi ngờ có bảng không kẻ viền (>= 5 dòng có >= 3 khoảng hở cột lớn nhưng find_tables() bỏ sót).
    """
    if not clean_text or len(clean_text.strip()) < 40:
        return False

    # 1. Phát hiện công thức vỡ dòng nhiều trên trang
    lines = [l.strip() for l in clean_text.split("\n") if l.strip()]
    short_math_lines = sum(
        1 for l in lines
        if 1 <= len(l) <= 6 and re.search(r"[=+\-*/^∑∫√≤≥≠≈∈∂α-ω]", l)
    )
    if short_math_lines >= 10 and "$" not in clean_text:
        return True

    # 2. Phát hiện bảng không viền bằng khoảng hở ngang giữa các span cùng hàng
    if found_table_count == 0 and isinstance(page_dict, dict):
        y_rows: Dict[int, List[Tuple[float, float]]] = {}
        for block in page_dict.get("blocks", []):
            if block.get("type", 0) != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if not (span.get("text") or "").strip():
                        continue
                    bb = span.get("bbox") or (0.0, 0.0, 0.0, 0.0)
                    yk = int(round(((float(bb[1]) + float(bb[3])) / 2.0) / 4.0))
                    y_rows.setdefault(yk, []).append((float(bb[0]), float(bb[2])))

        wide_gap_rows = 0
        for row_spans in y_rows.values():
            if len(row_spans) < 4:
                continue
            row_spans.sort(key=lambda s: s[0])
            gaps = sum(1 for i in range(1, len(row_spans)) if (row_spans[i][0] - row_spans[i - 1][1]) >= 34.0)
            if gaps >= 3:
                wide_gap_rows += 1
        if wide_gap_rows >= 5:
            return True

    return False
