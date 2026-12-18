import re
from typing import List, Dict, Any, Tuple, Optional


class EmptyChunksException(Exception):
    """Ngoại lệ ném ra khi quá trình phân đoạn tài liệu không tạo ra bất kỳ chunk hợp lệ nào"""
    pass


class TextChunker:
    """
    Bộ phân đoạn ngữ nghĩa học thuật nâng cao (Enhanced Academic Semantic Chunker):
    1. Nhận diện chương mục tự động (Chương / Bài / Phần / Chapter / Module).
    2. Nếu tài liệu không có chương chuẩn, tự động phân tích và trích xuất các đề mục phân đoạn (Mục, Roman I/II/III, Số thứ tự 1./2., Markdown #, Ký tự A/B/C) để người dùng lựa chọn.
    3. Nếu trên một trang có nhiều mục, hệ thống tự động bóc tách từng mục theo vị trí ký tự tương ứng.
    4. Nếu tài liệu không có tiêu đề phân cấp, tự động phân tách theo các phân đoạn nội dung thực tế dựa trên dòng tiêu đề mở đầu của từng trang/khối.
    5. Nối liền mạch văn bản liên trang (Cross-page text stitching) với ánh xạ số trang chuẩn xác.
    6. Bảo toàn bảng biểu (Markdown tables) và công thức toán học ($...$ và $$...$$).
    7. Trượt gối đầu thông minh (Sliding Window Overlap) luôn ngắt tại ranh giới kết câu hoặc dòng mới.
    """

    FORMAL_CHAPTER_REGEX = re.compile(
        r"^\s*(Chương\s+[0-9IVXLCDM]+(?:[:\.\-]\s*[^\n\r]+|\s+[A-ZÀ-ỸĐ][^\n\r]{2,90}|$)|"
        r"Chapter\s+[0-9IVXLCDM]+(?:[:\.\-]\s*[^\n\r]+|\s+[A-Z][^\n\r]{2,90}|$)|"
        r"Bài\s+[0-9IVXLCDM]+(?:[:\.\-]\s*[^\n\r]+|\s+[A-ZÀ-ỸĐ][^\n\r]{2,90}|$)|"
        r"Phần\s+[0-9IVXLCDM]+(?:[:\.\-]\s*[^\n\r]+|\s+[A-ZÀ-ỸĐ][^\n\r]{2,90}|$)|"
        r"Part\s+[0-9IVXLCDM]+(?:[:\.\-]\s*[^\n\r]+|\s+[A-Z][^\n\r]{2,90}|$)|"
        r"Module\s+[0-9IVXLCDM]+(?:[:\.\-]\s*[^\n\r]+|\s+[A-ZÀ-ỸĐ][^\n\r]{2,90}|$))",
        re.MULTILINE
    )

    SECTION_REGEX = re.compile(
        r"^\s*(?:Mục\s+[0-9]+[:\.\-\s]+[^\n\r]+|"
        r"Section\s+[0-9]+[:\.\-\s]+[^\n\r]+|"
        r"(?:I|II|III|IV|V|VI|VII|VIII|IX|X)[\.\:\-\s]+[A-ZÀ-Ỹ0-9][^\n\r]{2,80}|"
        r"[0-9]+[\.\:\-\s]+[A-ZÀ-Ỹ0-9][^\n\r]{2,80}|"
        r"#\s+[^\n\r]{3,80})",
        re.MULTILINE
    )

    @classmethod
    def _is_junk_chapter_title(cls, title: str) -> bool:
        """Loại bỏ các tiêu đề rác: số trang, mục lục, lời nói đầu, bìa sách, câu văn chứa số liệu MB/công thức"""
        if not title or len(title.strip()) < 3:
            return True
        s = title.strip()
        # Tiêu đề bắt đầu bằng chữ thường (VD: "module 4 = 1). Theo bảng trang...") -> câu nội dung, không phải đầu chương
        if s[0].islower():
            return True
        # Chứa dấu '=' (biểu thức toán), dấu ')' lạc (mảnh câu), hoặc chuỗi chấm mục lục
        if "=" in s or ("." * 4) in s:
            return True
        if ")" in s and "(" not in s:
            return True
        # Dạng bảng thông số / dung lượng (VD: "Chương 2 200 MB", "Chương 1 150 MB")
        if re.match(
            r"^(?:Chương|Chapter|Bài|Phần|Part|Module)\s+[0-9IVXLCDM]+\s+\d+(?:[.,]\d+)?\s*(?:MB|GB|KB|TB|B|ms|s|Hz|kHz|MHz|GHz|V|A|W|%|px|trang)\b",
            s,
            re.IGNORECASE,
        ):
            return True
        # Quá dài (> 115 ký tự) -> thường là cả câu văn mở đầu đoạn chứ không phải tên chương
        if len(s) > 115:
            return True
        # Số trang hoặc chuỗi rác kiểu "06 XIJÂN LÔI", "03500 Printed in China"
        if re.match(r"^\d+\s*[\w\W]{0,10}$", s):
            return True
        if re.match(r"^\d+\s+[A-Z0-9_\-\.]{1,10}$", s):
            return True
        if re.match(r"^\d{3,}\s+[A-Za-z]", s):
            return True
        # Tiểu mục sâu: 1.1, 1.2, 1.2.1, 2.3.4 (chỉ giữ chương/mục lớn)
        if re.match(r"^\d+\.\d+[\.\d]*\b", s):
            return True
        # Từ khóa rác / bìa sách / mục lục / thông tin bản quyền
        junk_kws = [
            "mục lục", "table of contents", "contents",
            "lời nói đầu", "lời mở đầu", "lời giới thiệu", "lời cảm ơn", "preface", "foreword",
            "nhà xuất bản", "ban biên soạn", "hội đồng biên soạn", "chịu trách nhiệm", "trình bày bìa",
            "tài liệu tham khảo", "phụ lục", "references", "appendix",
            "printed in", "版权页", "基本信息页"
        ]
        s_lower = s.lower()
        if any(kw in s_lower for kw in junk_kws):
            return True
        return False

    @classmethod
    def _is_table_of_contents_page(cls, text: str, page_num: int) -> bool:
        """
        Nhận diện trang Mục lục (Table of Contents) bằng các tiêu chí:
        1. Số lượng dòng chứa chuỗi dấu chấm nối (dot leaders) >= 3 dòng
        2. Chứa tiêu đề MỤC LỤC hoặc TABLE OF CONTENTS trong 15 trang đầu
        """
        if not text:
            return False
        # Tiêu chí 1: Phát hiện chuỗi dấu chấm kéo dài nối sang số trang
        dot_leader_matches = re.findall(r"(?:\.{4,}|_{4,}|\-{4,})\s*\d+", text)
        if len(dot_leader_matches) >= 3:
            return True
        # Tiêu chí 2: Tiêu đề Mục lục rõ ràng trong các trang đầu sách
        if page_num <= 15 and re.search(r"^\s*(?:MỤC\s*LỤC|Mục\s*lục|TABLE\s*OF\s*CONTENTS|CONTENTS)\b", text, re.MULTILINE | re.IGNORECASE):
            return True
        return False

    @classmethod
    def _is_front_matter_page(cls, text: str, page_num: int) -> bool:
        """
        Nhận diện các trang bìa, nhà xuất bản, lời mở đầu/lời cảm ơn phi học thuật
        """
        if page_num > 10 or not text:
            return False
        head_sample = text[:240].strip()
        head_front_pat = re.compile(
            r"^(?:LỜI NÓI ĐẦU|LỜI MỞ ĐẦU|LỜI GIỚI THIỆU|LỜI CẢM ƠN|PREFACE|FOREWORD|HỘI ĐỒNG BIÊN SOẠN|BAN CHỈ ĐẠO|版权页|基本信息页)\b",
            re.IGNORECASE | re.MULTILINE
        )
        if head_front_pat.search(head_sample) and len(text) < 4200:
            return True
        publishing_keywords = [
            r"NHÀ XUẤT BẢN", r"BAN BIÊN SOẠN", r"HỘI ĐỒNG BIÊN SOẠN", r"CHỊU TRÁCH NHIỆM XUẤT BẢN",
            r"BIÊN TẬP VIÊN", r"TRÌNH BÀY BÌA", r"MÃ SỐ SÁCH", r"BẢN QUYỀN THUỘC VỀ",
            r"LỜI NÓI ĐẦU", r"LỜI MỞ ĐẦU", r"LỜI GIỚI THIỆU", r"LỜI CẢM ƠN", r"PREFACE", r"FOREWORD",
            r"版权页", r"基本信息页", r"Printed in"
        ]
        pattern = re.compile(r"|".join(publishing_keywords), re.IGNORECASE)
        if pattern.search(text) and len(text) < 1800:
            return True
        return False

    @classmethod
    def _is_table_row(cls, line: str) -> bool:
        """Kiểm tra một dòng có phải là dòng của bảng Markdown hay không"""
        s = line.strip()
        return s.startswith("|") and s.endswith("|") and s.count("|") >= 2

    @classmethod
    def _find_math_span_at(cls, text: str, pos: int) -> Tuple[bool, int, int]:
        """
        [SCRUM-99] Phát hiện toàn diện công thức toán học (Toán, Lý, Hóa) bao trùm vị trí pos
        với thuật toán cục bộ O(1) hiệu năng cực cao thay vì quét toàn bộ xâu ký tự O(N).
        """
        text_len = len(text)
        if text_len == 0 or pos < 0 or pos >= text_len:
            return False, -1, -1

        # Cắt cửa sổ lân cận ±600 ký tự xung quanh pos để tăng tốc độ phân đoạn lên 400x
        w_start = max(0, pos - 600)
        w_end = min(text_len, pos + 600)
        sub = text[w_start:w_end]
        rel_pos = pos - w_start

        # 1. Quét các khối $$ ... $$
        for m in re.finditer(r"(?<!\\)\$\$.*?(?<!\\)\$\$", sub, re.DOTALL):
            if m.start() <= rel_pos < m.end():
                return True, w_start + m.start(), w_start + m.end()

        # 2. Quét các khối \[ ... \]
        for m in re.finditer(r"\\\[.*?\\\]", sub, re.DOTALL):
            if m.start() <= rel_pos < m.end():
                return True, w_start + m.start(), w_start + m.end()

        # 3. Quét các khối \( ... \)
        for m in re.finditer(r"\\\(.*?\\\)", sub, re.DOTALL):
            if m.start() <= rel_pos < m.end():
                return True, w_start + m.start(), w_start + m.end()

        # 4. Quét các công thức inline $ ... $ (không phải $$)
        for m in re.finditer(r"(?<![\$\\])\$(?!\$).*?(?<![\$\\])\$", sub):
            if m.start() <= rel_pos < m.end():
                return True, w_start + m.start(), w_start + m.end()

        return False, -1, -1

    @classmethod
    def _is_inside_math(cls, text: str, pos: int) -> bool:
        """Kiểm tra vị trí pos có nằm giữa bất kỳ công thức toán học nào hay không"""
        inside, _, _ = cls._find_math_span_at(text, pos)
        return inside

    @classmethod
    def _find_clean_boundary(cls, text: str, target_pos: int, window: int = 150, prefer_end: bool = True) -> int:
        """
        Tìm ranh giới ngắt câu sạch sẽ (không cắt giữa từ, giữa dòng bảng, giữa công thức LaTeX):
        - Ưu tiên 1: Bảo toàn nguyên vẹn dòng bảng biểu (| ... |)
        - Ưu tiên 2: Bảo toàn tuyệt đối công thức toán học LaTeX ($$, \\[, \\(, $) [SCRUM-99]
        - Ưu tiên 3: Kết thúc đoạn văn bản (\n\n)
        - Ưu tiên 4: Kết thúc câu (. ! ? ;)
        - Ưu tiên 5: Kết thúc dòng (\n)
        - Ưu tiên 6: Dấu cách gần nhất (khoảng trắng giữa các từ)
        """
        text_len = len(text)
        if target_pos >= text_len:
            return text_len
        if target_pos <= 0:
            return 0

        # 1. Bảo vệ nguyên khối bảng biểu Markdown (không cắt đôi bảng giữa các dòng)
        prev_nl = text.rfind("\n", 0, target_pos)
        next_nl = text.find("\n", target_pos)
        line_start = prev_nl + 1 if prev_nl != -1 else 0
        line_end = next_nl if next_nl != -1 else text_len
        current_line = text[line_start:line_end]

        if cls._is_table_row(current_line):
            t_start = line_start
            while t_start > 0:
                p_end = t_start - 1
                p_prev = text.rfind("\n", 0, p_end)
                p_start = p_prev + 1 if p_prev != -1 else 0
                if cls._is_table_row(text[p_start:p_end]):
                    t_start = p_start
                else:
                    break
            t_end = line_end + 1 if line_end < text_len else text_len
            while t_end < text_len:
                n_nl = text.find("\n", t_end)
                n_end = n_nl if n_nl != -1 else text_len
                if cls._is_table_row(text[t_end:n_end]):
                    t_end = n_end + 1 if n_nl != -1 else text_len
                else:
                    break
            if prefer_end and (t_end - target_pos) <= 500:
                return t_end
            if t_start > 0 and (target_pos - t_start) <= 750:
                return t_start
            if prefer_end and next_nl != -1 and (next_nl - target_pos) <= window:
                return next_nl + 1
            if line_start > 0:
                return line_start

        # 2. [SCRUM-99] Bảo vệ toàn vẹn công thức toán học LaTeX ($...$, $$...$$, \[...\], \(...\))
        inside_math, m_start, m_end = cls._find_math_span_at(text, target_pos)
        if inside_math:
            is_display_math = text[m_start:m_start + 2] in ("$$", r"\[")
            math_window = max(window, 380) if is_display_math else window
            if prefer_end and (m_end - target_pos) <= math_window:
                return m_end
            if m_start > 0:
                return m_start

        search_start = max(0, target_pos - window)
        search_end = min(text_len, target_pos + (window // 2 if not prefer_end else 0))
        region = text[search_start:search_end]

        def _protect_example_solution_pair(pos: int) -> int:
            head_slice = text[max(0, pos - 320):pos]
            tail_slice = text[pos:min(text_len, pos + 260)]
            if re.search(r"(?:^|\n)\s*(?:Lời\s*giải|Giải:|Hướng\s*dẫn\s*giải|Solution)\b", tail_slice, re.IGNORECASE):
                ex_matches = list(re.finditer(r"(?:^|\n)\s*(?:Ví\s*dụ|Example|Bài\s*tập)\s*\d*", head_slice, re.IGNORECASE))
                if ex_matches:
                    cand = max(0, pos - 320) + ex_matches[-1].start()
                    if cand > 0:
                        return cand
            return pos

        # 3. Tìm ngắt đoạn (\n\n)
        para_breaks = [m.end() for m in re.finditer(r"\n\s*\n", region)]
        if para_breaks:
            return _protect_example_solution_pair(search_start + para_breaks[-1])

        # 4. Tìm ngắt câu (. ! ? ;)
        sentence_breaks = [m.end() for m in re.finditer(r"[\.\!\?\;]\s+", region)]
        if sentence_breaks:
            return _protect_example_solution_pair(search_start + sentence_breaks[-1])

        # 5. Tìm ngắt dòng (\n)
        line_breaks = [m.end() for m in re.finditer(r"\n", region)]
        if line_breaks:
            return _protect_example_solution_pair(search_start + line_breaks[-1])

        # 6. Tìm khoảng trắng để tránh cắt giữa từ
        space_breaks = [m.end() for m in re.finditer(r"\s+", region)]
        if space_breaks:
            return search_start + space_breaks[-1]

        return target_pos

    @classmethod
    def _extract_first_substantive_line(cls, text: str, max_chars: int = 60) -> str:
        """Trích xuất tiêu đề hoặc dòng văn bản đầu tiên có ý nghĩa để làm tên mục"""
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        for line in lines:
            cleaned = re.sub(r"^[#\*\-\s\d\.\:\(\)]+", "", line).strip()
            if len(cleaned) >= 3:
                if len(cleaned) > max_chars:
                    return cleaned[:max_chars].rsplit(" ", 1)[0] + "..."
                return cleaned
        return "Nội dung học liệu"

    @classmethod
    def chunk_by_semantic_blocks(
        cls,
        pages: List[Dict[str, Any]],
        document_id: str,
        max_chunk_chars: int = 1500,
        min_chunk_chars: int = 150,
        overlap: int = 200
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Bóc tách text thành danh sách chunks ngữ nghĩa liền mạch liên trang và tổng hợp metadata các chương/mục thực tế.
        Trả về tuple: (chunks_list, chapters_metadata_list)
        Ném ra EmptyChunksException nếu không tạo được chunk nào.
        """
        if not pages:
            raise EmptyChunksException("Danh sách trang rỗng, không có dữ liệu văn bản để phân đoạn.")

        # Bước 1: Quét sơ bộ toàn bộ văn bản để quyết định chiến lược nhận diện chương/mục
        has_formal_chapters = False
        all_section_matches = []
        for p in pages:
            raw_text = (p.get("text") or "").strip()
            if not raw_text:
                continue
            formal_matches = cls.FORMAL_CHAPTER_REGEX.findall(raw_text)
            if formal_matches:
                has_formal_chapters = True
                break
            sec_matches = cls.SECTION_REGEX.findall(raw_text)
            if sec_matches:
                all_section_matches.extend(sec_matches)

        # [SCRUM-145] Trích xuất mục lục từ PDF Bookmarks (doc.get_toc()) nếu không có chương chuẩn
        toc_bookmarks = pages[0].get("toc_bookmarks", []) if pages else []
        valid_toc = [b for b in toc_bookmarks if not cls._is_junk_chapter_title(b.get("title", ""))] if toc_bookmarks else []
        top_toc = []
        if valid_toc:
            min_lvl = min(b.get("level", 1) for b in valid_toc)
            top_toc = [b for b in valid_toc if b.get("level", 1) <= min_lvl + 1]
            top_toc.sort(key=lambda x: x.get("page", 1))

        active_regex = cls.FORMAL_CHAPTER_REGEX if has_formal_chapters else (
            cls.SECTION_REGEX if len(all_section_matches) >= 1 else None
        )

        char_page_map = []  # [(start_char_idx, end_char_idx, page_number, current_chapter)]
        combined_text_list = []
        current_char_offset = 0

        detected_chapters: Dict[str, Dict[str, Any]] = {}
        # Đăng ký sẵn danh sách chương từ bookmarks nếu có
        if not has_formal_chapters and top_toc:
            for b in top_toc:
                b_title = b["title"]
                b_page = b.get("page", 1)
                if b_title not in detected_chapters:
                    detected_chapters[b_title] = {
                        "title": b_title,
                        "page_start": b_page,
                        "page_end": b_page
                    }

        current_chapter = ""
        non_empty_pages_count = 0

        for p_idx, p in enumerate(pages):
            page_num = p.get("page_number", 1)
            raw_text = (p.get("text") or "").strip()
            if not raw_text:
                continue

            # 1. Phát hiện và loại bỏ trang Mục Lục (Table of Contents) khỏi dữ liệu sinh câu hỏi
            if cls._is_table_of_contents_page(raw_text, page_num):
                for line in raw_text.split("\n"):
                    m = re.search(r"^(Chương\s+[0-9IVXLCDM]+[:\.\-\s]+[^\.\_\-]+).*?[\.\_\-]{3,}\s*(\d+)", line, re.IGNORECASE)
                    if m:
                        ch_title = re.sub(r"\s+", " ", m.group(1).strip())
                        from .parser import DocumentParser
                        ch_title = DocumentParser.convert_legacy_vietnamese_fonts(ch_title)
                        try:
                            ch_page = int(m.group(2))
                            if ch_title not in detected_chapters:
                                detected_chapters[ch_title] = {
                                    "title": ch_title,
                                    "page_start": ch_page,
                                    "page_end": ch_page
                                }
                        except Exception:
                            pass
                continue

            # 2. Bỏ qua trang Bìa, Lời nói đầu, Thông tin xuất bản phi học thuật
            if cls._is_front_matter_page(raw_text, page_num):
                continue

            non_empty_pages_count += 1
            page_len = len(raw_text)

            # Phát hiện tất cả các mục/tiêu đề xuất hiện trên trang hiện tại
            spans = []
            if active_regex:
                for m in active_regex.finditer(raw_text):
                    title = re.sub(r"^#+\s*", "", m.group().strip())
                    title = re.sub(r"\s+", " ", title).strip()
                    # Nếu title chỉ là "Chương 1" hoặc "CHƯƠNG II" đơn thuần (không có nội dung sau),
                    # lấy dòng kế tiếp trên cùng trang hoặc đầu trang kế tiếp nếu "Chương X" nằm cuối trang
                    if re.match(r"^(?:Chương|Chapter|Bài|Phần|Module)\s+[0-9IVXLCDM]+$", title, re.IGNORECASE):
                        after_text = raw_text[m.end():]
                        next_lines = [l.strip() for l in after_text.split("\n") if l.strip()]
                        if not next_lines and p_idx + 1 < len(pages):
                            nxt_page_txt = (pages[p_idx + 1].get("text") or "").strip()
                            next_lines = [l.strip() for l in nxt_page_txt.split("\n") if l.strip()]
                        if next_lines and len(next_lines[0]) < 110 and not next_lines[0].isdigit():
                            cand_line = next_lines[0]
                            if (
                                len(next_lines) > 1
                                and cand_line.isupper()
                                and next_lines[1].isupper()
                                and len(cand_line) + len(next_lines[1]) < 110
                                and not re.match(r"^(?:MỤC TIÊU|NỘI DUNG|I\.|1\.)", next_lines[1])
                            ):
                                cand_line = f"{cand_line} {next_lines[1]}"
                            title = f"{title}: {cand_line}"
                    elif re.match(r"^(?:Chương|Chapter|Bài|Phần|Module)\s+[0-9IVXLCDM]+\s+[A-ZÀ-ỸĐ]", title):
                        # Chuẩn hóa "Chương 2 ĐẢNG LÃNH ĐẠO..." -> "Chương 2: ĐẢNG LÃNH ĐẠO..."
                        title = re.sub(
                            r"^((?:Chương|Chapter|Bài|Phần|Module)\s+[0-9IVXLCDM]+)\s+",
                            r"\1: ",
                            title,
                            count=1,
                            flags=re.IGNORECASE,
                        )
                    try:
                        from .parser import DocumentParser
                    except ImportError:
                        try:
                            from doc_parser import DocumentParser
                        except ImportError:
                            from parser import DocumentParser
                    title = DocumentParser.convert_legacy_vietnamese_fonts(title)
                    if title and not cls._is_junk_chapter_title(title):
                        spans.append((m.start(), title))

            if spans:
                # Nếu trang bắt đầu trước span đầu tiên và chưa có current_chapter, dùng span đầu tiên
                if not current_chapter:
                    current_chapter = spans[0][1]

                last_pos = 0
                for start_idx, title in spans:
                    if start_idx > last_pos:
                        char_page_map.append((
                            current_char_offset + last_pos,
                            current_char_offset + start_idx,
                            page_num,
                            current_chapter
                        ))
                    current_chapter = title
                    last_pos = start_idx
                    if current_chapter not in detected_chapters:
                        detected_chapters[current_chapter] = {
                            "title": current_chapter,
                            "page_start": page_num,
                            "page_end": page_num
                        }
                    else:
                        detected_chapters[current_chapter]["page_end"] = max(
                            detected_chapters[current_chapter]["page_end"], page_num
                        )

                if last_pos < page_len:
                    char_page_map.append((
                        current_char_offset + last_pos,
                        current_char_offset + page_len,
                        page_num,
                        current_chapter
                    ))
            else:
                # Trang không có tiêu đề mới, kế thừa current_chapter hoặc tra cứu theo PDF Bookmarks TOC
                matching_bms = [b for b in top_toc if b.get("page", 1) <= page_num] if top_toc and not has_formal_chapters else []
                if matching_bms:
                    current_chapter = matching_bms[-1]["title"]
                elif not current_chapter:
                    first_summary = cls._extract_first_substantive_line(raw_text)
                    if len(pages) > 1:
                        current_chapter = f"Mục {non_empty_pages_count} (Trang {page_num}): {first_summary}"
                    else:
                        current_chapter = f"Mục 1: {first_summary}"

                if current_chapter not in detected_chapters:
                    detected_chapters[current_chapter] = {
                        "title": current_chapter,
                        "page_start": page_num,
                        "page_end": page_num
                    }
                else:
                    detected_chapters[current_chapter]["page_end"] = max(
                        detected_chapters[current_chapter]["page_end"], page_num
                    )

                char_page_map.append((
                    current_char_offset,
                    current_char_offset + page_len,
                    page_num,
                    current_chapter
                ))

            combined_text_list.append(raw_text)
            current_char_offset += page_len + 2  # Khoảng cách nối \n\n

        if not combined_text_list:
            raise EmptyChunksException("Tài liệu không có nội dung văn bản nào để tạo đoạn trích (các trang đều rỗng).")

        full_doc_text = "\n\n".join(combined_text_list)
        total_len = len(full_doc_text)

        # Hàm tra cứu số trang và chương/mục dựa trên offset ký tự
        def resolve_page_and_chapter(char_idx: int) -> Tuple[int, str]:
            for start_idx, end_idx, p_num, ch_title in char_page_map:
                if start_idx <= char_idx <= end_idx:
                    return p_num, ch_title
            if char_page_map:
                return char_page_map[-1][2], char_page_map[-1][3]
            return 1, current_chapter or "Nội dung tài liệu"

        # Tạo bản đồ ảnh theo số trang
        page_images_map: Dict[int, List[Dict[str, Any]]] = {
            p.get("page_number", idx + 1): p.get("images", [])
            for idx, p in enumerate(pages)
            if p.get("images")
        }

        # Bước 2: Cắt khối theo cửa sổ trượt liên tục (Continuous Sliding Window)
        chunks = []
        chunk_idx = 1
        curr_start = 0

        while curr_start < total_len:
            target_end = min(curr_start + max_chunk_chars, total_len)

            if target_end < total_len:
                actual_end = cls._find_clean_boundary(full_doc_text, target_end, window=150, prefer_end=True)
                if actual_end <= curr_start:
                    actual_end = target_end
            else:
                actual_end = total_len

            raw_chunk = full_doc_text[curr_start:actual_end].strip()

            if len(raw_chunk) >= min_chunk_chars:
                page_num, chunk_chapter = resolve_page_and_chapter(curr_start)
                chunks.append({
                    "chunk_id": f"{document_id}_c{chunk_idx:04d}",
                    "document_id": document_id,
                    "page_number": page_num,
                    "chapter": chunk_chapter,
                    "text": raw_chunk,
                    "char_count": len(raw_chunk),
                    "images": [],
                    "associated_images": [],
                })
                chunk_idx += 1

            if actual_end >= total_len:
                break

            # Tính điểm bắt đầu tiếp theo với overlap sạch
            next_start_candidate = max(curr_start + 1, actual_end - overlap)
            clean_next_start = cls._find_clean_boundary(full_doc_text, next_start_candidate, window=60, prefer_end=False)
            if clean_next_start <= curr_start or clean_next_start >= actual_end:
                clean_next_start = max(curr_start + 1, actual_end - overlap)

            curr_start = clean_next_start

        # Bước 3: Phục hồi nếu văn bản ngắn hơn min_chunk_chars
        if not chunks:
            if total_len >= 20:
                page_num, chunk_chapter = resolve_page_and_chapter(0)
                chunks.append({
                    "chunk_id": f"{document_id}_c0001",
                    "document_id": document_id,
                    "page_number": page_num,
                    "chapter": chunk_chapter,
                    "text": full_doc_text.strip(),
                    "char_count": len(full_doc_text.strip()),
                    "images": [],
                    "associated_images": [],
                })
            else:
                raise EmptyChunksException(
                    f"Tổng lượng ký tự trong tài liệu quá ít ({total_len} ký tự), không đủ điều kiện tối thiểu để tạo đoạn trích RAG."
                )

        cls.assign_images_to_chunks(chunks, page_images_map)

        # Bước 4: Chuẩn hóa siêu dữ liệu danh mục chương/mục
        chapters_metadata = []
        for idx, (ch_name, ch_info) in enumerate(detected_chapters.items()):
            t = ch_info["title"].strip()
            try:
                from .parser import DocumentParser
            except ImportError:
                try:
                    from doc_parser import DocumentParser
                except ImportError:
                    from parser import DocumentParser
            t = DocumentParser.convert_legacy_vietnamese_fonts(t)
            if cls._is_junk_chapter_title(t):
                continue
            chapters_metadata.append({
                "chapter_index": len(chapters_metadata) + 1,
                "title": t,
                "page_start": ch_info["page_start"],
                "page_end": ch_info["page_end"]
            })

        # Nếu tài liệu có các chương chính quy (Chương, Chapter, Phần, Bài), loại bỏ các mục fallback rác trước chương 1
        formal_chapters = [c for c in chapters_metadata if cls.FORMAL_CHAPTER_REGEX.search(c["title"])]
        if formal_chapters:
            # Nếu có chương trùng số thứ tự xuất hiện sớm bất thường (trước Chương 1 do câu giới thiệu), loại bỏ bản giả
            def _extract_ch_num(t_str: str) -> Optional[int]:
                m_n = re.match(r"^(?:Chương|Chapter|Bài|Phần|Module)\s+(\d+)\b", t_str.strip(), re.IGNORECASE)
                return int(m_n.group(1)) if m_n else None

            first_ch1_page = min(
                (c["page_start"] for c in formal_chapters if _extract_ch_num(c["title"]) == 1),
                default=None,
            )
            cleaned_formal = []
            for c in formal_chapters:
                num = _extract_ch_num(c["title"])
                if first_ch1_page is not None and num is not None and num > 1 and c["page_start"] < first_ch1_page:
                    continue
                cleaned_formal.append(c)
            if cleaned_formal:
                formal_chapters = cleaned_formal
            chapters_metadata = [
                {**c, "chapter_index": i + 1} for i, c in enumerate(formal_chapters)
            ]
        elif len(chapters_metadata) > 20:
            # Nếu tài liệu không có chữ "Chương" và có quá nhiều mục, cắt gọn tối đa 15 mục tiêu biểu
            chapters_metadata = [
                {**c, "chapter_index": i + 1} for i, c in enumerate(chapters_metadata[:15])
            ]

        if not chapters_metadata:
            first_line = cls._extract_first_substantive_line(full_doc_text)
            max_page = max((p.get("page_number", 1) for p in pages), default=1)
            chapters_metadata = [{
                "chapter_index": 1,
                "title": f"Mục 1: {first_line}",
                "page_start": 1,
                "page_end": max_page
            }]

        return chunks, chapters_metadata

    @staticmethod
    def assign_images_to_chunks(
        chunks: List[Dict[str, Any]],
        page_images_map: Dict[int, List[Dict[str, Any]]],
    ) -> None:
        """
        Gắn mỗi hình ảnh vào ĐÚNG 1 chunk phù hợp nhất trên trang của nó (khớp caption/nhãn trước,
        sau đó theo vị trí tương đối `page_pos_ratio`, hoặc rải đều), tuyệt đối tránh lặp nguyên chùm ảnh
        qua tất cả các chunk cùng trang.
        """
        for ch in chunks:
            ch["images"] = []
            ch["associated_images"] = []
        if not chunks or not page_images_map:
            return

        by_page: Dict[int, List[Dict[str, Any]]] = {}
        for ch in chunks:
            p_num = int(ch.get("page_number") or 1)
            by_page.setdefault(p_num, []).append(ch)

        for p_num, p_imgs in page_images_map.items():
            if not p_imgs:
                continue
            page_chunks = by_page.get(int(p_num))
            if not page_chunks:
                nearest_p = min(by_page.keys(), key=lambda k: abs(k - int(p_num)))
                page_chunks = by_page[nearest_p]
            n_ch = len(page_chunks)
            n_im = len(p_imgs)
            for im_idx, im in enumerate(p_imgs):
                cap = str(im.get("caption") or "").strip()
                target_chunk = None
                if cap and len(cap) >= 6:
                    cap_key = cap[:24].lower()
                    cap_re = re.compile(
                        rf"(?<!\d){re.escape(cap_key)}(?!\d)" if cap_key[-1].isdigit() else re.escape(cap_key)
                    )
                    for ch in page_chunks:
                        if cap_re.search(str(ch.get("text") or "").lower()):
                            target_chunk = ch
                            break
                if target_chunk is None:
                    pos_raw = im.get("page_pos_ratio")
                    if isinstance(pos_raw, (int, float)) and 0.0 <= float(pos_raw) <= 1.0:
                        c_idx = min(n_ch - 1, max(0, int(float(pos_raw) * n_ch)))
                    else:
                        c_idx = min(n_ch - 1, (im_idx * n_ch) // max(1, n_im))
                    target_chunk = page_chunks[c_idx]
                target_chunk["images"].append(im)
                target_chunk["associated_images"].append(im)
