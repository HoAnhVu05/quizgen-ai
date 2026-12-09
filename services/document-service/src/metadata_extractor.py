# -*- coding: utf-8 -*-
"""
AI Textbook Metadata Extractor
Reads the cover/opening pages + filename of an uploaded textbook and classifies:
- subject (Môn học / Chuyên đề)
- major (Ngành học)
- faculty (Khoa / Bộ môn)
- university (Trường / Học viện / NXB)
- author (Tác giả / Nhóm biên soạn)
- academicLevel (Bậc đào tạo)
Uses Gemini Flash JSON mode with multi-key rotation and deterministic heuristic fallback.
"""

import json
import logging
import re
from typing import Dict, List, Optional

import httpx

from .ocr_helper import _load_gemini_keys

logger = logging.getLogger("document-service.metadata")

_JUNK_VALUES = {"", "null", "none", "n/a", "unknown", "không rõ", "chưa rõ", "chưa xác định"}

_SUBJECT_MAJOR_RULES = [
    (
        ["operating system", "hệ điều hành", "cấu trúc dữ liệu", "thuật toán", "lập trình", "cơ sở dữ liệu", "database", "mạng máy tính", "trí tuệ nhân tạo", "machine learning", "công nghệ phần mềm", "python", "java", "c++", "an toàn thông tin"],
        "Công nghệ thông tin",
        "Khoa Công nghệ Thông tin",
    ),
    (
        ["đại số", "giải tích", "toán cao cấp", "xác suất thống kê", "không gian vector", "linear algebra", "calculus", "ma trận"],
        "Toán ứng dụng & Khoa học cơ bản",
        "Khoa Khoa học Cơ bản",
    ),
    (
        ["tư tưởng hồ chí minh", "triết học", "mác - lênin", "lịch sử đảng", "chủ nghĩa xã hội", "kinh tế chính trị", "llct"],
        "Lý luận chính trị",
        "Khoa Lý luận Chính trị",
    ),
    (
        ["kinh tế", "kinhte", "kinh te", "quản trị kinh doanh", "quantri", "marketing", "tài chính", "taichinh", "tai chinh", "kế toán", "ketoan", "ke toan", "ngân hàng", "thương mại"],
        "Kinh tế & Kế toán - Tài chính",
        "Khoa Kinh tế - Quản trị",
    ),
    (
        ["tiếng anh", "english", "ielts", "toeic", "ngôn ngữ"],
        "Ngôn ngữ Anh",
        "Khoa Ngoại ngữ",
    ),
    (
        ["cơ khí", "điện tử", "tự động hóa", "xây dựng", "giao thông", "logistics", "vận tải", "hàng hải"],
        "Kỹ thuật & Công nghệ",
        "Khoa Kỹ thuật - Giao thông",
    ),
]


def _clean_val(val: Optional[str], max_len: int = 150) -> str:
    if not val:
        return ""
    s = re.sub(r"\s+", " ", str(val)).strip(" \t\r\n-–—:;.,\"'")
    if s.lower() in _JUNK_VALUES:
        return ""
    return s[:max_len]


_GARBAGE_UNI_PHRASES = (
    "dành cho",
    "của học viện",
    "là điều",
    "nên chỉ",
    "và cao đẳng",
    "cao đẳng",
    "trên cả nước",
    "thiết kế vào",
    "ngành ",
    "phương pháp",
    "mô hình",
    "nhằm ",
    "sinh viên",
    "có nhiều",
    "tính độc lập",
    "khai phá",
    "cần thiết",
    "khảo thí",
    "chuẩn hóa",
    "chương trình",
    "giáo trình",
    "bài giảng",
    "tài liệu",
    "học phần",
    "môn học",
    "đại cương",
)


def is_valid_university(val: Optional[str]) -> bool:
    s = _clean_val(val, 180)
    if not s or len(s) < 3 or len(s) > 90:
        return False
    if re.match(r"^(đại học|học viện|trường)\s", s):
        return False
    low = s.lower()
    if re.match(r"^(?:trường\s+)?đại\s+học\s+(?:và|của|cho|là|trong|theo|trên|nên|các|một|những|năm|tại|với|để)\b", low):
        return False
    if any(p in low for p in _GARBAGE_UNI_PHRASES):
        return False
    if re.search(r"\s+(của|và|nên|đã|vào|cho|tại|theo|như|là)$", low):
        return False
    if len(s.split()) > 14:
        return False
    return True


def _heuristic_extract_metadata(filename: str, sample_text: str) -> Dict[str, str]:
    combined = f"{filename}\n{sample_text[:5000]}"
    lower = combined.lower()

    university = ""
    uni_patterns = [
        r"(?:^|\n)\s*(Trường\s+Đại\s+học\s+[A-ZÀ-ỸĐ][^\n,;|().]{2,70})",
        r"(?:^|\n)\s*(TRƯỜNG\s+ĐẠI\s+HỌC\s+[^\n,;|().]{2,70})",
        r"(?:^|\n)\s*(Học\s+viện\s+[A-ZÀ-ỸĐ][^\n,;|().]{2,60})",
        r"(?:^|\n)\s*(University\s+of\s+[A-Z][^\n,;|().]{2,60})",
        r"([A-Z][A-Za-zÀ-Ỹà-ỹ\s]{2,45}\s+University)",
    ]
    for pat in uni_patterns:
        m = re.search(pat, combined)
        if m:
            candidate = _clean_val(m.group(1), 180)
            if is_valid_university(candidate):
                university = candidate
                break
    if not university and ("uth" in lower or "giao thông vận tải" in lower):
        university = "Trường ĐH Giao thông Vận tải TP.HCM (UTH)"

    faculty = ""
    fac_match = re.search(
        r"(?:^|\n)\s*(Khoa\s+(?!học\b)[A-ZÀ-ỸĐ][^\n,;|().]{2,55})",
        combined,
    )
    if fac_match:
        faculty = _clean_val(fac_match.group(1), 140)

    major = ""
    maj_match = re.search(
        r"(?:^|\n)[ \t]*Ngành(?:[ \t]+đào[ \t]+tạo)?[ \t]*[:：]?[ \t]*([^\n,;|().]{3,55})",
        combined,
        re.IGNORECASE,
    )
    if maj_match:
        major = _clean_val(maj_match.group(1), 140)

    author = ""
    auth_match = re.search(
        r"(?:Tác\s*giả|Biên\s*soạn|Chủ\s*biên|Giảng\s*viên(?:\s*biên\s*soạn)?|Author[s]?)\s*[:：]\s*([^\n;|]{3,80})",
        combined,
        re.IGNORECASE,
    )
    if auth_match:
        author = _clean_val(auth_match.group(1), 100)

    for keywords, default_major, default_faculty in _SUBJECT_MAJOR_RULES:
        if any(kw in lower for kw in keywords):
            if not major:
                major = default_major
            if not faculty:
                faculty = default_faculty
            break

    base_name = re.sub(r"\.[a-z0-9]{2,5}$", "", filename or "", flags=re.IGNORECASE)
    base_name = re.sub(r"[_-]+", " ", base_name).strip()
    subject = _clean_val(base_name, 140)

    academic_level = "Đại học"
    if any(k in lower for k in ["thạc sĩ", "tiến sĩ", "cao học", "sau đại học", "graduate"]):
        academic_level = "Sau đại học"
    elif any(k in lower for k in ["cao đẳng"]):
        academic_level = "Cao đẳng"

    return {
        "subject": subject,
        "major": major or "Đa ngành / Đại cương",
        "faculty": faculty,
        "university": university,
        "author": author,
        "academicLevel": academic_level,
    }


def extract_textbook_metadata_with_ai(
    filename: str,
    sample_text: str,
    current_author: Optional[str] = None,
) -> Dict[str, str]:
    """
    Analyze textbook filename + opening pages with Gemini Flash (JSON mode)
    and fall back to deterministic academic heuristics when offline or rate-limited.
    """
    heuristic = _heuristic_extract_metadata(filename, sample_text)
    keys: List[str] = _load_gemini_keys()
    snippet = (sample_text or "")[:6000].strip()

    if not keys or not snippet:
        return heuristic

    prompt = (
        "Bạn là chuyên gia phân loại học liệu đại học. Dựa vào tên tệp và nội dung các trang đầu của giáo trình dưới đây, "
        "hãy trích xuất chính xác metadata học thuật dưới dạng JSON thuần.\n"
        f"Tên tệp: {filename}\n"
        f"Tác giả người tải ghi nhận (nếu có): {current_author or ''}\n\n"
        "Trả về ĐÚNG object JSON với các khóa:\n"
        "{\n"
        '  "subject": "Tên môn học / chuyên đề chính (ngắn gọn, tiếng Việt có dấu chuẩn)",\n'
        '  "major": "Ngành học phù hợp nhất (VD: Công nghệ thông tin, Toán ứng dụng, Kinh tế, Lý luận chính trị...)",\n'
        '  "faculty": "Tên Khoa / Bộ môn nếu thấy trong giáo trình hoặc suy luận hợp lý (VD: Khoa Công nghệ Thông tin)",\n'
        '  "university": "Tên Trường đại học / Học viện / Nhà xuất bản ghi trên bìa/tài liệu (nếu không thấy rõ để chuỗi rỗng)",\n'
        '  "author": "Tên tác giả / chủ biên ghi trong giáo trình (nếu không thấy để chuỗi rỗng)",\n'
        '  "academicLevel": "Đại học | Sau đại học | Cao đẳng | Tài liệu tham khảo"\n'
        "}\n\n"
        "--- NỘI DUNG TRANG ĐẦU GIÁO TRÌNH ---\n"
        f"{snippet}"
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    for key in keys[:4]:
        try:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.5-flash:generateContent?key={key}"
            )
            with httpx.Client(timeout=18.0) as client:
                resp = client.post(url, json=payload)
            if resp.status_code != 200:
                logger.warning(f"[MetadataAI] Gemini HTTP {resp.status_code}")
                continue
            data = resp.json()
            raw_text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
            ).strip()
            if not raw_text:
                continue
            raw_text = re.sub(r"^```(?:json)?[ \t\r\n]*", "", raw_text, flags=re.IGNORECASE)
            raw_text = re.sub(r"[ \t\r\n]*```$", "", raw_text).strip()
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                continue

            ai_uni = _clean_val(parsed.get("university"), 180)
            return {
                "subject": _clean_val(parsed.get("subject"), 140) or heuristic["subject"],
                "major": _clean_val(parsed.get("major"), 140) or heuristic["major"],
                "faculty": _clean_val(parsed.get("faculty"), 140) or heuristic["faculty"],
                "university": (ai_uni if is_valid_university(ai_uni) else "") or heuristic["university"],
                "author": _clean_val(parsed.get("author"), 100) or heuristic["author"],
                "academicLevel": _clean_val(parsed.get("academicLevel"), 60) or heuristic["academicLevel"],
            }
        except Exception as exc:
            logger.warning(f"[MetadataAI] Fallback after error: {exc}")

    return heuristic
