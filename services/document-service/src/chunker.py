import bisect
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from . import chunker_helpers as _helpers
except ImportError:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
    import chunker_helpers as _helpers


class EmptyChunksException(Exception):
    """Ngoại lệ ném ra khi quá trình phân đoạn tài liệu không tạo ra bất kỳ chunk hợp lệ nào"""
    pass


def _convert_legacy_vn_fonts(text: str) -> str:
    try:
        from .parser import DocumentParser
    except ImportError:
        try:
            from doc_parser import DocumentParser
        except ImportError:
            from parser import DocumentParser
    return DocumentParser.convert_legacy_vietnamese_fonts(text)


class TextChunker:
    """
    Bộ phân đoạn ngữ nghĩa học thuật nâng cao (Enhanced Academic Semantic Chunker):
    1. Nhận diện chương mục tự động (Chương / Bài / Phần / Chapter / Module).
    2. Nếu không có chương chuẩn, tự động trích xuất đề mục phân đoạn.
    3. Nối liền mạch văn bản liên trang với ánh xạ số trang chuẩn xác.
    4. Bảo toàn bảng biểu (Markdown tables) và công thức toán học ($...$ và $$...$$).
    5. Trượt gối đầu thông minh luôn ngắt tại ranh giới kết câu hoặc dòng mới.
    """

    FORMAL_CHAPTER_REGEX = re.compile(
        r"^\s*(?:Chương|Chapter|Bài|Phần|Part|Module)\s+[0-9IVXLCDM]+(?:[:\.\-]\s*[^\n\r]+|\s+[^\n\r]{2,90}|$)",
        re.MULTILINE | re.IGNORECASE
    )

    SECTION_REGEX = re.compile(
        r"^\s*(?:Mục\s+[0-9]+[:\.\-\s]+[^\n\r]+|"
        r"Section\s+[0-9]+[:\.\-\s]+[^\n\r]+|"
        r"(?:I|II|III|IV|V|VI|VII|VIII|IX|X)[\.\:\-\s]+[A-ZÀ-Ỹ0-9][^\n\r]{2,80}|"
        r"[0-9]+[\.\:\-\s]+[A-ZÀ-Ỹ0-9][^\n\r]{2,80}|"
        r"#\s+[^\n\r]{3,80})",
        re.MULTILINE | re.IGNORECASE
    )

    @classmethod
    def _is_junk_chapter_title(cls, title: str) -> bool:
        return _helpers.is_junk_chapter_title(title)

    @classmethod
    def _is_table_of_contents_page(cls, text: str, page_num: int) -> bool:
        return _helpers.is_table_of_contents_page(text, page_num)

    @classmethod
    def _is_front_matter_page(cls, text: str, page_num: int) -> bool:
        return _helpers.is_front_matter_page(text, page_num)

    @classmethod
    def _is_table_row(cls, line: str) -> bool:
        return _helpers.is_table_row(line)

    @classmethod
    def _find_math_span_at(cls, text: str, pos: int) -> Tuple[bool, int, int]:
        return _helpers.find_math_span_at(text, pos)

    @classmethod
    def _is_inside_math(cls, text: str, pos: int) -> bool:
        inside, _, _ = _helpers.find_math_span_at(text, pos)
        return inside

    @classmethod
    def _find_clean_boundary(cls, text: str, target_pos: int, window: int = 150, prefer_end: bool = True) -> int:
        return _helpers.find_clean_boundary(text, target_pos, window=window, prefer_end=prefer_end)

    @classmethod
    def _extract_first_substantive_line(cls, text: str, max_chars: int = 60) -> str:
        return _helpers.extract_first_substantive_line(text, max_chars=max_chars)

    @classmethod
    def chunk_by_semantic_blocks(
        cls,
        pages: List[Dict[str, Any]],
        document_id: str,
        max_chunk_chars: int = 1500,
        min_chunk_chars: int = 150,
        overlap: int = 200
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Bóc tách text thành danh sách chunks ngữ nghĩa liền mạch liên trang và tổng hợp metadata chương/mục."""
        if not pages:
            raise EmptyChunksException("Danh sách trang rỗng, không có dữ liệu văn bản để phân đoạn.")

        has_formal_chapters = False
        all_section_matches = []
        for p in pages:
            raw_text = (p.get("text") or "").strip()
            if not raw_text:
                continue
            if cls.FORMAL_CHAPTER_REGEX.findall(raw_text):
                has_formal_chapters = True
                break
            sec_matches = cls.SECTION_REGEX.findall(raw_text)
            if sec_matches:
                all_section_matches.extend(sec_matches)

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

        char_page_map = []
        combined_text_list = []
        current_char_offset = 0
        detected_chapters: Dict[str, Dict[str, Any]] = {}
        if not has_formal_chapters and top_toc:
            for b in top_toc:
                b_title = b["title"]
                b_page = b.get("page", 1)
                if b_title not in detected_chapters:
                    detected_chapters[b_title] = {"title": b_title, "page_start": b_page, "page_end": b_page}

        current_chapter = ""
        non_empty_pages_count = 0

        for p_idx, p in enumerate(pages):
            page_num = p.get("page_number", 1)
            raw_text = (p.get("text") or "").strip()
            if not raw_text:
                continue

            if cls._is_table_of_contents_page(raw_text, page_num):
                for line in raw_text.split("\n"):
                    m = re.search(r"^(Chương\s+[0-9IVXLCDM]+[:\.\-\s]+[^\.\_\-]+).*?[\.\_\-]{3,}\s*(\d+)", line, re.IGNORECASE)
                    if m:
                        ch_title = _convert_legacy_vn_fonts(re.sub(r"\s+", " ", m.group(1).strip()))
                        try:
                            ch_page = int(m.group(2))
                            if ch_title not in detected_chapters:
                                detected_chapters[ch_title] = {"title": ch_title, "page_start": ch_page, "page_end": ch_page}
                        except Exception:
                            pass
                continue

            if cls._is_front_matter_page(raw_text, page_num):
                continue

            non_empty_pages_count += 1
            page_len = len(raw_text)
            spans = []
            if active_regex:
                for m in active_regex.finditer(raw_text):
                    title = re.sub(r"\s+", " ", re.sub(r"^#+\s*", "", m.group().strip())).strip()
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
                    elif re.match(r"^(?:Chương|Chapter|Bài|Phần|Part|Module)\s+[0-9IVXLCDM]+\s+\S", title, re.IGNORECASE):
                        title = re.sub(
                            r"^((?:Chương|Chapter|Bài|Phần|Part|Module)\s+[0-9IVXLCDM]+)\s+",
                            r"\1: ",
                            title,
                            count=1,
                            flags=re.IGNORECASE,
                        )
                    title = _convert_legacy_vn_fonts(title)
                    if title and not cls._is_junk_chapter_title(title):
                        spans.append((m.start(), title))

            if spans:
                if not current_chapter:
                    current_chapter = spans[0][1]
                last_pos = 0
                for start_idx, title in spans:
                    if start_idx > last_pos:
                        char_page_map.append((current_char_offset + last_pos, current_char_offset + start_idx, page_num, current_chapter))
                    current_chapter = title
                    last_pos = start_idx
                    if current_chapter not in detected_chapters:
                        detected_chapters[current_chapter] = {"title": current_chapter, "page_start": page_num, "page_end": page_num}
                    else:
                        detected_chapters[current_chapter]["page_end"] = max(detected_chapters[current_chapter]["page_end"], page_num)
                if last_pos < page_len:
                    char_page_map.append((current_char_offset + last_pos, current_char_offset + page_len + 2, page_num, current_chapter))
            else:
                matching_bms = [b for b in top_toc if b.get("page", 1) <= page_num] if top_toc and not has_formal_chapters else []
                if matching_bms:
                    current_chapter = matching_bms[-1]["title"]
                elif not current_chapter:
                    first_summary = cls._extract_first_substantive_line(raw_text)
                    current_chapter = (
                        f"Mục {non_empty_pages_count} (Trang {page_num}): {first_summary}"
                        if len(pages) > 1
                        else f"Mục 1: {first_summary}"
                    )
                if current_chapter not in detected_chapters:
                    detected_chapters[current_chapter] = {"title": current_chapter, "page_start": page_num, "page_end": page_num}
                else:
                    detected_chapters[current_chapter]["page_end"] = max(detected_chapters[current_chapter]["page_end"], page_num)
                char_page_map.append((current_char_offset, current_char_offset + page_len + 2, page_num, current_chapter))

            combined_text_list.append(raw_text)
            current_char_offset += page_len + 2

        if not combined_text_list:
            raise EmptyChunksException("Tài liệu không có nội dung văn bản nào để tạo đoạn trích (các trang đều rỗng).")

        full_doc_text = "\n\n".join(combined_text_list)
        total_len = len(full_doc_text)

        map_starts = [entry[0] for entry in char_page_map]

        def resolve_page_and_chapter(char_idx: int) -> Tuple[int, str]:
            if not char_page_map:
                return 1, current_chapter or "Nội dung tài liệu"
            pos_i = bisect.bisect_right(map_starts, max(0, char_idx)) - 1
            if pos_i < 0:
                pos_i = 0
            if pos_i >= len(char_page_map):
                pos_i = len(char_page_map) - 1
            _, _, p_num, ch_title = char_page_map[pos_i]
            return p_num, ch_title

        page_images_map: Dict[int, List[Dict[str, Any]]] = {
            p.get("page_number", idx + 1): p.get("images", [])
            for idx, p in enumerate(pages)
            if p.get("images")
        }

        chunks = []
        chunk_idx = 1
        curr_start = 0
        prev_actual_end = 0
        while curr_start < total_len:
            target_end = min(curr_start + max_chunk_chars, total_len)
            if target_end < total_len:
                actual_end = cls._find_clean_boundary(full_doc_text, target_end, window=150, prefer_end=True)
                if actual_end <= curr_start:
                    actual_end = target_end
            else:
                actual_end = total_len

            raw_chunk = full_doc_text[curr_start:actual_end].strip()
            # Resolve chapter/page from the non-overlap body start so rewound overlap never mislabels Chapter N+1 as N
            label_anchor = min(total_len - 1, prev_actual_end) if (chunks and prev_actual_end < actual_end) else curr_start
            while label_anchor < actual_end and full_doc_text[label_anchor].isspace():
                label_anchor += 1
            if len(raw_chunk) >= min_chunk_chars:
                page_num, chunk_chapter = resolve_page_and_chapter(label_anchor)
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
            elif raw_chunk and chunks:
                # Merge short tail chunk into previous chunk on the same chapter instead of silently dropping it
                tail_p, tail_ch = resolve_page_and_chapter(label_anchor)
                if chunks[-1]["chapter"] == tail_ch:
                    merged_txt = (chunks[-1]["text"] + "\n\n" + raw_chunk).strip()
                    chunks[-1]["text"] = merged_txt
                    chunks[-1]["char_count"] = len(merged_txt)

            prev_actual_end = actual_end
            if actual_end >= total_len:
                break
            next_start_candidate = max(curr_start + 1, actual_end - overlap)
            clean_next_start = cls._find_clean_boundary(full_doc_text, next_start_candidate, window=60, prefer_end=False)
            if clean_next_start <= curr_start or clean_next_start >= actual_end:
                clean_next_start = max(curr_start + 1, actual_end - overlap)
            curr_start = clean_next_start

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

        chapters_metadata = []
        for ch_info in detected_chapters.values():
            t = _convert_legacy_vn_fonts(ch_info["title"].strip())
            if cls._is_junk_chapter_title(t):
                continue
            chapters_metadata.append({
                "chapter_index": len(chapters_metadata) + 1,
                "title": t,
                "page_start": ch_info["page_start"],
                "page_end": ch_info["page_end"]
            })

        formal_chapters = [c for c in chapters_metadata if cls.FORMAL_CHAPTER_REGEX.search(c["title"])]
        if formal_chapters:
            def _extract_ch_num(t_str: str) -> Optional[int]:
                m_n = re.match(r"^(?:Chương|Chapter|Bài|Phần|Module)\s+(\d+)\b", t_str.strip(), re.IGNORECASE)
                return int(m_n.group(1)) if m_n else None

            first_ch1_page = min(
                (c["page_start"] for c in formal_chapters if _extract_ch_num(c["title"]) == 1),
                default=None,
            )
            cleaned_formal = [
                c for c in formal_chapters
                if not (first_ch1_page is not None and (_extract_ch_num(c["title"]) or 0) > 1 and c["page_start"] < first_ch1_page)
            ]
            if cleaned_formal:
                formal_chapters = cleaned_formal
            chapters_metadata = [{**c, "chapter_index": i + 1} for i, c in enumerate(formal_chapters)]
        elif len(chapters_metadata) > 20:
            chapters_metadata = [{**c, "chapter_index": i + 1} for i, c in enumerate(chapters_metadata[:15])]

        if not chapters_metadata:
            first_line = cls._extract_first_substantive_line(full_doc_text)
            max_page = max((p.get("page_number", 1) for p in pages), default=1)
            chapters_metadata = [{"chapter_index": 1, "title": f"Mục 1: {first_line}", "page_start": 1, "page_end": max_page}]

        return chunks, chapters_metadata

    @staticmethod
    def assign_images_to_chunks(
        chunks: List[Dict[str, Any]],
        page_images_map: Dict[int, List[Dict[str, Any]]],
    ) -> None:
        _helpers.assign_images_to_chunks(chunks, page_images_map)
