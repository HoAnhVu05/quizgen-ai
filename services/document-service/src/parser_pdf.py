# -*- coding: utf-8 -*-
"""Full PDF document parsing pipeline mixin."""
from __future__ import annotations
import gc, hashlib, io, os, re
from typing import Any, Callable, Dict, List, Optional
try:
    from pypdf import PdfReader
    from pypdf.errors import FileNotDecryptedError, PdfReadError
except ImportError:
    PdfReader = None
    PdfReadError = Exception
    FileNotDecryptedError = Exception
try:
    from .font_engine import UniversalFontEngine
    from .ocr_helper import ocr_pdf_pages, ocr_scanned_pdf, repair_hard_pages_with_selective_vision
    from .pdf_semantic_helper import assess_page_selective_vision_need, extract_pdf_vector_diagrams, match_nearest_caption_from_blocks
    from .vietnamese_lexical_scorer import VietnameseLexicalScorer
except ImportError:
    from font_engine import UniversalFontEngine
    from ocr_helper import ocr_pdf_pages, ocr_scanned_pdf, repair_hard_pages_with_selective_vision
    from pdf_semantic_helper import assess_page_selective_vision_need, extract_pdf_vector_diagrams, match_nearest_caption_from_blocks
    from vietnamese_lexical_scorer import VietnameseLexicalScorer
from .parser_fonts_lines import DocumentProcessingCancelled

_PARSER_FACADE_MOD = None

def _parser_mod():
    if _PARSER_FACADE_MOD is not None:
        return _PARSER_FACADE_MOD
    from . import parser as _p
    return _p

def _dp():
    return _parser_mod().DocumentParser

class _ParserPdfMixin:
    @staticmethod
    def parse_pdf(
        file_bytes: bytes,
        extract_images_dir: Any = None,
        document_id: str = "doc",
        force_ai_vision: bool = False,
        progress_cb: Any = None,
        cancel_check: Optional[Callable[[], bool]] = None,
        scan_language: str = "auto",
        max_ocr_pages: Optional[int] = None,
        max_ocr_seconds: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """
        Bóc tách từng trang PDF, làm sạch và áp dụng bộ lọc Header/Footer lặp lại.
        Sử dụng bộ tăng tốc PyMuPDF (fitz C++) cho tốc độ 300+ trang/giây, tự động fallback sang pypdf.
        Đồng thời tự động trích xuất các hình vẽ/sơ đồ/đồ thị học thuật từ các trang tài liệu.
        Ném ngoại lệ ValueError nếu file hỏng, bị mã hóa hoặc không có text.
        """
        raw_pages_lines = []
        raw_pages_images: List[List[Dict[str, Any]]] = []
        toc_bookmarks: List[Dict[str, Any]] = []
        try:
            import fitz
            from pathlib import Path
            doc = None
            total_doc_pages = 0
            try:
                doc = fitz.open(stream=file_bytes, filetype="pdf")
                if doc.is_encrypted:
                    if not doc.authenticate(""):
                        raise ValueError("Tài liệu PDF được bảo vệ bằng mật khẩu. Vui lòng mở khóa trước khi tải lên.")

                # Đảm bảo thư mục lưu ảnh tồn tại nếu được chỉ định
                img_dir_path = None
                if extract_images_dir:
                    img_dir_path = Path(extract_images_dir)
                    img_dir_path.mkdir(parents=True, exist_ok=True)

                # [SCRUM-145] Trích xuất mục lục bookmarks (doc.get_toc()) từ tệp PDF
                try:
                    raw_toc = doc.get_toc(simple=True) or []
                    for item in raw_toc:
                        if len(item) >= 3 and item[1] and str(item[1]).strip():
                            clean_toc_title = _dp().convert_legacy_vietnamese_fonts(_dp()._clean_text(str(item[1]).strip()))
                            if clean_toc_title:
                                toc_bookmarks.append({
                                    "level": int(item[0]),
                                    "title": clean_toc_title,
                                    "page": int(item[2])
                                })
                except Exception:
                    pass

                corrupted_page_indices: List[int] = []
                selective_vision_indices: List[int] = []
                page_fonts_list: List[set] = []
                xref_skip_cache: Dict[int, bool] = {}
                hash_pages: Dict[str, set] = {}
                total_doc_pages = max(1, len(doc))
                progress_step = max(1, min(15, total_doc_pages // 10))
                total_extracted_imgs = 0
                max_doc_images = int(os.getenv("MAX_EXTRACTED_IMAGES_PER_DOC", "120"))

                for page_idx, page in enumerate(doc):
                    if cancel_check and cancel_check():
                        raise DocumentProcessingCancelled("Đã dừng xử lý theo yêu cầu quản trị viên")

                    p_fonts: set = set()
                    page_sem: Dict[str, Any] = {}
                    clean_text, span_needs_ocr = _dp()._extract_pdf_page_span_aware(
                        page, font_collector=p_fonts, semantic_out=page_sem
                    )
                    page_fonts_list.append(p_fonts)
                    lines = [l.strip() for l in clean_text.split("\n") if l.strip()]
                    raw_pages_lines.append(lines)
                    if span_needs_ocr:
                        corrupted_page_indices.append(page_idx)
                    elif page_sem.get("selective_vision_needed"):
                        selective_vision_indices.append(page_idx)

                    if progress_cb and (page_idx % progress_step == 0 or page_idx == total_doc_pages - 1):
                        try:
                            pct = 25 + int(((page_idx + 1) / total_doc_pages) * 14)
                            progress_cb(pct, f"parsing_page_{page_idx + 1}_{total_doc_pages}")
                        except Exception:
                            pass

                    # Trích xuất hình ảnh/sơ đồ raster + vector từ trang (cache xref lặp lại & giới hạn tổng ảnh mỗi giáo trình)
                    page_imgs = []
                    page_raster_bboxes: List[tuple] = []
                    if total_extracted_imgs < max_doc_images:
                        try:
                            image_list = page.get_images(full=True)
                            img_count = 0
                            get_rects_fn = getattr(page, "get_image_rects", None)
                            for _img_idx, img_info in enumerate(image_list):
                                if img_count >= 5 or total_extracted_imgs >= max_doc_images:
                                    break
                                xref = img_info[0]
                                if xref_skip_cache.get(xref) is True:
                                    continue
                                img_bbox = None
                                if callable(get_rects_fn):
                                    try:
                                        rects = get_rects_fn(xref) or []
                                        if rects:
                                            r0 = rects[0]
                                            img_bbox = (float(r0.x0), float(r0.y0), float(r0.x1), float(r0.y1))
                                            page_raster_bboxes.append(img_bbox)
                                    except Exception:
                                        img_bbox = None
                                base_image = doc.extract_image(xref)
                                w = base_image.get("width", 0)
                                h = base_image.get("height", 0)
                                img_bytes = base_image.get("image")
                                ext = base_image.get("ext", "png")

                                # Lọc bỏ icon, bullet nhỏ, dải màu trang trí, mã vạch ISBN/EAN và logo trang bìa
                                is_non_diag = _dp()._is_non_diagram_image(
                                    img_bytes=img_bytes,
                                    width=w,
                                    height=h,
                                    page_idx=page_idx,
                                    total_pages=len(doc),
                                    page_text=clean_text,
                                )
                                if is_non_diag:
                                    xref_skip_cache[xref] = True
                                else:
                                    import hashlib as _hashlib
                                    img_sha = _hashlib.sha256(img_bytes).hexdigest()[:16] if img_bytes else f"xref-{xref}"
                                    hash_pages.setdefault(img_sha, set()).add(page_idx + 1)
                                    # Bỏ qua ảnh trang bìa (trang 1 của tài liệu >= 4 trang) nếu không có chú thích hình/sơ đồ rõ ràng
                                    extracted_cap = match_nearest_caption_from_blocks(
                                        page_sem.get("page_dict", {}),
                                        img_bbox,
                                        clean_text,
                                        page_idx + 1,
                                        img_count + 1,
                                    )
                                    is_cover_unlabelled = (
                                        page_idx == 0
                                        and len(doc) > 3
                                        and extracted_cap.startswith("Hình sơ đồ / minh họa trang 1")
                                    )
                                    if is_cover_unlabelled:
                                        continue
                                    img_count += 1
                                    total_extracted_imgs += 1
                                    filename = f"{document_id}_p{page_idx+1}_img{img_count}.{ext}"
                                    saved_path = None
                                    if img_dir_path:
                                        target_file = img_dir_path / filename
                                        target_file.write_bytes(img_bytes)
                                        saved_path = str(target_file)

                                    pos_ratio = 0.0
                                    if img_bbox and getattr(page, "rect", None) and float(page.rect.height or 0) > 0:
                                        pos_ratio = round(max(0.0, min(1.0, float(img_bbox[1]) / float(page.rect.height))), 3)
                                    page_imgs.append({
                                        "id": f"img-{document_id}-p{page_idx+1}-{img_count}",
                                        "url": f"/api/v1/documents/images/{filename}",
                                        "path": saved_path,
                                        "page": page_idx + 1,
                                        "page_number": page_idx + 1,
                                        "page_pos_ratio": pos_ratio,
                                        "width": w,
                                        "height": h,
                                        "sha256": img_sha,
                                        "caption": extracted_cap,
                                    })
                        except Exception:
                            pass
                        # Kết xuất sơ đồ/đồ thị vector (không trùng ảnh raster & không trùng bảng)
                        if img_dir_path is not None and total_extracted_imgs < max_doc_images:
                            try:
                                vec_imgs = extract_pdf_vector_diagrams(
                                    page=page,
                                    page_dict=page_sem.get("page_dict", {}),
                                    extract_images_dir=img_dir_path,
                                    document_id=document_id,
                                    page_idx=page_idx,
                                    existing_img_bboxes=page_raster_bboxes,
                                    excluded_table_bboxes=page_sem.get("table_bboxes", []),
                                    clean_text=clean_text,
                                    img_start_idx=len(page_imgs) + 1,
                                    max_per_page=min(2, max_doc_images - total_extracted_imgs),
                                )
                                if vec_imgs:
                                    page_imgs.extend(vec_imgs)
                                    total_extracted_imgs += len(vec_imgs)
                            except Exception:
                                pass
                    raw_pages_images.append(page_imgs)
                    page_sem.clear()
                    if (page_idx + 1) % 30 == 0:
                        try:
                            fitz.TOOLS.store_shrink(100)
                        except Exception:
                            pass

                # Loại bỏ triệt để ảnh/logo lặp lại trên >= 2 trang khác nhau (kể cả khi khác xref)
                repeated_hashes = {h for h, pg_set in hash_pages.items() if len(pg_set) >= 2}
                if repeated_hashes:
                    for p_list in raw_pages_images:
                        p_list[:] = [im for im in p_list if im.get("sha256") not in repeated_hashes]

                # [SCRUM-145] Scanned PDF OCR Fallback: PyMuPDF Tesseract (0 token) -> Gemini Vision OCR (chỉ khi bật)
                total_raw_chars = sum(sum(len(l) for l in lines) for lines in raw_pages_lines)
                if total_raw_chars < 50 and len(doc) > 0:
                    ocr_pages_lines = _parser_mod().ocr_scanned_pdf(
                        doc,
                        _dp()._clean_ocr_text,
                        force_ai_vision=force_ai_vision,
                        progress_cb=progress_cb,
                        cancel_check=cancel_check,
                        max_seconds=max_ocr_seconds,
                        max_ocr_pages=max_ocr_pages,
                        scan_language=scan_language,
                    )
                    if cancel_check and cancel_check():
                        raise DocumentProcessingCancelled("Đã dừng xử lý theo yêu cầu quản trị viên")
                    if sum(sum(len(l) for l in lines) for lines in ocr_pages_lines) > 50:
                        raw_pages_lines = ocr_pages_lines
                elif corrupted_page_indices and len(doc) > 0:
                    # Lan truyền cờ hỏng CMap theo font (chỉ lan khi font thực sự hỏng >= 35% số trang dùng font đó)
                    corrupted_set = set(corrupted_page_indices)
                    if len(corrupted_set) >= 3:
                        font_fail_counts: Dict[str, int] = {}
                        font_total_counts: Dict[str, int] = {}
                        for p_fset in page_fonts_list:
                            for fname in p_fset:
                                font_total_counts[fname] = font_total_counts.get(fname, 0) + 1
                        for c_idx in corrupted_set:
                            for fname in (page_fonts_list[c_idx] if c_idx < len(page_fonts_list) else ()):
                                font_fail_counts[fname] = font_fail_counts.get(fname, 0) + 1
                        poisoned_fonts = {
                            fn for fn, cnt in font_fail_counts.items()
                            if cnt >= 3 and (cnt / max(1, font_total_counts.get(fn, cnt))) >= 0.35
                        }
                        def _is_already_clean_page(page_lines: List[str]) -> bool:
                            txt_chk = "\n".join(page_lines or []).strip()
                            if len(txt_chk) < 30:
                                return False
                            if re.search(r"[\u0080-\u009f\ue000-\uefff\uf100-\uf8df\ufffd\u25a0\u25a1\u25ac\u25ad\u25ae\u25af¬¸¶¹»¼½¾ÆÇÐÑØÞß\u01a2\u01a3]", txt_chk):
                                return False
                            ev_chk = VietnameseLexicalScorer.assess_text(txt_chk)
                            return int(ev_chk.get("broken_tokens", 0) or 0) == 0 and not ev_chk.get("needs_ocr")

                        if poisoned_fonts:
                            for p_idx_scan, p_fset in enumerate(page_fonts_list):
                                if (p_fset & poisoned_fonts) and not _is_already_clean_page(raw_pages_lines[p_idx_scan]):
                                    corrupted_set.add(p_idx_scan)
                        if len(corrupted_set) >= max(5, int(total_doc_pages * 0.08)):
                            for head_idx in range(min(15, total_doc_pages)):
                                if raw_pages_lines[head_idx] and not _is_already_clean_page(raw_pages_lines[head_idx]):
                                    corrupted_set.add(head_idx)
                    corrupted_page_indices = sorted(corrupted_set)

                    # Tầng 3: Tự động phục hồi riêng các trang PDF có text nhưng bị lệch bảng ToUnicode CMap / Type3 (như Giải tích 1)
                    repaired_map = _parser_mod().ocr_pdf_pages(
                        doc,
                        _dp()._clean_ocr_text,
                        corrupted_page_indices,
                        force_ai_vision=force_ai_vision,
                        progress_cb=progress_cb,
                        cancel_check=cancel_check,
                        max_seconds=max_ocr_seconds,
                        max_ocr_pages=max_ocr_pages,
                        scan_language=scan_language,
                    )
                    if cancel_check and cancel_check():
                        raise DocumentProcessingCancelled("Đã dừng xử lý theo yêu cầu quản trị viên")
                    for p_idx, new_lines in repaired_map.items():
                        candidate_txt = "\n".join(new_lines)
                        old_txt = "\n".join(raw_pages_lines[p_idx])
                        old_eval = VietnameseLexicalScorer.assess_text(old_txt)
                        old_ratio = float(old_eval.get("corrupted_ratio", 1.0) or 0.0)
                        old_broken = int(old_eval.get("broken_tokens", 0) or 0)
                        new_eval = VietnameseLexicalScorer.assess_text(candidate_txt)
                        new_ratio = float(new_eval.get("corrupted_ratio", 1.0) or 0.0)
                        new_broken = int(new_eval.get("broken_tokens", 0) or 0)
                        has_old_mojibake = bool(
                            re.search(r"[\u0080-\u009f\ue000-\uefff\uf100-\uf8df\ufffd\u25a0\u25a1\u25ac\u25ad\u25ae\u25af¬¸¶¹»¼½¾ÆÇÐÑØÞß\u01a2\u01a3]", old_txt)
                            or re.search(r"[a-zà-ỹ][ƯƠ]|(?:khi\s+ển|thi\s+ết|tuy\s+ến)", old_txt, re.IGNORECASE)
                        )
                        old_is_clean = (
                            len(old_txt.strip()) >= 30
                            and old_broken == 0
                            and not old_eval.get("needs_ocr")
                            and not has_old_mojibake
                        )
                        if old_is_clean:
                            continue
                        if new_lines and (
                            (new_ratio < old_ratio and new_broken <= old_broken)
                            or (new_broken < old_broken and new_ratio <= old_ratio + 0.02)
                            or (bool(old_eval.get("needs_ocr")) and not new_eval.get("needs_ocr") and new_broken <= max(old_broken, 1))
                            or (
                                has_old_mojibake
                                and not re.search(r"[\ue000-\uefff\uf100-\uf8df\ufffd\u25a0\u25a1\u25ac\u25ad\u25ae\u25af]", candidate_txt)
                                and new_broken <= max(old_broken, 1)
                            )
                            or (len(old_txt.strip()) < 30 and len(candidate_txt.strip()) >= 30 and not new_eval.get("needs_ocr"))
                        ):
                            raw_pages_lines[p_idx] = new_lines

                # Selective Vision OCR (chỉ khi ENABLE_SELECTIVE_VISION_OCR=true hoặc force_ai_vision=True):
                # nâng cấp riêng các trang toán vỡ dòng / bảng không viền mà Tầng 1 chưa đóng khung đủ đẹp
                hard_pages = [idx for idx in selective_vision_indices if idx not in set(corrupted_page_indices)]
                if hard_pages and len(doc) > 0:
                    vision_map = _parser_mod().repair_hard_pages_with_selective_vision(
                        doc,
                        _dp()._clean_ocr_text,
                        hard_pages,
                        force_ai_vision=force_ai_vision,
                    )
                    for p_idx, v_lines in vision_map.items():
                        v_txt = "\n".join(v_lines)
                        v_eval = VietnameseLexicalScorer.assess_text(v_txt)
                        if v_lines and len(v_txt.strip()) >= 60 and not v_eval.get("needs_ocr"):
                            raw_pages_lines[p_idx] = v_lines

                # Nếu bookmark TOC cũng bị lệch CMap nặng -> bỏ TOC hỏng để chunker đọc tiêu đề từ văn bản sạch sau OCR
                if toc_bookmarks:
                    toc_joined = " ".join(b.get("title", "") for b in toc_bookmarks)
                    if VietnameseLexicalScorer.assess_text(toc_joined).get("needs_ocr"):
                        toc_bookmarks = []
            finally:
                if doc is not None:
                    try:
                        doc.close()
                    except Exception:
                        pass
                try:
                    fitz.TOOLS.store_shrink(100)
                except Exception:
                    pass
                gc.collect()
        except ImportError:
            if PdfReader is None:
                raise ValueError("Thiếu thư viện đọc PDF (PyMuPDF/pypdf) trên máy chủ.")
            try:
                reader = PdfReader(io.BytesIO(file_bytes))
            except PdfReadError as e:
                raise ValueError(f"Tệp PDF bị hỏng hoặc cấu trúc không hợp lệ: {str(e)}")
            except Exception as e:
                raise ValueError(f"Không thể đọc tệp PDF: {str(e)}")

            if reader.is_encrypted:
                try:
                    decrypted = reader.decrypt("")
                    if not decrypted:
                        raise ValueError("Tài liệu PDF được bảo vệ bằng mật khẩu. Vui lòng mở khóa trước khi tải lên.")
                except FileNotDecryptedError:
                    raise ValueError("Tài liệu PDF được bảo vệ bằng mật khẩu. Vui lòng mở khóa trước khi tải lên.")

            for page in reader.pages:
                try:
                    raw_text = page.extract_text() or ""
                except Exception:
                    raw_text = ""
                clean_text = _dp()._clean_text(raw_text)
                lines = [l.strip() for l in clean_text.split("\n") if l.strip()]
                raw_pages_lines.append(lines)
                raw_pages_images.append([])

        # Áp dụng bộ lọc Header/Footer đa trang
        filtered_page_texts = _dp()._filter_running_headers_footers(raw_pages_lines)

        pages_content = []
        total_extracted_chars = 0

        for idx, text in enumerate(filtered_page_texts):
            clean_page_text = UniversalFontEngine.clean_symbol_font_chars(
                UniversalFontEngine.sanitize_control_chars(text)
            ).strip()
            total_extracted_chars += len(clean_page_text)
            page_imgs = raw_pages_images[idx] if idx < len(raw_pages_images) else []
            item: Dict[str, Any] = {
                "page_number": idx + 1,
                "text": clean_page_text,
                "images": page_imgs
            }
            if idx == 0 and toc_bookmarks:
                item["toc_bookmarks"] = [
                    {**b, "title": UniversalFontEngine.sanitize_control_chars(str(b.get("title") or ""))}
                    for b in toc_bookmarks
                ]
            pages_content.append(item)

        if total_extracted_chars == 0:
            raise ValueError(
                "Tài liệu PDF là dạng ảnh quét (scanned PDF) chưa qua nhận dạng quang học (OCR) "
                "hoặc không chứa văn bản có thể trích xuất. Vui lòng sử dụng tệp PDF có văn bản hoặc tệp Word (.docx)."
            )

        return pages_content
