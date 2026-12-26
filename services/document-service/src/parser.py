import gc
import hashlib
import io
import os
import re
import unicodedata
from typing import List, Dict, Any, Optional, Callable

try:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError, FileNotDecryptedError
except ImportError:  # CI / môi trường nhẹ không cài pypdf khi test unit
    PdfReader = None  # type: ignore[assignment]
    PdfReadError = Exception  # type: ignore[assignment,misc]
    FileNotDecryptedError = Exception  # type: ignore[assignment,misc]

try:
    import docx
except ImportError:
    docx = None  # type: ignore[assignment]

try:
    from .font_engine import UniversalFontEngine
    from .ocr_helper import ocr_scanned_pdf, ocr_pdf_pages, repair_hard_pages_with_selective_vision
    from .vietnamese_lexical_scorer import VietnameseLexicalScorer
    from .docx_semantic_helper import (
        count_docx_unsupported_mathtype,
        extract_docx_embedded_images,
        extract_docx_footnotes_and_endnotes,
        extract_docx_paragraph_with_omml,
        extract_docx_smartart_blocks,
        extract_docx_style_font_map,
    )
    from .pdf_semantic_helper import (
        assess_page_selective_vision_need,
        extract_pdf_tables_with_bboxes,
        extract_pdf_vector_diagrams,
        is_bbox_inside_any,
        match_nearest_caption_from_blocks,
    )
except ImportError:
    from font_engine import UniversalFontEngine
    from ocr_helper import ocr_scanned_pdf, ocr_pdf_pages, repair_hard_pages_with_selective_vision
    from vietnamese_lexical_scorer import VietnameseLexicalScorer
    from docx_semantic_helper import (
        count_docx_unsupported_mathtype,
        extract_docx_embedded_images,
        extract_docx_footnotes_and_endnotes,
        extract_docx_paragraph_with_omml,
        extract_docx_smartart_blocks,
        extract_docx_style_font_map,
    )
    from pdf_semantic_helper import (
        assess_page_selective_vision_need,
        extract_pdf_tables_with_bboxes,
        extract_pdf_vector_diagrams,
        is_bbox_inside_any,
        match_nearest_caption_from_blocks,
    )


class DocumentProcessingCancelled(Exception):
    """Ném ra khi tác vụ xử lý hoặc tái bóc tách tài liệu bị dừng theo yêu cầu quản trị viên."""
    pass


class DocumentParser:
    """
    Bộ bóc tách tài liệu học thuật đa định dạng nâng cao:
    - PDF: Duyệt từng trang vật lý, làm sạch text, lọc bỏ header/footer lặp lại, xử lý file mã hóa/hỏng.
    - DOCX: Trích xuất đoạn văn (paragraphs) và bảng biểu (tables) theo chuẩn Markdown bảng (| col1 | col2 |).
    - Bộ lọc Header/Footer: Tự động loại bỏ số trang và tiêu đề chạy lặp lại trên nhiều trang.
    """

    PAGE_NUMBER_REGEX = re.compile(
        r"^(?:Trang|Page|trang|page)\s*\d+(?:\s*(?:/|of|-)\s*\d+)?$|"
        r"^\s*\d+\s*(?:/|of|-)\s*\d+\s*$|"
        r"^\s*[-–—]?\s*\d+\s*[-–—]?\s*$",
        re.IGNORECASE
    )

    VNI_WINDOWS_MAP = [
        # Chữ hoa 2 ký tự ghép VNI
        ('AÁ', 'Ấ'), ('AÀ', 'Ầ'), ('AẢ', 'Ẩ'), ('AÃ', 'Ẫ'), ('AẠ', 'Ậ'),
        ('AÉ', 'Ắ'), ('AÈ', 'Ằ'), ('AẺ', 'Ẳ'), ('AẼ', 'Ẵ'), ('AẸ', 'Ặ'),
        ('AÅ', 'Ẩ'), ('AÄ', 'Ậ'), ('AÊ', 'Ă'), ('AÂ', 'Â'),
        ('EÁ', 'Ế'), ('EÀ', 'Ề'), ('EẢ', 'Ể'), ('EÃ', 'Ễ'), ('EẠ', 'Ệ'),
        ('EÅ', 'Ể'), ('EÄ', 'Ệ'), ('EÂ', 'Ê'),
        ('OÁ', 'Ố'), ('OÀ', 'Ồ'), ('OẢ', 'Ổ'), ('OÃ', 'Ỗ'), ('OẠ', 'Ộ'),
        ('OÅ', 'Ổ'), ('OÄ', 'Ộ'), ('OÂ', 'Ô'),
        ('ÔÁ', 'Ớ'), ('ÔÀ', 'Ờ'), ('ÔẢ', 'Ở'), ('ÔÃ', 'Ỡ'), ('ÔẠ', 'Ợ'),
        ('ÔÙ', 'Ớ'), ('ÔØ', 'Ờ'), ('ÔÛ', 'Ở'), ('ÔÕ', 'Ỡ'), ('ÔÏ', 'Ợ'),
        ('ÖÁ', 'Ứ'), ('ÖÀ', 'Ừ'), ('ÖẢ', 'Ử'), ('ÖÃ', 'Ữ'), ('ÖẠ', 'Ự'),
        ('ÖÙ', 'Ứ'), ('ÖØ', 'Ừ'), ('ÖÛ', 'Ử'), ('ÖÕ', 'Ữ'), ('ÖÏ', 'Ự'),
        ('UÁ', 'Ú'), ('UÀ', 'Ù'), ('UẢ', 'Ủ'), ('UÃ', 'Ũ'), ('UẠ', 'Ụ'),
        ('UÙ', 'Ú'), ('UØ', 'Ù'), ('UÛ', 'Ủ'), ('UÕ', 'Ũ'), ('UÏ', 'Ụ'),
        ('AÙ', 'Á'), ('AØ', 'À'), ('AÛ', 'Ả'), ('AÕ', 'Ã'), ('AÏ', 'Ạ'),
        ('EÙ', 'É'), ('EØ', 'È'), ('EÛ', 'Ẻ'), ('EÕ', 'Ẽ'), ('EÏ', 'Ẹ'),
        ('OÙ', 'Ó'), ('OØ', 'Ò'), ('OÛ', 'Ỏ'), ('OÕ', 'Õ'), ('OÏ', 'Ọ'),
        ('YÙ', 'Ý'), ('YØ', 'Ỳ'), ('YÛ', 'Ỷ'), ('YÕ', 'Ỹ'),

        # Chữ thường 2 ký tự ghép VNI
        ('aù', 'á'), ('aø', 'à'), ('aû', 'ả'), ('aõ', 'ã'), ('aï', 'ạ'),
        ('aê', 'ă'), ('aé', 'ắ'), ('aè', 'ằ'), ('aú', 'ẳ'), ('aü', 'ẵ'), ('aë', 'ặ'),
        ('aâ', 'â'), ('aá', 'ấ'), ('aà', 'ầ'), ('aå', 'ẩ'), ('aã', 'ẫ'), ('aä', 'ậ'),
        ('eù', 'é'), ('eø', 'è'), ('eû', 'ẻ'), ('eõ', 'ẽ'), ('eï', 'ẹ'),
        ('eâ', 'ê'), ('eá', 'ế'), ('eà', 'ề'), ('eå', 'ể'), ('eã', 'ễ'), ('eä', 'ệ'),
        ('où', 'ó'), ('oø', 'ò'), ('oû', 'ỏ'), ('oõ', 'õ'), ('oï', 'ọ'),
        ('oâ', 'ô'), ('oá', 'ố'), ('oà', 'ồ'), ('oå', 'ổ'), ('oã', 'ỗ'), ('oä', 'ộ'),
        ('ôù', 'ớ'), ('ôø', 'ờ'), ('ôû', 'ở'), ('ôõ', 'ỡ'), ('ôï', 'ợ'),
        ('uù', 'ú'), ('uø', 'ù'), ('uû', 'ủ'), ('uõ', 'ũ'), ('uï', 'ụ'),
        ('öù', 'ứ'), ('öø', 'ừ'), ('öû', 'ử'), ('öõ', 'ữ'), ('öï', 'ự'),
        ('yù', 'ý'), ('yø', 'ỳ'), ('yû', 'ỷ'), ('yõ', 'ỹ'),

        # Ký tự đặc biệt và từ khóa VNI
        ('CHUYEÅN', 'CHUYỂN'), ('CHUYEẢN', 'CHUYỂN'), ('DAÀM', 'DẦM'),
        ('CHÒU', 'CHỊU'), ('UOÁN', 'UỐN'), ('Ñ', 'Đ'), ('ñ', 'đ'),
        ('æ', 'ỉ'), ('î', 'ỵ'), ('Î', 'Ỵ')
    ]

    @classmethod
    def convert_legacy_vietnamese_fonts(cls, text: str) -> str:
        """Tự động phát hiện và chuyển đổi bảng mã cũ TCVN3 / VNI-Windows / VIQR sang Unicode UTF-8 chuẩn"""
        if not text:
            return ""
        return UniversalFontEngine.normalize_vietnamese_text(text)

    @classmethod
    def _clean_ocr_text(cls, text: str) -> str:
        """
        Làm sạch văn bản Unicode mới nhận từ OCR (Tesseract / Gemini Vision):
        CHỈ chuẩn hóa NFC, khử ligature, tách từ dính và vá lỗi hậu kỳ — KHÔNG chạy ngược convert_tcvn3().
        """
        if not text:
            return ""
        cleaned = UniversalFontEngine.clean_pdf_ligatures(text)
        cleaned = cleaned.replace("\u01a2", "Ư").replace("\u01a3", "ư")
        cleaned = unicodedata.normalize("NFC", cleaned)
        cleaned = UniversalFontEngine.sanitize_control_chars(cleaned)
        cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
        raw_eval = VietnameseLexicalScorer.assess_text(cleaned)
        if not (raw_eval.get("is_foreign_or_ascii") and raw_eval.get("broken_tokens", 0) == 0):
            cleaned = VietnameseLexicalScorer.merge_split_vietnamese_syllables(cleaned)
            cleaned = VietnameseLexicalScorer.split_glued_vietnamese_words(cleaned)
            cleaned = VietnameseLexicalScorer.repair_post_ocr_and_type3_vietnamese(cleaned)
        cleaned = re.sub(r"[ \t]+", " ", cleaned)
        return cleaned.strip()

    @staticmethod
    def _decode_span_by_font(raw_text: str, font_name: str) -> tuple:
        """
        Giải mã từng span dựa vào tên font PDF thực tế:
        - Font VNI-* -> convert_vni
        - Font .Vn* / VnTime / TCVN -> convert_tcvn3_span
        - Font Unnamed-T3 / Type3 -> convert_tcvn3_span + đánh dấu needs_type3_check
        - Font Unicode chuẩn (Times New Roman, Arial, Calibri, CMR...) -> bảo toàn nguyên vẹn!
        """
        txt_raw = raw_text or ""
        if not txt_raw.strip():
            return txt_raw, False

        fn = (font_name or "").strip().lower()
        if "wingdings" in fn or "webdings" in fn:
            # Kiểm tra Wingdings/Webdings TRƯỚC clean_pdf_ligatures/clean_symbol_font_chars để \uf076 không bị dịch nhầm sang chữ Hy Lạp ϖ!
            wingdings_pre = txt_raw.translate(UniversalFontEngine._LIGATURES_TRANSLATE_TABLE)
            wingdings_fixed = (
                wingdings_pre.replace("\uf0fc", "✓ ")
                .replace("\uf0fe", "✓ ")
                .replace("\uf0fd", "✗ ")
                .replace("\uf0e0", "→ ")
                .replace("\uf0e8", "→ ")
                .replace("\uf0df", "← ")
                .replace("\uf0e7", "← ")
            )
            return re.sub(r"[\uf000-\uf0ff]", "• ", wingdings_fixed), False

        txt = UniversalFontEngine.clean_pdf_ligatures(txt_raw).replace("\u01a2", "Ư").replace("\u01a3", "ư")
        if any(k in fn for k in ("symbol", "mt extra", "cmsy", "cmex", "euclid", "wp math")):
            cleaned = UniversalFontEngine.clean_symbol_font_chars(txt)
            return cleaned, False

        if "vni" in fn:
            return UniversalFontEngine.convert_vni(txt, is_vni_font_span=True), False

        if (
            fn.startswith(".vn")
            or "+.vn" in fn
            or "vntime" in fn
            or "vnarial" in fn
            or "vnavant" in fn
            or "vnhelvet" in fn
            or "vnbahamas" in fn
            or "tcvn" in fn
        ):
            return UniversalFontEngine.convert_tcvn3_span(txt), False

        if "unnamed-t3" in fn or "type3" in fn:
            # Chỉ kích hoạt convert_tcvn3_span khi thực sự có chuỗi TCVN3 hoặc ký tự điều khiển/TCVN3 đặc thù (tránh ăn nhầm chữ cái Unicode ê/í/ó/ù/ý)
            if UniversalFontEngine.is_tcvn3(txt) or any(
                ch in txt
                for ch in (
                    "µ", "¶", "·", "¸", "¹", "»", "¼", "½", "¾",
                    "Æ", "Ç", "È", "É", "Ê", "Ë", "®", "§", "¬",
                    "«", "ª", "¨", "©", "ø", "÷", "þ", "ß", "Ð",
                    "Ñ", "Ø", "Þ", "\xad",
                )
            ):
                return UniversalFontEngine.convert_tcvn3_span(txt), True
            return txt, True

        if fn == "":
            # Run/span không khai báo tên font (rất phổ biến ở Word kế thừa style & PDF Unicode): chỉ chuyển nếu thật sự là TCVN3
            if UniversalFontEngine.is_tcvn3(txt):
                return UniversalFontEngine.convert_tcvn3(txt), True
            return txt, False

        return txt, False

    @staticmethod
    def _cluster_spans_into_lines(spans: List[tuple]) -> List[str]:
        """Gom các span cùng tọa độ y_mid và sắp xếp theo x0 từ trái sang phải để không rớt dòng từng chữ."""
        if not spans:
            return []
        ordered = sorted(spans, key=lambda sp: (sp[0], sp[2]))
        lines: List[List[tuple]] = []
        current: List[tuple] = []
        cur_y = 0.0
        cur_tol = 3.5

        for sp in ordered:
            y_mid, y0, x0, x1, sp_h, decoded_txt = sp
            eff_h = min(sp_h, 16.0)
            if not current:
                current = [sp]
                cur_y = y_mid
                cur_tol = min(7.5, max(3.0, eff_h * 0.42))
            elif abs(y_mid - cur_y) <= max(cur_tol, min(7.5, eff_h * 0.42)):
                current.append(sp)
            else:
                lines.append(current)
                current = [sp]
                cur_y = y_mid
                cur_tol = min(7.5, max(3.0, eff_h * 0.42))
        if current:
            lines.append(current)

        assembled: List[str] = []
        for group in lines:
            group.sort(key=lambda sp: sp[2])
            parts: List[str] = []
            prev_x1 = None
            prev_h = 10.0
            for _, _, x0, x1, sp_h, decoded_txt in group:
                if not parts:
                    parts.append(decoded_txt)
                else:
                    prev_txt = parts[-1]
                    gap = x0 - (prev_x1 if prev_x1 is not None else x0)
                    space_tol = max(1.1, min(prev_h, sp_h, 12.0) * 0.14)
                    already_spaced = prev_txt.endswith((" ", "\t")) or decoded_txt.startswith((" ", "\t", ".", ",", ";", ":", "!", "?", ")", "]"))
                    if not already_spaced and gap > space_tol:
                        parts.append(" ")
                    parts.append(decoded_txt)
                prev_x1 = max(x1, x0)
                prev_h = sp_h if sp_h > 0 else prev_h
            line_str = re.sub(r"[ \t]{2,}", " ", "".join(parts)).strip()
            if line_str:
                assembled.append(line_str)
        return assembled

    @staticmethod
    def _assess_needs_ocr(joined_text: str, type3_char_count: int = 0) -> bool:
        ev_after = VietnameseLexicalScorer.assess_text(joined_text)
        if ev_after.get("is_foreign_or_ascii"):
            return False
        broken_cnt = int(ev_after.get("broken_tokens", 0) or 0)
        corr_ratio = float(ev_after.get("corrupted_ratio", 0.0) or 0.0)
        needs_forced_ocr = bool(ev_after.get("needs_ocr")) or (broken_cnt >= 3 and corr_ratio > 0.06)
        if not needs_forced_ocr and type3_char_count >= 25 and broken_cnt >= 2 and corr_ratio > 0.04:
            needs_forced_ocr = True
        return needs_forced_ocr

    @staticmethod
    def _normalize_pdf_text_segment(segment_text: str) -> str:
        """Chuẩn hóa đoạn văn bản PDF trích xuất từ span (bảo vệ ASCII/Toán/Ngoại ngữ sạch, sửa CMap/VNI nếu cần)."""
        if not segment_text or not segment_text.strip():
            return ""
        if (
            UniversalFontEngine.is_vni(segment_text)
            or UniversalFontEngine.is_tcvn3(segment_text)
            or UniversalFontEngine.is_viqr(segment_text)
        ):
            normalized = UniversalFontEngine.normalize_vietnamese_text(segment_text)
        else:
            normalized = UniversalFontEngine.repair_broken_cmap_vietnamese(segment_text)
            normalized = unicodedata.normalize("NFC", normalized)
            ev = VietnameseLexicalScorer.assess_text(normalized)
            if not (ev.get("is_foreign_or_ascii") and ev.get("broken_tokens", 0) == 0):
                normalized = VietnameseLexicalScorer.merge_split_vietnamese_syllables(normalized)
                normalized = VietnameseLexicalScorer.split_glued_vietnamese_words(normalized)
                normalized = VietnameseLexicalScorer.repair_post_ocr_and_type3_vietnamese(normalized)
            normalized = UniversalFontEngine.sanitize_control_chars(normalized)
            normalized = re.sub(r"[ \t]+", " ", normalized).strip()
        return normalized

    @classmethod
    def _extract_pdf_page_span_aware(
        cls,
        page: Any,
        font_collector: Optional[set] = None,
        semantic_out: Optional[Dict[str, Any]] = None,
    ) -> tuple:
        """
        Trích xuất từng trang PDF theo metadata font của từng span, tọa độ (y, x) và bảng Markdown cấu trúc.
        Trả về (clean_text, needs_forced_ocr).
        """
        try:
            try:
                import fitz as _fitz_flags_mod
                _dict_flags = getattr(_fitz_flags_mod, "TEXTFLAGS_TEXT", 195)
                page_dict = page.get_text("dict", flags=_dict_flags) or {}
            except TypeError:
                page_dict = page.get_text("dict") or {}
            page_width = float(page.rect.width or 595.0)
        except Exception:
            page_dict = {}
            page_width = 595.0

        extracted_tables = extract_pdf_tables_with_bboxes(page)
        table_bboxes = [t["bbox"] for t in extracted_tables]

        raw_spans: List[tuple] = []
        type3_char_count = 0
        raw_oi_cmap_hits = 0
        dense_page = False
        seen_vni_font = False
        seen_tcvn3_font = False

        for block in page_dict.get("blocks", []):
            if block.get("type", 0) != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    raw_s = span.get("text") or ""
                    if not raw_s.strip():
                        continue
                    sp_font = (span.get("font") or "").strip()
                    sp_font_l = sp_font.lower()
                    if "vni" in sp_font_l:
                        seen_vni_font = True
                    elif (
                        sp_font_l.startswith(".vn")
                        or "+.vn" in sp_font_l
                        or any(k in sp_font_l for k in ("vntime", "vnarial", "vnavant", "vnhelvet", "vnbahamas", "tcvn"))
                    ):
                        seen_tcvn3_font = True
                    if font_collector is not None and sp_font and not any(
                        k in sp_font_l for k in ("wingdings", "webdings", "symbol", "mt extra", "cmsy", "cmex", "euclid", "wp math")
                    ):
                        font_collector.add(sp_font)
                    bbox = span.get("bbox") or (0.0, 0.0, 0.0, 0.0)
                    x0, y0, x1, y1 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
                    if table_bboxes and is_bbox_inside_any((x0, y0, x1, y1), table_bboxes):
                        continue
                    font_size = float(span.get("size") or 0.0)
                    sp_h = max(y1 - y0, font_size, 8.0)
                    y_mid = (y0 + y1) / 2.0
                    decoded_txt, is_type3 = cls._decode_span_by_font(raw_s, sp_font)
                    decoded_chk = UniversalFontEngine.sanitize_control_chars(decoded_txt)
                    raw_oi_cmap_hits += sum(
                        1 for ch in decoded_chk
                        if ch in "\u01a2\u01a3\ufffd\u25a0\u25a1\u25ae\u25af" or ("\u0080" <= ch <= "\u009f")
                    )
                    if is_type3:
                        type3_char_count += len(decoded_txt.strip())
                    if decoded_txt.strip():
                        raw_spans.append((y_mid, y0, x0, x1, sp_h, decoded_txt))
                        if len(raw_spans) > 600:
                            dense_page = True
                            break
                if dense_page:
                    break
            if dense_page:
                break

        if dense_page:
            fallback_raw = ""
            try:
                fallback_raw = page.get_text("text") or ""
            except Exception:
                pass
            if fallback_raw:
                if seen_vni_font and not seen_tcvn3_font:
                    fallback_raw = UniversalFontEngine.convert_vni(fallback_raw, is_vni_font_span=True)
                elif seen_tcvn3_font and not seen_vni_font:
                    fallback_raw = UniversalFontEngine.convert_tcvn3_span(fallback_raw)
            joined = cls._clean_text(fallback_raw)
            if semantic_out is not None:
                semantic_out["page_dict"] = page_dict
                semantic_out["table_bboxes"] = table_bboxes
                semantic_out["selective_vision_needed"] = assess_page_selective_vision_need(
                    joined, page_dict, found_table_count=len(extracted_tables)
                )
            return joined, (raw_oi_cmap_hits >= 2 or cls._assess_needs_ocr(joined, type3_char_count=type3_char_count))

        if not raw_spans and not extracted_tables:
            fallback_raw = ""
            try:
                fallback_raw = page.get_text() or ""
            except Exception:
                pass
            cleaned_fb = cls._clean_text(fallback_raw)
            if semantic_out is not None:
                semantic_out["page_dict"] = page_dict
                semantic_out["table_bboxes"] = table_bboxes
                semantic_out["selective_vision_needed"] = False
            return cleaned_fb, (len(cleaned_fb.strip()) < 40 or cls._assess_needs_ocr(cleaned_fb))

        # Phát hiện bố cục 3 cột hoặc 2 cột thực sự theo rãnh dọc sạch (bảo toàn bảng biểu & thứ tự đọc)
        col1_spans = [sp for sp in raw_spans if sp[3] <= page_width * 0.34]
        col2_spans = [sp for sp in raw_spans if sp[2] >= page_width * 0.335 and sp[3] <= page_width * 0.665]
        col3_spans = [sp for sp in raw_spans if sp[2] >= page_width * 0.66]
        col3_crossing = [
            sp for sp in raw_spans
            if (sp[2] < page_width * 0.32 and sp[3] > page_width * 0.355)
            or (sp[2] < page_width * 0.645 and sp[3] > page_width * 0.68)
        ]
        is_three_column = False
        if (
            len(col1_spans) >= 6
            and len(col2_spans) >= 6
            and len(col3_spans) >= 6
            and len(col3_crossing) <= max(2, len(raw_spans) // 20)
        ):
            y_buckets_3: Dict[int, List[tuple]] = {}
            for sp in raw_spans:
                yk = int(round(sp[0] / 4.0))
                y_buckets_3.setdefault(yk, []).append(sp)
            three_rows = 0
            bridge_3 = 0
            for row_sps in y_buckets_3.values():
                has_bridge = any(
                    (sp[2] < page_width * 0.32 and sp[3] > page_width * 0.355)
                    or (sp[2] < page_width * 0.645 and sp[3] > page_width * 0.68)
                    for sp in row_sps
                )
                if has_bridge:
                    bridge_3 += 1
                    continue
                c_hits = (
                    int(any(sp[3] <= page_width * 0.34 for sp in row_sps))
                    + int(any(sp[2] >= page_width * 0.335 and sp[3] <= page_width * 0.665 for sp in row_sps))
                    + int(any(sp[2] >= page_width * 0.66 for sp in row_sps))
                )
                if c_hits >= 2:
                    three_rows += 1
            is_three_column = three_rows >= 5 and bridge_3 <= max(2, three_rows // 4)

        left_spans = [sp for sp in raw_spans if sp[3] <= page_width * 0.49]
        right_spans = [sp for sp in raw_spans if sp[2] >= page_width * 0.51]
        crossing_spans = [sp for sp in raw_spans if sp[2] < page_width * 0.485 and sp[3] > page_width * 0.515]
        is_two_column = False
        if (
            not is_three_column
            and len(left_spans) >= 8
            and len(right_spans) >= 8
            and len(crossing_spans) <= max(2, len(raw_spans) // 20)
        ):
            wide_gutter_rows = 0
            center_bridge_rows = 0
            y_buckets: Dict[int, List[tuple]] = {}
            for sp in raw_spans:
                yk = int(round(sp[0] / 4.0))
                y_buckets.setdefault(yk, []).append(sp)
            band_l = page_width * 0.485
            band_r = page_width * 0.515
            for row_sps in y_buckets.values():
                has_center_span = any(sp[3] > band_l and sp[2] < band_r for sp in row_sps)
                if has_center_span:
                    center_bridge_rows += 1
                    continue
                l_row = [sp for sp in row_sps if sp[3] <= band_l]
                r_row = [sp for sp in row_sps if sp[2] >= band_r]
                if l_row and r_row:
                    wide_gutter_rows += 1
            is_two_column = wide_gutter_rows >= 6 and center_bridge_rows <= max(2, wide_gutter_rows // 4)

        if extracted_tables and not is_two_column and not is_three_column:
            # Đan xen văn bản và bảng Markdown đúng theo tọa độ dọc trên trang
            bands: List[List[tuple]] = [[] for _ in range(len(extracted_tables) + 1)]
            for sp in raw_spans:
                band_idx = sum(1 for tbl in extracted_tables if tbl["y_mid"] <= sp[0])
                bands[band_idx].append(sp)
            chunks_joined: List[str] = []
            for idx_b, tbl in enumerate(extracted_tables):
                seg_lines = cls._cluster_spans_into_lines(bands[idx_b])
                seg_txt = cls._normalize_pdf_text_segment("\n".join(seg_lines))
                if seg_txt:
                    chunks_joined.append(seg_txt)
                chunks_joined.append(tbl["markdown"])
            tail_lines = cls._cluster_spans_into_lines(bands[len(extracted_tables)])
            tail_txt = cls._normalize_pdf_text_segment("\n".join(tail_lines))
            if tail_txt:
                chunks_joined.append(tail_txt)
            joined = "\n\n".join(chunks_joined).strip()
        elif is_three_column:
            three_set = set(map(id, col1_spans + col2_spans + col3_spans))
            other_spans = [sp for sp in raw_spans if id(sp) not in three_set]
            lines = (
                cls._cluster_spans_into_lines(col1_spans)
                + cls._cluster_spans_into_lines(col2_spans)
                + cls._cluster_spans_into_lines(col3_spans)
                + cls._cluster_spans_into_lines(other_spans)
            )
            joined = cls._normalize_pdf_text_segment("\n".join(lines))
            if extracted_tables:
                joined = (joined + "\n\n" + "\n\n".join(t["markdown"] for t in extracted_tables)).strip()
        elif is_two_column:
            other_spans = [sp for sp in raw_spans if sp not in left_spans and sp not in right_spans]
            lines = (
                cls._cluster_spans_into_lines(left_spans)
                + cls._cluster_spans_into_lines(right_spans)
                + cls._cluster_spans_into_lines(other_spans)
            )
            joined = cls._normalize_pdf_text_segment("\n".join(lines))
            if extracted_tables:
                joined = (joined + "\n\n" + "\n\n".join(t["markdown"] for t in extracted_tables)).strip()
        else:
            lines = cls._cluster_spans_into_lines(raw_spans)
            joined = cls._normalize_pdf_text_segment("\n".join(lines))

        if semantic_out is not None:
            semantic_out["page_dict"] = page_dict
            semantic_out["table_bboxes"] = table_bboxes
            semantic_out["selective_vision_needed"] = assess_page_selective_vision_need(
                joined, page_dict, found_table_count=len(extracted_tables)
            )

        return joined, (raw_oi_cmap_hits >= 2 or cls._assess_needs_ocr(joined, type3_char_count=type3_char_count))

    @classmethod
    def _clean_text(cls, text: str, skip_heuristic_repair: bool = False) -> str:
        """
        Làm sạch ký tự điều khiển, chuẩn hóa Unicode NFC và áp dụng Tầng 0–2:
        - Tài liệu ngoại ngữ/ASCII/CJK/Toán hoặc DOCX Unicode sạch: chỉ chuẩn hóa NFC & khoảng trắng, không chạy rule vá OCR/kerning.
        - Tài liệu tiếng Việt có dấu hiệu TCVN3 / VNI / PDF hỏng: chạy UniversalFontEngine chuyển về UTF-8 chuẩn.
        """
        if not text:
            return ""
        text = UniversalFontEngine.clean_pdf_ligatures(text).replace("\u01a2", "Ư").replace("\u01a3", "ư")
        if skip_heuristic_repair:
            cleaned = unicodedata.normalize("NFC", text)
            cleaned = UniversalFontEngine.sanitize_control_chars(cleaned)
            cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
            cleaned = re.sub(r"[ \t]+", " ", cleaned)
            cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
            return cleaned.strip()
        raw_eval = VietnameseLexicalScorer.assess_text(text)
        if raw_eval.get("is_foreign_or_ascii") and raw_eval.get("broken_tokens", 0) == 0:
            cleaned = unicodedata.normalize("NFC", text)
            cleaned = UniversalFontEngine.sanitize_control_chars(cleaned)
            cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
            return cleaned.strip()
        return UniversalFontEngine.normalize_vietnamese_text(text)

    @classmethod
    def _filter_running_headers_footers(cls, pages_raw: List[List[str]]) -> List[str]:
        """
        Nhận diện và lọc bỏ các tiêu đề đầu trang (running headers) và chân trang (footers):
        1. Lọc bỏ các dòng chứa số trang đơn thuần (ví dụ: "Trang 1 / 40", "12", "- 5 -").
        2. Lọc bỏ các dòng lặp lại giống hệt nhau ở dòng đầu hoặc dòng cuối trên >= 40% số trang (tối thiểu 3 trang).
        """
        total_pages = len(pages_raw)
        if total_pages < 3:
            return ["\n".join(lines).strip() for lines in pages_raw]

        header_counts: Dict[str, int] = {}
        footer_counts: Dict[str, int] = {}

        for lines in pages_raw:
            if not lines:
                continue
            # Kiểm tra dòng đầu (header candidate)
            first_line = lines[0].strip()
            if first_line and len(first_line) < 120 and not cls.PAGE_NUMBER_REGEX.match(first_line):
                header_counts[first_line] = header_counts.get(first_line, 0) + 1

            # Kiểm tra dòng cuối (footer candidate)
            last_line = lines[-1].strip()
            if last_line and len(last_line) < 120 and not cls.PAGE_NUMBER_REGEX.match(last_line):
                footer_counts[last_line] = footer_counts.get(last_line, 0) + 1

        threshold = max(2, int(total_pages * 0.40))
        repeated_headers = {h for h, c in header_counts.items() if c >= threshold}
        repeated_footers = {f for f, c in footer_counts.items() if c >= threshold}

        cleaned_pages = []
        for lines in pages_raw:
            if not lines:
                cleaned_pages.append("")
                continue

            filtered_lines = []
            for idx, line in enumerate(lines):
                s = line.strip()
                # 1. Bỏ qua số trang ở đầu hoặc cuối trang
                if (idx <= 1 or idx >= len(lines) - 2) and cls.PAGE_NUMBER_REGEX.match(s):
                    continue
                # 2. Bỏ qua tiêu đề chạy lặp lại ở đầu trang
                if idx <= 1 and s in repeated_headers:
                    continue
                # 3. Bỏ qua chân trang lặp lại ở cuối trang
                if idx >= len(lines) - 2 and s in repeated_footers:
                    continue
                filtered_lines.append(line)

            cleaned_pages.append("\n".join(filtered_lines).strip())

        return cleaned_pages

    @staticmethod
    def _is_non_diagram_image(img_bytes: bytes, width: int, height: int, page_idx: int, total_pages: int, page_text: str) -> bool:
        """
        Loại bỏ các ảnh không phải sơ đồ/hình minh họa học thuật:
        - Mã vạch 1D (ISBN/EAN barcode ở trang bìa/cuối sách)
        - Ảnh quá nhỏ, dải trang trí hoặc logo bìa trên trang chứa ISBN/bản quyền
        """
        if not img_bytes or width < 80 or height < 80 or len(img_bytes) < 1200:
            return True
        low_txt = (page_text or "").lower()
        has_isbn_context = any(k in low_txt for k in ("isbn", "978-", "issn", "printed in", "nhà xuất bản", "copyright page", "版权页"))
        try:
            from PIL import Image
            pil_img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            w_p, h_p = pil_img.size
            if w_p < 60 or h_p < 60:
                return True
            if max(w_p / max(h_p, 1), h_p / max(w_p, 1)) > 6.5:
                return True

            # Downsample nhanh xuống 80x80 để kiểm tra mã vạch/đơn sắc nhanh gấp 10x, không làm nghẽn GIL
            sample = pil_img if max(w_p, h_p) <= 80 else pil_img.resize((min(w_p, 80), min(h_p, 80)))
            sw, sh = sample.size
            raw = sample.tobytes()

            total_px = sw * sh
            color_sum = 0
            for idx in range(0, len(raw), 6):
                r, g, b = raw[idx], raw[idx + 1], raw[idx + 2]
                color_sum += abs(r - g) + abs(g - b)
            color_spread = (color_sum * 2) / max(1, total_px)

            # Phân tích dải giữa (25%..75% chiều cao) tìm đặc trưng mã vạch sọc dọc đơn sắc
            y0 = max(0, int(sh * 0.25))
            y1 = min(sh, int(sh * 0.75))
            if y1 - y0 >= 4 and sw >= 8:
                flips = 0
                flip_denom = 0
                vdiff_sum = 0
                vdiff_denom = 0
                extreme_cnt = 0
                mid_cnt = 0
                prev_row_gray = None
                for y in range(y0, y1):
                    row_off = y * sw * 3
                    row_gray = []
                    prev_bw = None
                    for x in range(sw):
                        p = row_off + x * 3
                        gray = (raw[p] + raw[p + 1] + raw[p + 2]) // 3
                        row_gray.append(gray)
                        if gray < 40 or gray > 215:
                            extreme_cnt += 1
                        mid_cnt += 1
                        bw = 1 if gray < 140 else 0
                        if prev_bw is not None:
                            if bw != prev_bw:
                                flips += 1
                            flip_denom += 1
                        prev_bw = bw
                    if prev_row_gray is not None:
                        for x in range(sw):
                            vdiff_sum += abs(row_gray[x] - prev_row_gray[x])
                        vdiff_denom += sw
                    prev_row_gray = row_gray

                horiz_flips = flips / max(1, flip_denom)
                vert_diff = vdiff_sum / max(1, vdiff_denom)
                extreme_frac = extreme_cnt / max(1, mid_cnt)
                if color_spread < 12.0 and horiz_flips > 0.08 and vert_diff < 22.0 and extreme_frac > 0.70:
                    return True
                if has_isbn_context and color_spread < 14.0 and horiz_flips > 0.05 and vert_diff < 25.0:
                    return True
        except Exception:
            pass

        # Nếu là trang bìa đầu/trang bản quyền (1..2) với text rất ít hoặc có ISBN -> lọc ảnh trang trí/mã vạch
        if (page_idx <= 1 or (total_pages > 5 and page_idx >= total_pages - 2)) and has_isbn_context:
            return True
        if page_idx == 0 and total_pages > 4 and len(low_txt.strip()) < 180 and width < 320 and height < 320:
            return True
        return False

    @staticmethod
    def _extract_caption_from_page_text(page_text: str, page_num: int, img_idx: int) -> str:
        """Trích xuất chú thích hình ảnh/sơ đồ gần nhất từ text của trang nếu có."""
        if page_text:
            matches = re.findall(
                r"(?:Hình|Sơ đồ|Biểu đồ|Đồ thị|Figure|Fig\.|Diagram|Chart)\s+[0-9A-Za-z\.\-]+[^\n\r]{0,90}",
                page_text,
                re.IGNORECASE,
            )
            if matches:
                pick = matches[min(img_idx - 1, len(matches) - 1)].strip()
                return re.sub(r"\s+", " ", pick)[:120]
        return f"Hình sơ đồ / minh họa trang {page_num}"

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
                            clean_toc_title = DocumentParser.convert_legacy_vietnamese_fonts(DocumentParser._clean_text(str(item[1]).strip()))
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
                    clean_text, span_needs_ocr = DocumentParser._extract_pdf_page_span_aware(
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
                                is_non_diag = DocumentParser._is_non_diagram_image(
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
                    ocr_pages_lines = ocr_scanned_pdf(
                        doc,
                        DocumentParser._clean_ocr_text,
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
                    repaired_map = ocr_pdf_pages(
                        doc,
                        DocumentParser._clean_ocr_text,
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
                    vision_map = repair_hard_pages_with_selective_vision(
                        doc,
                        DocumentParser._clean_ocr_text,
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
                clean_text = DocumentParser._clean_text(raw_text)
                lines = [l.strip() for l in clean_text.split("\n") if l.strip()]
                raw_pages_lines.append(lines)
                raw_pages_images.append([])

        # Áp dụng bộ lọc Header/Footer đa trang
        filtered_page_texts = DocumentParser._filter_running_headers_footers(raw_pages_lines)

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

    @staticmethod
    def _decode_docx_run_text(rtxt: str, font_name: str, state: Optional[Dict[str, bool]] = None) -> str:
        """Giải mã 1 run Word theo đúng font khai báo (.VnTime / VNI / Symbol) hoặc tự phát hiện VNI/TCVN3 nếu thiếu rFonts."""
        fn_l = (font_name or "").strip().lower()
        is_explicit_legacy_or_symbol = bool(
            fn_l
            and (
                "vni" in fn_l
                or fn_l.startswith(".vn")
                or "+.vn" in fn_l
                or any(
                    k in fn_l
                    for k in (
                        "vntime", "vnarial", "vnavant", "vnhelvet", "vnbahamas", "tcvn",
                        "wingdings", "webdings", "symbol", "mt extra", "cmsy", "cmex", "euclid", "wp math",
                    )
                )
            )
        )
        if is_explicit_legacy_or_symbol:
            if state is not None:
                state["used_legacy_font"] = True
            decoded, _ = DocumentParser._decode_span_by_font(rtxt, font_name)
            return decoded
        if not fn_l and (UniversalFontEngine.is_tcvn3(rtxt) or UniversalFontEngine.is_vni(rtxt)):
            if state is not None:
                state["used_legacy_font"] = True
            if UniversalFontEngine.is_vni(rtxt):
                return UniversalFontEngine.convert_vni(rtxt)
            return UniversalFontEngine.convert_tcvn3(rtxt)
        return (
            UniversalFontEngine.clean_pdf_ligatures(rtxt)
            .replace("\u01a2", "Ư")
            .replace("\u01a3", "ư")
        )

    @staticmethod
    def _finalize_docx_paragraph_text(raw_joined: str, used_legacy_font: bool = False) -> str:
        if not raw_joined:
            return ""
        prose_only = re.sub(r"\$\$?[^\$]+\$\$?", " ", raw_joined)
        is_clean_docx_uni = (
            not used_legacy_font
            and not UniversalFontEngine.is_vni(prose_only)
            and not UniversalFontEngine.is_tcvn3(prose_only)
            and not UniversalFontEngine.is_viqr(prose_only)
        )
        return DocumentParser._clean_text(raw_joined, skip_heuristic_repair=is_clean_docx_uni)

    @staticmethod
    def _extract_docx_paragraph_text(
        para: Any,
        style_fonts: Optional[Dict[str, str]] = None,
        default_font: str = "",
    ) -> str:
        """Giải mã từng run (kể cả kế thừa font từ Style) + công thức OMML (<m:oMath>) + TextBox (<w:txbxContent>)."""
        state = {"used_legacy_font": False}

        def _decode_fn(rtxt: str, font_name: str) -> str:
            return DocumentParser._decode_docx_run_text(rtxt, font_name, state=state)

        el = getattr(para, "_element", None)
        if el is not None:
            raw_joined = extract_docx_paragraph_with_omml(
                para,
                _decode_fn,
                style_fonts=style_fonts,
                default_font=default_font,
            )
        else:
            runs = getattr(para, "runs", None) or []
            if not runs:
                raw_p = getattr(para, "text", "") or ""
                is_clean_uni = not (
                    UniversalFontEngine.is_vni(raw_p)
                    or UniversalFontEngine.is_tcvn3(raw_p)
                    or UniversalFontEngine.is_viqr(raw_p)
                )
                return DocumentParser._clean_text(raw_p, skip_heuristic_repair=is_clean_uni)
            parts: List[str] = []
            p_style_font = ""
            try:
                if getattr(para, "style", None) and getattr(para.style, "font", None) and para.style.font.name:
                    p_style_font = str(para.style.font.name)
            except Exception:
                p_style_font = ""
            for run in runs:
                rtxt = getattr(run, "text", "") or ""
                if not rtxt:
                    continue
                font_name = ""
                try:
                    if getattr(run, "font", None) and run.font.name:
                        font_name = str(run.font.name)
                except Exception:
                    font_name = ""
                parts.append(_decode_fn(rtxt, font_name or p_style_font or default_font))
            raw_joined = "".join(parts)

        return DocumentParser._finalize_docx_paragraph_text(raw_joined, used_legacy_font=state["used_legacy_font"])

    @staticmethod
    def _extract_docx_xml_tbl_inline(
        tbl_el: Any,
        style_fonts: Optional[Dict[str, str]] = None,
        default_font: str = "",
        depth: int = 0,
    ) -> str:
        """Đọc đệ quy bảng lồng bên trong ô bảng Word (<w:tbl> bên trong <w:tc>)."""
        if tbl_el is None or depth > 3:
            return ""
        try:
            from .docx_semantic_helper import _extract_xml_p_element_with_omml, _local_tag
        except ImportError:
            from docx_semantic_helper import _extract_xml_p_element_with_omml, _local_tag

        rows_txt: List[str] = []
        for row_el in tbl_el:
            if _local_tag(row_el) != "tr":
                continue
            cell_vals: List[str] = []
            for tc_el in row_el:
                if _local_tag(tc_el) != "tc":
                    continue
                parts: List[str] = []
                for child in tc_el:
                    ctag = _local_tag(child)
                    if ctag == "p":
                        st = {"used_legacy_font": False}
                        raw_p = _extract_xml_p_element_with_omml(
                            child,
                            lambda rt, fn, _s=st: DocumentParser._decode_docx_run_text(rt, fn, state=_s),
                            style_fonts=style_fonts,
                            default_font=default_font,
                        )
                        txt_p = DocumentParser._finalize_docx_paragraph_text(raw_p, st["used_legacy_font"])
                        if txt_p:
                            parts.append(txt_p)
                    elif ctag == "tbl":
                        nested = DocumentParser._extract_docx_xml_tbl_inline(
                            child,
                            style_fonts=style_fonts,
                            default_font=default_font,
                            depth=depth + 1,
                        )
                        if nested:
                            parts.append(f"[{nested}]")
                joined_c = " ".join(parts).strip()
                if joined_c:
                    cell_vals.append(joined_c)
            if cell_vals:
                rows_txt.append(" | ".join(cell_vals))
        return " ; ".join(rows_txt)

    @staticmethod
    def _extract_docx_table_markdown(
        table: Any,
        style_fonts: Optional[Dict[str, str]] = None,
        default_font: str = "",
    ) -> str:
        try:
            from .docx_semantic_helper import _extract_xml_p_element_with_omml, _local_tag
        except ImportError:
            from docx_semantic_helper import _extract_xml_p_element_with_omml, _local_tag

        table_rows: List[str] = []
        is_first_row = True
        col_count = 0
        for row in table.rows:
            seen_tc = set()
            row_cells = []
            for cell in row.cells:
                if cell._tc not in seen_tc:
                    seen_tc.add(cell._tc)
                    cell_parts: List[str] = []
                    tc_children = list(cell._tc) if getattr(cell, "_tc", None) is not None else []
                    has_nested_tbl = any(_local_tag(ch) == "tbl" for ch in tc_children)
                    if has_nested_tbl:
                        for ch in tc_children:
                            ctag = _local_tag(ch)
                            if ctag == "p":
                                st = {"used_legacy_font": False}
                                raw_p = _extract_xml_p_element_with_omml(
                                    ch,
                                    lambda rt, fn, _s=st: DocumentParser._decode_docx_run_text(rt, fn, state=_s),
                                    style_fonts=style_fonts,
                                    default_font=default_font,
                                )
                                txt_p = DocumentParser._finalize_docx_paragraph_text(raw_p, st["used_legacy_font"])
                                if txt_p:
                                    cell_parts.append(txt_p)
                            elif ctag == "tbl":
                                nested = DocumentParser._extract_docx_xml_tbl_inline(
                                    ch,
                                    style_fonts=style_fonts,
                                    default_font=default_font,
                                    depth=1,
                                )
                                if nested:
                                    cell_parts.append(f"(Bảng con: {nested})")
                    else:
                        cell_parts = [
                            DocumentParser._extract_docx_paragraph_text(p, style_fonts=style_fonts, default_font=default_font)
                            for p in cell.paragraphs
                        ]
                    cell_raw = " ".join(p for p in cell_parts if p) or DocumentParser._clean_text(cell.text)
                    cell_clean = re.sub(r"\s+", " ", cell_raw.replace("\n", " ")).strip()
                    cell_clean = cell_clean.replace("|", "&#124;")
                    row_cells.append(cell_clean if cell_clean else "-")
            if row_cells:
                if is_first_row:
                    col_count = len(row_cells)
                    table_rows.append("| " + " | ".join(row_cells) + " |")
                    table_rows.append("| " + " | ".join(["---"] * col_count) + " |")
                    is_first_row = False
                else:
                    while len(row_cells) < col_count:
                        row_cells.append("-")
                    table_rows.append("| " + " | ".join(row_cells[:col_count]) + " |")
        return "\n".join(table_rows)

    @staticmethod
    def _pack_blocks_into_pseudo_pages(
        blocks: List[str],
        target_words: int = 400,
        block_page_map_out: Optional[Dict[int, tuple]] = None,
    ) -> List[Dict[str, Any]]:
        """Đóng gói danh sách đoạn văn/bảng thành các trang giả lập (~400 từ/trang) mà không cắt gãy cấu trúc."""
        pseudo_pages: List[Dict[str, Any]] = []
        current_blocks: List[str] = []
        current_indices: List[int] = []
        current_words = 0

        def _flush_page() -> None:
            if not current_blocks:
                return
            p_num = len(pseudo_pages) + 1
            pseudo_pages.append({
                "page_number": p_num,
                "text": "\n\n".join(current_blocks),
            })
            if block_page_map_out is not None and current_indices:
                span = max(1, len(current_indices) - 1)
                for pos_i, orig_idx in enumerate(current_indices):
                    block_page_map_out[orig_idx] = (p_num, round(pos_i / span, 3))

        for b_idx, block in enumerate(blocks):
            b_words = len(block.split())
            if current_blocks and (current_words + b_words) > target_words and current_words >= 150:
                _flush_page()
                current_blocks = [block]
                current_indices = [b_idx]
                current_words = b_words
            else:
                current_blocks.append(block)
                current_indices.append(b_idx)
                current_words += b_words

        _flush_page()
        return pseudo_pages

    @staticmethod
    def parse_txt(file_bytes: bytes) -> List[Dict[str, Any]]:
        """Bóc tách tệp văn bản thuần (.txt) theo chuẩn UTF-8 / CP1258 và đóng gói thành trang giả lập."""
        decoded_text = ""
        for enc in ("utf-8-sig", "utf-8", "cp1258", "latin-1"):
            try:
                decoded_text = file_bytes.decode(enc)
                break
            except Exception:
                continue
        if not decoded_text.strip():
            raise ValueError("Tệp văn bản (.txt) rỗng hoặc không chứa nội dung hợp lệ.")
        blocks: List[str] = []
        for para in re.split(r"\r?\n\s*\r?\n", decoded_text):
            cleaned = DocumentParser._clean_text(para, skip_heuristic_repair=True)
            if cleaned:
                blocks.append(cleaned)
        if not blocks:
            cleaned_full = DocumentParser._clean_text(decoded_text, skip_heuristic_repair=True)
            if cleaned_full:
                blocks = [cleaned_full]
        if not blocks:
            raise ValueError("Tệp văn bản (.txt) không chứa nội dung có thể trích xuất.")
        return DocumentParser._pack_blocks_into_pseudo_pages(blocks)

    @staticmethod
    def parse_docx(
        file_bytes: bytes,
        extract_images_dir: Any = None,
        document_id: str = "doc",
        scan_language: str = "auto",
        progress_cb: Any = None,
        cancel_check: Optional[Callable[[], bool]] = None,
        max_ocr_pages: Optional[int] = None,
        max_ocr_seconds: Optional[float] = None,
        warnings_out: Optional[List[str]] = None,
        meta_out: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Bóc tách file Word (.docx) theo đúng thứ tự đọc (Paragraph + Table đan xen + bảng lồng),
        giải mã legacy font từng run & Style + OMML Equation -> LaTeX + TextBox + Footnote/Endnote + SmartArt,
        hỗ trợ OCR fallback cả file Word chỉ chứa ảnh lẫn file Word ít chữ nhiều ảnh scan,
        và cảnh báo công thức MathType cũ (.wmf/.emf) không dịch được.
        """
        if docx is None:
            raise ValueError("Thiếu thư viện python-docx để đọc tệp Word.")
        try:
            doc = docx.Document(io.BytesIO(file_bytes))
        except Exception as e:
            raise ValueError(f"Tệp DOCX bị lỗi cấu trúc hoặc không phải định dạng Word hợp lệ: {str(e)}")

        style_fonts, default_font = extract_docx_style_font_map(doc)
        full_text_blocks: List[str] = []
        rel_parts_body = getattr(getattr(doc, "part", None), "related_parts", None) or {}
        sha_to_block_idx: Dict[str, int] = {}

        def _record_element_image_positions(xml_el: Any, block_idx_val: int) -> None:
            if xml_el is None or not isinstance(rel_parts_body, dict):
                return
            try:
                for node in xml_el.iter():
                    attrib = getattr(node, "attrib", None) or {}
                    for attr_k, attr_v in attrib.items():
                        if not attr_v:
                            continue
                        low_k = str(attr_k).lower()
                        if not (low_k.endswith("}embed") or low_k.endswith("}id") or low_k in ("r:embed", "r:id")):
                            continue
                        rp = rel_parts_body.get(str(attr_v))
                        if rp is None:
                            continue
                        ct = str(getattr(rp, "content_type", "") or "").lower()
                        blob = getattr(rp, "blob", None)
                        if ct.startswith("image/") and blob:
                            sha16 = hashlib.sha256(blob).hexdigest()[:16]
                            sha_to_block_idx.setdefault(sha16, block_idx_val)
            except Exception:
                pass

        body = getattr(getattr(doc, "element", None), "body", None)
        if body is not None:
            para_map = {p._element: p for p in doc.paragraphs}
            table_map = {t._element: t for t in doc.tables}
            for child in body:
                if cancel_check and cancel_check():
                    raise DocumentProcessingCancelled("Đã dừng xử lý theo yêu cầu người dùng")
                _record_element_image_positions(child, len(full_text_blocks))
                if child in para_map:
                    para = para_map[child]
                    clean_para = DocumentParser._extract_docx_paragraph_text(
                        para,
                        style_fonts=style_fonts,
                        default_font=default_font,
                    )
                    if clean_para:
                        style_name = str(getattr(getattr(para, "style", None), "name", "") or "").lower()
                        if style_name.startswith("heading") and not re.match(r"^(?:#+|chương|phần|bài)\b", clean_para, re.IGNORECASE):
                            level = 2
                            m_lvl = re.search(r"(\d+)", style_name)
                            if m_lvl:
                                level = max(1, min(4, int(m_lvl.group(1))))
                            clean_para = f"{'#' * level} {clean_para}"
                        full_text_blocks.append(clean_para)
                elif child in table_map:
                    md_table = DocumentParser._extract_docx_table_markdown(
                        table_map[child],
                        style_fonts=style_fonts,
                        default_font=default_font,
                    )
                    if md_table:
                        full_text_blocks.append(md_table)
        else:
            for para in doc.paragraphs:
                clean_para = DocumentParser._extract_docx_paragraph_text(
                    para,
                    style_fonts=style_fonts,
                    default_font=default_font,
                )
                if clean_para:
                    full_text_blocks.append(clean_para)
            for table in doc.tables:
                md_table = DocumentParser._extract_docx_table_markdown(
                    table,
                    style_fonts=style_fonts,
                    default_font=default_font,
                )
                if md_table:
                    full_text_blocks.append(md_table)

        # Đọc bổ sung SmartArt & Chú thích cuối trang / cuối tài liệu (Footnotes / Endnotes)
        smartart_blocks = extract_docx_smartart_blocks(file_bytes)
        if smartart_blocks:
            full_text_blocks.extend(smartart_blocks)

        note_state = {"used_legacy_font": False}
        raw_notes = extract_docx_footnotes_and_endnotes(
            file_bytes,
            decode_run_fn=lambda rt, fn: DocumentParser._decode_docx_run_text(rt, fn, state=note_state),
            style_fonts=style_fonts,
            default_font=default_font,
        )
        for rn in raw_notes:
            cleaned_n = DocumentParser._finalize_docx_paragraph_text(rn, used_legacy_font=note_state["used_legacy_font"])
            if cleaned_n:
                full_text_blocks.append(cleaned_n)

        # Cảnh báo rõ nếu có công thức MathType cũ / OLE (.wmf/.emf) không dịch được trên Linux
        mathtype_cnt = count_docx_unsupported_mathtype(file_bytes)
        if mathtype_cnt > 0:
            warn_msg = (
                f"Phát hiện {mathtype_cnt} công thức MathType đời cũ (.wmf/.emf) không thể tự dịch sang chữ; "
                "nên chuyển sang Word Equation chuẩn hoặc xuất sang PDF để OCR."
            )
            if warnings_out is not None and warn_msg not in warnings_out:
                warnings_out.append(warn_msg)
            if meta_out is not None:
                meta_out["unsupportedMathTypeCount"] = mathtype_cnt

        combined = "\n\n".join(full_text_blocks).strip()

        # Gom ảnh lớn trong Word để OCR khi: (1) Word toàn ảnh scan, HOẶC (2) Word hỗn hợp (rất ít chữ nhưng >= 2 ảnh trang lớn)
        rel_parts = getattr(getattr(doc, "part", None), "related_parts", None) or {}
        large_img_blobs: List[tuple] = []
        if isinstance(rel_parts, dict):
            for rp in rel_parts.values():
                ct = str(getattr(rp, "content_type", "") or "").lower()
                if not ct.startswith("image/"):
                    continue
                ext = ct.split("/", 1)[1].split(";")[0].strip()
                if ext in ("x-wmf", "x-emf", "wmf", "emf", "svg+xml") or not getattr(rp, "blob", None):
                    continue
                blob = rp.blob
                is_large = len(blob) >= 4 * 1024
                if is_large:
                    try:
                        from PIL import Image as _PilImg
                        with _PilImg.open(io.BytesIO(blob)) as _im:
                            _w, _h = _im.size
                            if _w < 180 or _h < 180 or (_w * _h) < 45_000:
                                is_large = False
                    except Exception:
                        pass
                if is_large:
                    large_img_blobs.append((blob, "jpg" if ext == "jpeg" else ext))

        need_docx_hybrid_ocr = (
            (not combined and len(large_img_blobs) >= 1)
            or (len(large_img_blobs) >= 2 and len(combined) < max(350, len(large_img_blobs) * 140))
        )
        if need_docx_hybrid_ocr and large_img_blobs:
            try:
                from .ocr_helper import ocr_image_blobs
            except ImportError:
                from ocr_helper import ocr_image_blobs
            eff_max_imgs = int(max_ocr_pages) if max_ocr_pages is not None and max_ocr_pages > 0 else 300
            ocr_blocks = ocr_image_blobs(
                large_img_blobs,
                DocumentParser._clean_ocr_text,
                scan_language=scan_language,
                max_images=eff_max_imgs,
                progress_cb=progress_cb,
                cancel_check=cancel_check,
                max_seconds=max_ocr_seconds,
            )
            if cancel_check and cancel_check():
                raise DocumentProcessingCancelled("Đã dừng xử lý theo yêu cầu người dùng")
            if ocr_blocks:
                full_text_blocks.extend(ocr_blocks)
                combined = "\n\n".join(full_text_blocks).strip()
                if meta_out is not None:
                    meta_out["docxOcrPages"] = len(ocr_blocks)

        if not combined:
            if mathtype_cnt > 0:
                raise ValueError(
                    f"Tệp Word chỉ chứa {mathtype_cnt} công thức ảnh MathType cũ (.wmf/.emf) và không có văn bản đọc được. "
                    "Vui lòng chuyển công thức sang Word Equation chuẩn hoặc xuất sang tệp PDF rồi tải lại."
                )
            raise ValueError("Tài liệu DOCX không chứa văn bản có thể trích xuất.")

        docx_images = extract_docx_embedded_images(
            doc=doc,
            extract_images_dir=extract_images_dir,
            document_id=document_id,
            filter_fn=DocumentParser._is_non_diagram_image,
            all_text=combined,
        )
        block_page_map: Dict[int, tuple] = {}
        pseudo_pages = DocumentParser._pack_blocks_into_pseudo_pages(
            full_text_blocks,
            block_page_map_out=block_page_map,
        )
        for p_item in pseudo_pages:
            p_item["images"] = []
        if docx_images and pseudo_pages:
            n_pages = len(pseudo_pages)
            max_blk_idx = max(0, len(full_text_blocks) - 1)
            for idx_im, im in enumerate(docx_images):
                sha16 = str(im.get("sha256") or "")
                b_idx = sha_to_block_idx.get(sha16)
                if b_idx is not None and block_page_map:
                    clamped_idx = min(max(0, b_idx), max_blk_idx)
                    target_p, pos_r = block_page_map.get(clamped_idx, (n_pages, 1.0))
                else:
                    target_p = min(n_pages, (idx_im * n_pages) // max(1, len(docx_images)) + 1)
                    pos_r = 0.0
                p_item = pseudo_pages[max(0, min(n_pages - 1, target_p - 1))]
                im["page"] = target_p
                im["page_number"] = target_p
                im["page_pos_ratio"] = pos_r
                p_item["images"].append(im)
        return pseudo_pages
