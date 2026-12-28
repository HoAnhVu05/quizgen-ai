"""Quanta AI parser riêng cho Kênh học tập: đọc file đề thi có sẵn (.docx/.pdf/.txt/ảnh)
và nhận dạng tự động 7 dạng câu hỏi chuẩn QuizGen AI."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import re
import uuid
import zipfile
from typing import Any, Dict, List, Optional, Tuple

import httpx

try:
    from defusedxml import ElementTree as ET
except ImportError:
    import xml.etree.ElementTree as ET  # nosec B405

ALLOWED_EXAM_EXTS = {".docx", ".pdf", ".txt", ".md", ".png", ".jpg", ".jpeg", ".webp"}
MAX_UPLOAD_EXAM_BYTES = 15 * 1024 * 1024  # 15 MB

SUPPORTED_QUESTION_TYPES = (
    "SINGLE_CHOICE",
    "MULTI_CHOICE",
    "TRUE_FALSE",
    "FILL_BLANK",
    "MATCHING",
    "ORDERING",
    "ESSAY",
)


def _load_gemini_keys() -> List[str]:
    keys: List[str] = []
    raw_multi = (os.getenv("GEMINI_API_KEYS") or "").strip()
    if raw_multi:
        for k in raw_multi.split(","):
            ks = k.strip()
            if ks and ks not in keys:
                keys.append(ks)
    single = (os.getenv("GEMINI_API_KEY") or "").strip()
    if single and single not in keys:
        keys.append(single)
    return keys


def _extract_docx_text(raw_bytes: bytes) -> str:
    """Trích xuất văn bản & bảng từ .docx bằng stdlib zipfile + defusedxml/ElementTree an toàn."""
    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    lines: List[str] = []
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        if "word/document.xml" not in zf.namelist():
            raise ValueError("Tệp .docx không hợp lệ (thiếu word/document.xml).")
        xml_bytes = zf.read("word/document.xml")
        xml_lower = xml_bytes.lower()
        if b"<!doctype" in xml_lower or b"<!entity" in xml_lower:
            raise ValueError("Tệp .docx chứa khai báo XML không an toàn.")
        root = ET.fromstring(xml_bytes)
        body = root.find(f"{w_ns}body")
        if body is None:
            return ""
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
                line = "".join(p_parts).strip()
                if line:
                    lines.append(line)
            elif child.tag == f"{w_ns}tbl":
                for row in child.findall(f".//{w_ns}tr"):
                    cells: List[str] = []
                    for tc in row.findall(f".//{w_ns}tc"):
                        cell_txt = " ".join(
                            (t.text or "").strip() for t in tc.findall(f".//{w_ns}t") if (t.text or "").strip()
                        ).strip()
                        if cell_txt:
                            cells.append(cell_txt)
                    if cells:
                        lines.append(" | ".join(cells))
    return "\n".join(lines)


def _extract_plain_text(raw_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1258", "latin-1"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def _mime_for_ext(ext: str) -> str:
    return {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }.get(ext, "application/octet-stream")


def _build_parser_prompt(file_name: str, extracted_text: Optional[str]) -> str:
    text_block = (
        f"\nNỘI DUNG ĐỀ THI TRÍCH XUẤT TỪ FILE '{file_name}':\n---\n{extracted_text[:60000]}\n---\n"
        if extracted_text
        else f"\nHãy đọc trực tiếp đề thi trong tệp đính kèm '{file_name}'.\n"
    )
    return (
        "Bạn là Quanta AI chuyên quét và số hóa ĐỀ THI CÓ SẴN do Giảng viên tự soạn.\n"
        "NHIỆM VỤ: Trích xuất NGUYÊN VĂN tất cả câu hỏi có trong đề thi (TUYỆT ĐỐI KHÔNG tự bịa thêm câu hỏi mới) "
        "và phân loại chính xác từng câu vào đúng 1 trong 7 loại chuẩn sau:\n"
        "1. SINGLE_CHOICE: Trắc nghiệm chọn 1 đáp án đúng (A, B, C, D...).\n"
        "2. MULTI_CHOICE: Trắc nghiệm chọn nhiều đáp án đúng.\n"
        "3. TRUE_FALSE: Câu hỏi Đúng/Sai.\n"
        "4. FILL_BLANK: Câu hỏi điền vào chỗ trống (___).\n"
        "5. MATCHING: Câu hỏi ghép đôi / nối cột A - B.\n"
        "6. ORDERING: Câu hỏi sắp xếp đúng thứ tự các bước/sự kiện.\n"
        "7. ESSAY: Câu hỏi tự luận / bài tập trình bày lời giải.\n\n"
        "QUY TẮC CHUẨN HÓA:\n"
        "- Nếu file có đánh dấu đáp án đúng (bảng đáp án cuối đề, chữ in đậm/gạch chân/[ĐÁNH DẤU: ...], tô màu), hãy gán đúng đáp án; nếu không tìm thấy đáp án thì đặt needsAnswerReview=true.\n"
        "- Giữ nguyên nội dung câu hỏi và chuẩn hóa công thức toán sang LaTeX ($...$) nếu có.\n"
        "- Trả về JSON thuần theo đúng schema:\n"
        "{\n"
        '  "detectedTitle": "Tên đề thi trích xuất được (hoặc tên file)",\n'
        '  "questions": [\n'
        "    {\n"
        '      "questionType": "SINGLE_CHOICE|MULTI_CHOICE|TRUE_FALSE|FILL_BLANK|MATCHING|ORDERING|ESSAY",\n'
        '      "question": "Nội dung câu hỏi",\n'
        '      "sectionTitle": "Tên phần nếu có (VD: PHẦN I: TRẮC NGHIỆM)",\n'
        '      "maxScore": 1.0,\n'
        '      "options": [{"id": "opt-a", "label": "A", "text": "..."}],\n'
        '      "correctAnswerId": "opt-a",\n'
        '      "correctAnswerIds": ["opt-a"],\n'
        '      "correctAnswers": ["đáp án điền khuyết"],\n'
        '      "matchingPairs": [{"id": "pair-1", "leftText": "...", "rightText": "..."}],\n'
        '      "orderingItems": ["Bước 1", "Bước 2"],\n'
        '      "sampleAnswer": "Lời giải mẫu nếu là ESSAY",\n'
        '      "explanation": "Giải thích nếu có",\n'
        '      "needsAnswerReview": false\n'
        "    }\n"
        "  ]\n"
        "}\n"
        f"{text_block}"
    )


def _strip_json_fences(raw: str) -> str:
    s = (raw or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s*```$", "", s)
    return s.strip()


def _normalize_parsed_questions(raw_questions: Any) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    normalized: List[Dict[str, Any]] = []
    type_summary: Dict[str, int] = {}
    if not isinstance(raw_questions, list):
        return normalized, type_summary

    for idx, q in enumerate(raw_questions, 1):
        if not isinstance(q, dict):
            continue
        q_text = str(q.get("question") or q.get("question_text") or "").strip()
        if not q_text:
            continue
        raw_type = str(q.get("questionType") or q.get("question_type") or "SINGLE_CHOICE").strip().upper()
        q_type = raw_type if raw_type in SUPPORTED_QUESTION_TYPES else "SINGLE_CHOICE"

        raw_opts = q.get("options") if isinstance(q.get("options"), list) else []
        opts: List[Dict[str, str]] = []
        for o_i, opt in enumerate(raw_opts):
            if isinstance(opt, dict):
                oid = str(opt.get("id") or f"opt-{chr(97 + o_i)}")
                lbl = str(opt.get("label") or chr(65 + o_i))
                txt = str(opt.get("text") or "").strip()
            else:
                oid = f"opt-{chr(97 + o_i)}"
                lbl = chr(65 + o_i)
                txt = str(opt).strip()
            if txt:
                opts.append({"id": oid, "label": lbl, "text": txt})

        if q_type == "TRUE_FALSE" and not opts:
            opts = [
                {"id": "opt-a", "label": "A", "text": "Đúng"},
                {"id": "opt-b", "label": "B", "text": "Sai"},
            ]

        correct_id = str(q.get("correctAnswerId") or q.get("correct_answer_id") or "").strip()
        if not correct_id and opts and q_type in ("SINGLE_CHOICE", "TRUE_FALSE"):
            correct_id = opts[0]["id"]
            needs_review = True
        else:
            needs_review = bool(q.get("needsAnswerReview", False))

        max_score_val = 1.0
        try:
            ms = float(q.get("maxScore") or 1.0)
            if ms > 0:
                max_score_val = round(ms, 2)
        except (TypeError, ValueError):
            pass

        item: Dict[str, Any] = {
            "id": f"upq-{uuid.uuid4().hex[:8]}-{idx}",
            "questionType": q_type,
            "question": q_text,
            "sectionTitle": str(q.get("sectionTitle") or "").strip(),
            "maxScore": max_score_val,
            "options": opts,
            "correctAnswerId": correct_id,
            "correctAnswerIds": q.get("correctAnswerIds") if isinstance(q.get("correctAnswerIds"), list) else ([correct_id] if correct_id else []),
            "correctAnswers": q.get("correctAnswers") if isinstance(q.get("correctAnswers"), list) else [],
            "matchingPairs": q.get("matchingPairs") if isinstance(q.get("matchingPairs"), list) else [],
            "orderingItems": q.get("orderingItems") if isinstance(q.get("orderingItems"), list) else [],
            "sampleAnswer": str(q.get("sampleAnswer") or "").strip(),
            "explanation": str(q.get("explanation") or "").strip(),
            "needsAnswerReview": needs_review,
            "bloomLevel": "Thông hiểu",
        }
        normalized.append(item)
        type_summary[q_type] = type_summary.get(q_type, 0) + 1

    return normalized, type_summary


async def parse_uploaded_exam_file(file_name: str, raw_bytes: bytes) -> Dict[str, Any]:
    """Quét file đề thi có sẵn và dùng Quanta AI nhận dạng loại câu hỏi."""
    ext = os.path.splitext(file_name or "")[1].lower()
    if ext not in ALLOWED_EXAM_EXTS:
        raise ValueError(f"Định dạng '{ext or 'không rõ'}' chưa được hỗ trợ. Vui lòng chọn .docx, .pdf, .txt hoặc ảnh đề thi.")
    if not raw_bytes:
        raise ValueError("Tệp tải lên bị rỗng.")
    if len(raw_bytes) > MAX_UPLOAD_EXAM_BYTES:
        raise ValueError("Dung lượng tệp vượt quá giới hạn 15MB.")

    keys = _load_gemini_keys()
    if not keys:
        raise RuntimeError("Thiếu cấu hình GEMINI_API_KEY cho student-service để Quanta quét đề thi.")

    parts: List[Dict[str, Any]] = []
    extracted_text: Optional[str] = None
    if ext == ".docx":
        extracted_text = await asyncio.to_thread(_extract_docx_text, raw_bytes)
        if not extracted_text.strip():
            raise ValueError("Không đọc được nội dung chữ trong tệp .docx này.")
        parts.append({"text": _build_parser_prompt(file_name, extracted_text)})
    elif ext in (".txt", ".md"):
        extracted_text = await asyncio.to_thread(_extract_plain_text, raw_bytes)
        if not extracted_text.strip():
            raise ValueError("Tệp văn bản không có nội dung.")
        parts.append({"text": _build_parser_prompt(file_name, extracted_text)})
    else:
        encoded_b64 = await asyncio.to_thread(lambda b: base64.b64encode(b).decode("ascii"), raw_bytes)
        parts.append({"text": _build_parser_prompt(file_name, None)})
        parts.append({
            "inline_data": {
                "mime_type": _mime_for_ext(ext),
                "data": encoded_b64,
            }
        })

    model_name = (os.getenv("AI_MODEL") or "gemini-2.5-flash").strip()
    last_err = ""
    async with httpx.AsyncClient(timeout=httpx.Timeout(90.0, connect=10.0)) as client:
        for key in keys:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
            body = {
                "contents": [{"role": "user", "parts": parts}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            }
            try:
                resp = await client.post(url, json=body)
                if resp.status_code in (429, 503):
                    last_err = f"HTTP {resp.status_code}"
                    continue
                if resp.status_code >= 400:
                    last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
                    continue
                raw_json = resp.json()
                cands = raw_json.get("candidates") or []
                if not cands:
                    last_err = "AI không trả về kết quả."
                    continue
                txt = "".join(str(p.get("text") or "") for p in (cands[0].get("content") or {}).get("parts") or [])
                parsed = json.loads(_strip_json_fences(txt))
                questions, type_summary = _normalize_parsed_questions(parsed.get("questions"))
                if not questions:
                    raise ValueError("Quanta chưa nhận dạng được câu hỏi nào trong tệp đề thi này.")
                detected_title = str(parsed.get("detectedTitle") or "").strip() or os.path.splitext(file_name)[0]
                return {
                    "detectedTitle": detected_title,
                    "questions": questions,
                    "questionCount": len(questions),
                    "typeSummary": type_summary,
                }
            except ValueError:
                raise
            except Exception as exc:
                last_err = str(exc)

    raise RuntimeError(f"Quanta AI tạm thời không thể quét đề thi ({last_err or 'Lỗi kết nối'}).")
