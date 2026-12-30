import re
from typing import Any, Dict, List, Tuple


def is_junk_chapter_title(title: str) -> bool:
    """Loại bỏ các tiêu đề rác: số trang, mục lục, lời nói đầu, bìa sách, câu văn chứa số liệu MB/công thức"""
    if not title or len(title.strip()) < 3:
        return True
    s = title.strip()
    if s[0].islower():
        return True
    if "=" in s or ("." * 4) in s:
        return True
    if ")" in s and "(" not in s:
        return True
    if re.match(
        r"^(?:Chương|Chapter|Bài|Phần|Part|Module)\s+[0-9IVXLCDM]+\s+\d+(?:[.,]\d+)?\s*(?:MB|GB|KB|TB|B|ms|s|Hz|kHz|MHz|GHz|V|A|W|%|px|trang)\b",
        s,
        re.IGNORECASE,
    ):
        return True
    if len(s) > 115:
        return True
    if re.match(r"^\d+\s*[\w\W]{0,10}$", s):
        return True
    if re.match(r"^\d+\s+[A-Z0-9_\-\.]{1,10}$", s):
        return True
    if re.match(r"^\d{3,}\s+[A-Za-z]", s):
        return True
    if re.match(r"^\d+\.\d+[\.\d]*\b", s):
        return True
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


def is_table_of_contents_page(text: str, page_num: int) -> bool:
    """Nhận diện trang Mục lục (Table of Contents)."""
    if not text:
        return False
    dot_leader_matches = re.findall(r"(?:\.{4,}|_{4,}|\-{4,})\s*\d+", text)
    if len(dot_leader_matches) >= 3:
        return True
    if page_num <= 15 and len(text) < 2600 and re.search(
        r"^\s*(?:MỤC\s*LỤC|TABLE\s*OF\s*CONTENTS|CONTENTS)\s*$",
        text,
        re.MULTILINE | re.IGNORECASE,
    ):
        return True
    return False


def is_front_matter_page(text: str, page_num: int) -> bool:
    """Nhận diện các trang bìa, nhà xuất bản, lời mở đầu/lời cảm ơn phi học thuật."""
    if page_num > 10 or not text:
        return False
    head_sample = text[:240].strip()
    head_front_pat = re.compile(
        r"^(?:LỜI NÓI ĐẦU|LỜI MỞ ĐẦU|LỜI GIỚI THIỆU|LỜI CẢM ƠN|PREFACE|FOREWORD|HỘI ĐỒNG BIÊN SOẠN|BAN CHỈ ĐẠO|版权页|基本信息页)\b",
        re.IGNORECASE | re.MULTILINE,
    )
    if head_front_pat.search(head_sample) and len(text) < 2600:
        return True
    publishing_keywords = [
        r"NHÀ XUẤT BẢN", r"BAN BIÊN SOẠN", r"HỘI ĐỒNG BIÊN SOẠN", r"CHỊU TRÁCH NHIỆM XUẤT BẢN",
        r"BIÊN TẬP VIÊN", r"TRÌNH BÀY BÌA", r"MÃ SỐ SÁCH", r"BẢN QUYỀN THUỘC VỀ",
        r"版权页", r"基本信息页", r"Printed in"
    ]
    pattern = re.compile(r"|".join(publishing_keywords), re.IGNORECASE)
    if pattern.search(text) and len(text) < 1200:
        return True
    return False


def is_table_row(line: str) -> bool:
    """Kiểm tra một dòng có phải là dòng của bảng Markdown hay không."""
    s = line.strip()
    return s.startswith("|") and s.endswith("|") and s.count("|") >= 2


def find_math_span_at(text: str, pos: int) -> Tuple[bool, int, int]:
    """Phát hiện công thức toán học (Toán, Lý, Hóa) bao trùm vị trí pos với cửa sổ cục bộ O(1)."""
    text_len = len(text)
    if text_len == 0 or pos < 0 or pos >= text_len:
        return False, -1, -1

    w_start = max(0, pos - 600)
    w_end = min(text_len, pos + 600)
    sub = text[w_start:w_end]
    rel_pos = pos - w_start

    # Protect [HÌNH VẼ: ...] annotation tags from mid-tag splits
    for m in re.finditer(r"\[HÌNH VẼ:[^\]]*\]", sub):
        if m.start() <= rel_pos < m.end():
            return True, w_start + m.start(), w_start + m.end()

    for m in re.finditer(r"(?<!\\)\$\$.*?(?<!\\)\$\$", sub, re.DOTALL):
        if m.start() <= rel_pos < m.end():
            return True, w_start + m.start(), w_start + m.end()
    for m in re.finditer(r"\\\[.*?\\\]", sub, re.DOTALL):
        if m.start() <= rel_pos < m.end():
            return True, w_start + m.start(), w_start + m.end()
    for m in re.finditer(r"\\\(.*?\\\)", sub, re.DOTALL):
        if m.start() <= rel_pos < m.end():
            return True, w_start + m.start(), w_start + m.end()
    for m in re.finditer(r"(?<![\$\\])\$(?!\$)[^\$\n]{1,300}(?<![\$\\])\$", sub):
        if m.start() <= rel_pos < m.end():
            return True, w_start + m.start(), w_start + m.end()

    return False, -1, -1


def find_clean_boundary(text: str, target_pos: int, window: int = 150, prefer_end: bool = True) -> int:
    """Tìm ranh giới ngắt câu sạch (bảo toàn bảng Markdown, công thức LaTeX, cặp Ví dụ - Lời giải)."""
    text_len = len(text)
    if target_pos >= text_len:
        return text_len
    if target_pos <= 0:
        return 0

    prev_nl = text.rfind("\n", 0, target_pos)
    next_nl = text.find("\n", target_pos)
    line_start = prev_nl + 1 if prev_nl != -1 else 0
    line_end = next_nl if next_nl != -1 else text_len
    current_line = text[line_start:line_end]

    if is_table_row(current_line):
        t_start = line_start
        while t_start > 0:
            p_end = t_start - 1
            p_prev = text.rfind("\n", 0, p_end)
            p_start = p_prev + 1 if p_prev != -1 else 0
            if is_table_row(text[p_start:p_end]):
                t_start = p_start
            else:
                break
        t_end = line_end + 1 if line_end < text_len else text_len
        while t_end < text_len:
            n_nl = text.find("\n", t_end)
            n_end = n_nl if n_nl != -1 else text_len
            if is_table_row(text[t_end:n_end]):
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

    inside_math, m_start, m_end = find_math_span_at(text, target_pos)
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

    para_breaks = [m.end() for m in re.finditer(r"\n\s*\n", region)]
    if para_breaks:
        return _protect_example_solution_pair(search_start + para_breaks[-1])
    sentence_breaks = [m.end() for m in re.finditer(r"[\.\!\?\;]\s+", region)]
    if sentence_breaks:
        return _protect_example_solution_pair(search_start + sentence_breaks[-1])
    line_breaks = [m.end() for m in re.finditer(r"\n", region)]
    if line_breaks:
        return _protect_example_solution_pair(search_start + line_breaks[-1])
    space_breaks = [m.end() for m in re.finditer(r"\s+", region)]
    if space_breaks:
        return search_start + space_breaks[-1]
    return target_pos


def extract_first_substantive_line(text: str, max_chars: int = 60) -> str:
    """Trích xuất tiêu đề hoặc dòng văn bản đầu tiên có ý nghĩa để làm tên mục."""
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    for line in lines:
        cleaned = re.sub(r"^[#\*\-\s\d\.\:\(\)]+", "", line).strip()
        if len(cleaned) >= 3:
            if len(cleaned) > max_chars:
                return cleaned[:max_chars].rsplit(" ", 1)[0] + "..."
            return cleaned
    return "Nội dung học liệu"


def assign_images_to_chunks(
    chunks: List[Dict[str, Any]],
    page_images_map: Dict[int, List[Dict[str, Any]]],
) -> None:
    """Gắn mỗi hình ảnh vào ĐÚNG 1 chunk phù hợp nhất trên trang của nó."""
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
        p_int = int(p_num)
        page_chunks = by_page.get(p_int)
        if not page_chunks:
            earlier_pages = [k for k in by_page.keys() if k <= p_int]
            nearest_p = max(earlier_pages) if earlier_pages else min(by_page.keys(), key=lambda k: abs(k - p_int))
            page_chunks = by_page[nearest_p]
        n_ch = len(page_chunks)
        n_im = len(p_imgs)
        for im_idx, im in enumerate(p_imgs):
            cap = str(im.get("caption") or "").strip()
            target_chunk = None
            if cap and len(cap) >= 6:
                cap_key = cap[:36].lower()
                cap_re = re.compile(
                    rf"(?<!\d){re.escape(cap_key)}(?!\d)" if cap_key[-1].isdigit() else re.escape(cap_key)
                )
                for ch in page_chunks:
                    if cap_re.search(str(ch.get("text") or "").lower()):
                        target_chunk = ch
                        break
                if target_chunk is None:
                    # Chunk ngữ nghĩa có thể kéo dài qua nhiều trang -> tìm thẻ [HÌNH VẼ: ...] trên toàn bộ chunks
                    for ch in chunks:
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
