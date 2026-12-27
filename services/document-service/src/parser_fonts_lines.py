# -*- coding: utf-8 -*-
"""Legacy Vietnamese font decoding, OCR cleanup, header/footer & image helpers."""
from __future__ import annotations
import io, re, unicodedata
from typing import Any, Dict, List, Optional
try:
    from .font_engine import UniversalFontEngine
    from .vietnamese_lexical_scorer import VietnameseLexicalScorer
except ImportError:
    from font_engine import UniversalFontEngine
    from vietnamese_lexical_scorer import VietnameseLexicalScorer

class DocumentProcessingCancelled(Exception):
    """Ném ra khi tác vụ xử lý hoặc tái bóc tách tài liệu bị dừng theo yêu cầu quản trị viên."""
    pass


class _ParserFontsLinesMixin:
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
