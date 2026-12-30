"""
Quality Guard for QuizGen AI:
1. Stratified uniform chunk sampling across selected chapters (for > 25 questions)
2. Distinct batch context slicing so parallel LLM batches avoid repeating the same 10 chunks
3. Independent deterministic + SymPy numeric/format checks
4. Lightweight LLM AI Critic post-generation verification pass
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import defaultdict
from difflib import SequenceMatcher
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import sympy as sp
    from sympy.parsing.sympy_parser import (
        parse_expr,
        standard_transformations,
        implicit_multiplication_application,
    )
    HAS_SYMPY = True
except Exception:
    sp = None  # type: ignore
    HAS_SYMPY = False


def _chunk_id(c: Dict[str, Any]) -> str:
    return str(c.get("chunkId") or c.get("chunk_id") or c.get("id") or "")


def _chunk_text(c: Dict[str, Any]) -> str:
    return str(c.get("text") or c.get("textSnippet") or c.get("text_snippet") or "").strip()


def is_valid_academic_chunk(c: Dict[str, Any]) -> bool:
    txt = _chunk_text(c)
    if len(txt) < 35:
        return False
    if re.search(r"\.{5,}", txt):
        return False
    if re.search(r"^\s*MỤC\s*LỤC\b", txt, re.IGNORECASE):
        return False
    return True


def _matches_chapters(chunk_chapter: str, selected_chapters: List[str]) -> bool:
    if not selected_chapters:
        return True
    norm_sel = [s.strip().lower() for s in selected_chapters if s and s.strip()]
    if not norm_sel:
        return True
    if any("toàn bộ" in s for s in norm_sel):
        return True
    ch_low = (chunk_chapter or "").strip().lower()
    if not ch_low:
        return False
    return any(s in ch_low or ch_low in s for s in norm_sel)


def sample_chunks_uniformly(
    all_doc_chunks: List[Dict[str, Any]],
    selected_chapters: List[str],
    total_questions: int,
    rag_chunks: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Phân bổ đều chunk theo từng chương và dải trang khi sinh đề quy mô lớn (> 25 câu),
    kết hợp với các chunk top-relevance từ RAG để vừa trúng trọng tâm vừa phủ đều giáo trình.
    """
    target_k = min(60, max(28, total_questions)) if total_questions > 25 else max(10, min(20, total_questions))

    clean_doc = [c for c in (all_doc_chunks or []) if is_valid_academic_chunk(c)]
    matched_doc = [c for c in clean_doc if _matches_chapters(str(c.get("chapter") or ""), selected_chapters)]
    pool = matched_doc if matched_doc else clean_doc

    clean_rag = [c for c in (rag_chunks or []) if is_valid_academic_chunk(c)]
    if not pool and clean_rag:
        pool = clean_rag

    if not pool:
        return [], {"samplingMode": "empty", "sampledChaptersCount": 0, "sampledChunksCount": 0}

    # Nhóm theo chương (giữ thứ tự trang)
    by_chapter: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for c in pool:
        ch_key = str(c.get("chapter") or "Nội dung chung").strip() or "Nội dung chung"
        by_chapter[ch_key].append(c)

    for ch_key in by_chapter:
        by_chapter[ch_key].sort(
            key=lambda x: (int(x.get("pageNumber") or x.get("page_number") or 0), _chunk_id(x))
        )

    chapters_keys = list(by_chapter.keys())
    num_ch = max(1, len(chapters_keys))
    per_ch_quota = max(2, (target_k + num_ch - 1) // num_ch)

    # Lấy mẫu đều từ đầu -> giữa -> cuối mỗi chương, sau đó trộn xen kẽ vòng tròn (round-robin)
    per_ch_sampled: List[List[Dict[str, Any]]] = []
    for ch_key in chapters_keys:
        ch_list = by_chapter[ch_key]
        n = len(ch_list)
        if n <= per_ch_quota:
            per_ch_sampled.append(list(ch_list))
        else:
            step = (n - 1) / max(1, per_ch_quota - 1)
            idxs = sorted({min(n - 1, round(i * step)) for i in range(per_ch_quota)})
            per_ch_sampled.append([ch_list[idx] for idx in idxs])

    selected: List[Dict[str, Any]] = []
    seen_ids = set()

    # Ưu tiên giữ 40% đầu cho RAG hits có điểm liên quan cao nhất (nếu có), phần còn lại trải đều chương
    rag_cap = min(len(clean_rag), max(4, target_k // 3))
    for c in clean_rag[:rag_cap]:
        cid = _chunk_id(c) or _chunk_text(c)[:60]
        if cid not in seen_ids:
            seen_ids.add(cid)
            selected.append(c)

    max_len = max((len(lst) for lst in per_ch_sampled), default=0)
    for pos in range(max_len):
        for lst in per_ch_sampled:
            if pos < len(lst):
                cand = lst[pos]
                cid = _chunk_id(cand) or _chunk_text(cand)[:60]
                if cid not in seen_ids:
                    seen_ids.add(cid)
                    selected.append(cand)
                if len(selected) >= target_k:
                    break
        if len(selected) >= target_k:
            break

    return selected[:target_k], {
        "samplingMode": "stratified_uniform" if total_questions > 25 and len(pool) > 10 else "hybrid_rag",
        "sampledChaptersCount": len(chapters_keys),
        "sampledChunksCount": len(selected[:target_k]),
    }


def format_chunks_context(chunks: List[Dict[str, Any]], max_chars: int = 16000) -> str:
    parts: List[str] = []
    used = 0
    for i, c in enumerate(chunks):
        cid = _chunk_id(c) or f"chunk-{i+1}"
        page = c.get("page_number") or c.get("pageNumber", "?")
        ch = c.get("chapter") or ""
        head = f"[CHUNK_ID: {cid}] (Trang {page}" + (f" - {ch}" if ch else "") + ")"
        body = _chunk_text(c)
        block = f"{head}\n{body}"
        if used + len(block) > max_chars and parts:
            break
        parts.append(block)
        used += len(block) + 2
    return "\n\n".join(parts)


def build_batch_context_slices(
    chunks: List[Dict[str, Any]],
    num_batches: int,
    max_chars_per_batch: int = 14000,
) -> List[str]:
    """Chia cửa sổ chunk khác nhau cho từng batch song song để tránh trùng lặp câu hỏi."""
    if not chunks:
        return [""] * max(1, num_batches)
    if num_batches <= 1 or len(chunks) <= 6:
        shared = format_chunks_context(chunks, max_chars=max_chars_per_batch)
        return [shared] * max(1, num_batches)

    slices: List[str] = []
    for b in range(num_batches):
        primary = chunks[b::num_batches]
        secondary = [c for i, c in enumerate(chunks) if i % num_batches != b]
        ordered = primary + secondary
        slices.append(format_chunks_context(ordered, max_chars=max_chars_per_batch))
    return slices


def _try_parse_numeric(text: str) -> Optional[float]:
    """Đánh giá an toàn biểu thức số học đơn giản (vd '1/2', '0.5', '$\\frac{1}{2}$') bằng SymPy."""
    if not HAS_SYMPY or not text:
        return None
    clean = str(text).strip()
    clean = re.sub(r"(?:^\$+)|(?:\$+$)", "", clean).strip()
    clean = re.sub(r"^[A-Da-d][\.\)]\s*", "", clean)
    clean = re.sub(r"^(?:[A-Za-z_]+\s*=\s*)", "", clean).strip()
    if not clean or len(clean) > 40:
        return None
    # Chuyển \frac{a}{b}, \sqrt{a} cơ bản sang cú pháp Python/SymPy
    clean = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", clean)
    clean = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", clean)
    clean = clean.replace("\\cdot", "*").replace("\\times", "*").replace("^", "**")
    if re.search(r"[^0-9\+\-\*/\.\(\)\s\*a-zA-Z_]", clean):
        return None
    if not re.search(r"\d", clean):
        return None
    # Chỉ parse nếu chỉ toàn hằng số + pi/e/sqrt
    tokens = set(re.findall(r"[A-Za-z_]+", clean))
    if not tokens.issubset({"pi", "e", "sqrt"}):
        return None
    try:
        expr = parse_expr(
            clean,
            local_dict={"pi": sp.pi, "e": sp.E, "sqrt": sp.sqrt},
            transformations=(standard_transformations + (implicit_multiplication_application,)),
        )
        if expr.is_number and expr.is_real:
            return float(expr.evalf())
    except Exception:
        return None
    return None


def _count_unescaped_dollars(text: str) -> int:
    return len(re.findall(r"(?<!\\)\$", text or ""))


# Map từ ASCII control chars bị JSON parse nhầm (vd \tan -> TAB + an, \frac -> FF + rac, \beta -> BS + eta)
# Bắt buộc kèm (?![a-zA-Z]) để KHÔNG biến "\tany" thành "\tan" + "y" hay "\text..." sai ngữ cảnh
_CONTROL_CHAR_TO_LATEX_BS = [
    ("\t", "t", r"(?:an|anh|au|frac|exttt|extbf|extit|extrm|extsf|ext|heta|imes|o|op|riangle|ilde|wo)(?![a-zA-Z])"),
    ("\x0c", "f", r"(?:rac|orall|lat|rown)(?![a-zA-Z])"),
    ("\x08", "b", r"(?:eta|ar|inom|egin|ot|ullet|ig|oxed)(?![a-zA-Z])"),
    ("\r", "r", r"(?:ightarrow|ight|ho|angle|floor|ceil|m)(?![a-zA-Z])"),
    ("\n", "n", r"(?:eq|otin|eg|abla|mid)(?![a-zA-Z])"),
]


def repair_latex_control_chars(text: str) -> str:
    """Phục hồi các lệnh LaTeX bị biến thành ký tự điều khiển (\t, \f, \b, \r, \n) sau khi decode JSON."""
    if not text or not isinstance(text, str):
        return ""
    res = text
    for ctrl, letter, stems in _CONTROL_CHAR_TO_LATEX_BS:
        if ctrl in res:
            res = re.sub(
                rf"{re.escape(ctrl)}({stems})",
                lambda m, lt=letter: f"\\{lt}{m.group(1)}",
                res,
            )
    # Làm sạch TAB thừa còn sót trong câu chữ thông thường (vd "\tany" -> " any")
    if "\t" in res:
        res = re.sub(r"[ \t]*\t+[ \t]*", " ", res)
    # Khắc phục trường hợp literal "\tany" / "\t" dính chữ tiếng Anh phổ biến do JSON escape cũ (giữ nguyên "\to" trong LaTeX)
    res = re.sub(r"(^|[\s,(])\\t(any|and|he|his|hat|here|hat's)\b", r"\1\2", res)
    return res


def escape_raw_json_latex(raw_json: str) -> str:
    """Nhân đôi backslash cho lệnh LaTeX trong chuỗi JSON thô trước khi gọi json.loads."""
    if not raw_json:
        return raw_json
    s = re.sub(r'(?<!\\)\\(t(?:an|anh|au|frac|exttt|extbf|extit|extrm|extsf|ext|heta|imes|o|op|riangle|ilde))(?![a-zA-Z])', r'\\\\\1', raw_json)
    s = re.sub(r'(?<!\\)\\(f(?:rac|orall|lat))(?![a-zA-Z])', r'\\\\\1', s)
    s = re.sub(r'(?<!\\)\\(b(?:eta|ar|inom|egin|ot|ullet|oxed))(?![a-zA-Z])', r'\\\\\1', s)
    s = re.sub(r'(?<!\\)\\(r(?:ightarrow|ight|ho|angle|floor|ceil))(?![a-zA-Z])', r'\\\\\1', s)
    s = re.sub(r'(?<!\\)\\(n(?:eq|otin|eg|abla|mid))(?![a-zA-Z])', r'\\\\\1', s)
    s = re.sub(r'(?<!\\)\\(?!(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))', r'\\\\', s)
    return s


def repair_question_strings(obj: Any) -> Any:
    """Đệ quy phục hồi mọi chuỗi văn bản/LaTeX trong câu hỏi."""
    if isinstance(obj, str):
        return repair_latex_control_chars(obj)
    if isinstance(obj, list):
        return [repair_question_strings(x) for x in obj]
    if isinstance(obj, dict):
        return {k: repair_question_strings(v) for k, v in obj.items()}
    return obj


def run_deterministic_exam_checks(questions: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    """
    Kiểm tra độc lập không tốn token: phát hiện câu Fallback, lỗi đóng cặp LaTeX $,
    đáp án trùng giá trị toán học (SymPy), thiếu ý Đúng/Sai cân bằng hoặc trùng lặp đề bài.
    """
    flagged_count = 0
    seen_stems: List[Tuple[int, str]] = []

    for idx, q in enumerate(questions):
        issues: List[str] = []
        is_fallback = bool(q.get("isFallback") or q.get("is_fallback"))
        if is_fallback:
            issues.append("Câu hỏi dùng khung mẫu dự phòng do lỗi kết nối AI — bắt buộc rà soát/sinh lại")

        stem = str(q.get("question") or "").strip()
        q_type = str(q.get("questionType") or q.get("question_type") or "SINGLE_CHOICE").upper()

        # 1. Cân bằng dấu $ LaTeX
        if _count_unescaped_dollars(stem) % 2 != 0:
            issues.append("Đề bài có ký hiệu công thức '$' chưa đóng cặp hợp lệ")

        # 2. Trùng lặp đề bài giữa các câu
        norm_stem = re.sub(r"\s+", " ", stem.lower())
        if len(norm_stem) > 25 and q_type != "GROUP_PASSAGE":
            for prev_idx, prev_stem in seen_stems:
                if SequenceMatcher(None, norm_stem[:180], prev_stem[:180]).ratio() >= 0.86:
                    issues.append(f"Nội dung đề gần trùng với Câu {prev_idx + 1}")
                    break
            seen_stems.append((idx, norm_stem))

        # 3. Kiểm tra theo từng dạng câu hỏi
        if q_type in ("SINGLE_CHOICE", "MULTIPLE_RESPONSE", "GROUP_PASSAGE"):
            opts = q.get("options") or []
            if len(opts) < 2:
                issues.append("Thiếu phương án trả lời trắc nghiệm")
            else:
                num_vals: List[Tuple[str, float]] = []
                text_seen = set()
                for o in opts:
                    otxt = str(o.get("text") or "").strip()
                    olbl = str(o.get("label") or "")
                    if not otxt:
                        issues.append(f"Phương án {olbl} đang bị trống")
                        break
                    if _count_unescaped_dollars(otxt) % 2 != 0:
                        issues.append(f"Phương án {olbl} thiếu dấu đóng '$'")
                    low_t = re.sub(r"\s+", " ", otxt.lower())
                    if low_t in text_seen:
                        issues.append("Có 2 phương án trả lời giống hệt nhau")
                        break
                    text_seen.add(low_t)
                    val = _try_parse_numeric(otxt)
                    if val is not None:
                        for prev_lbl, prev_v in num_vals:
                            if abs(val - prev_v) < 1e-7:
                                issues.append(f"Phương án {prev_lbl} và {olbl} có giá trị số tương đương nhau")
                                break
                        num_vals.append((olbl, val))

        elif q_type == "TRUE_FALSE_GROUP":
            stmts = q.get("statements") or []
            if len(stmts) < 4:
                issues.append("Câu Đúng/Sai chuẩn 2025 chưa đủ 4 ý a, b, c, d")
            else:
                bools = [bool(s.get("isCorrect")) for s in stmts]
                if all(bools) or not any(bools):
                    issues.append("Cả 4 nhận định Đúng/Sai đang cùng Đúng hoặc cùng Sai")

        elif q_type == "SHORT_ANSWER":
            sa = str(q.get("shortAnswer") or q.get("short_answer") or "").strip()
            if not sa or sa.lower() in ("none", "null", "xem hướng dẫn giải"):
                issues.append("Thiếu đáp án số/từ chốt cho câu Trả lời ngắn")

        if issues:
            q["needsReview"] = True
            q["needs_review"] = True
            q["criticStatus"] = "fallback_warning" if is_fallback else "warning"
            q["critic_status"] = q["criticStatus"]
            q["criticNote"] = " • ".join(dict.fromkeys(issues))
            q["critic_note"] = q["criticNote"]
            flagged_count += 1
        else:
            q.setdefault("needsReview", False)
            q.setdefault("needs_review", False)
            q.setdefault("criticStatus", "pass")
            q.setdefault("critic_status", "pass")

    return questions, flagged_count


async def run_ai_critic_pass(
    questions: List[Dict[str, Any]],
    generate_fn: Callable[..., Any],
    parse_json_fn: Callable[[str], Dict[str, Any]],
    batch_size: int = 20,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Vòng phản biện độc lập sau khi sinh (AI Critic — Sparse Output): rà soát lại độ chính xác
    đáp án, phép tính và bẫy phương án nhiễu; chỉ trả các câu có lỗi hoặc lời giải sơ sài để tăng tốc.
    """
    questions, det_flagged = run_deterministic_exam_checks(questions)
    review_targets = [
        q for q in questions
        if not (q.get("isFallback") or q.get("is_fallback"))
    ]
    if not review_targets:
        return questions, {
            "criticEnabled": False,
            "criticPassedCount": sum(1 for q in questions if q.get("criticStatus") == "pass"),
            "criticFlaggedCount": det_flagged,
            "criticError": None,
        }

    sem = asyncio.Semaphore(5)
    critic_error: Optional[str] = None
    batches = [review_targets[i:i + batch_size] for i in range(0, len(review_targets), batch_size)]

    async def _review_batch(batch_qs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        compact_items = []
        for q in batch_qs:
            qt = str(q.get("questionType") or "SINGLE_CHOICE").upper()
            entry: Dict[str, Any] = {
                "id": q.get("id"),
                "type": qt,
                "bloom": q.get("bloomLevel"),
                "question": str(q.get("question") or "")[:650],
                "explanation": str(q.get("explanation") or "")[:1500],
            }
            if qt in ("SINGLE_CHOICE", "MULTIPLE_RESPONSE", "GROUP_PASSAGE"):
                entry["options"] = [{"id": o.get("id"), "label": o.get("label"), "text": str(o.get("text") or "")[:240]} for o in (q.get("options") or [])]
                entry["correctId"] = q.get("correctAnswerId")
                if q.get("correctAnswerIds"):
                    entry["correctAnswerIds"] = q.get("correctAnswerIds")
            elif qt == "TRUE_FALSE_GROUP":
                entry["statements"] = [{"label": s.get("label"), "text": str(s.get("text") or "")[:220], "isCorrect": s.get("isCorrect")} for s in (q.get("statements") or [])]
            elif qt == "MATCHING":
                entry["matchingPairs"] = q.get("matchingPairs") or q.get("matching_pairs") or []
            elif qt == "SHORT_ANSWER":
                entry["shortAnswer"] = q.get("shortAnswer")
            elif qt == "ESSAY":
                entry["sampleAnswer"] = str(q.get("sampleAnswer") or q.get("sample_answer") or "")[:1500]
                entry["essayRubric"] = q.get("essayRubric") or q.get("essay_rubric") or []
            if q.get("passageData"):
                entry["passageData"] = q.get("passageData")
            if q.get("sourceEvidence"):
                entry["sourceEvidence"] = str(q.get("sourceEvidence") or "")[:500]
            compact_items.append(entry)

        prompt = (
            "Bạn là Bậc thầy Khảo thí & Phản biện Lời giải Độc lập (Master Exam Solver & Critic).\n"
            "Nhiệm vụ kép cho từng câu hỏi dưới đây:\n"
            "1) Tự giải lại độc lập để kiểm tra đáp án (với trắc nghiệm: `correctId`; với trả lời ngắn: `shortAnswer`; với Đúng/Sai: `statements.isCorrect`; với Tự luận `ESSAY`: đối chiếu `sampleAnswer` + `essayRubric`). CHỈ đặt verdict = 'warning' nếu SAI kiến thức, SAI tính toán, thiếu dữ kiện, có >= 2 phương án đúng/trùng nhau, hoặc với ESSAY thiếu hẳn `sampleAnswer`/`essayRubric` hợp lệ.\n"
            "2) Kiểm tra chất lượng lời giải (`explanation`, hoặc `sampleAnswer` đối với ESSAY): nếu lời giải còn sơ sài hoặc chung chung kiểu 'Căn cứ theo tài liệu...' (nhưng kiến thức câu hỏi vẫn đúng), hãy viết lại trường 'improvedExplanation' đầy đủ hơn; nếu là ESSAY đã có `sampleAnswer` & `essayRubric` đầy đủ, KHÔNG gắn 'warning' chỉ vì thiếu `explanation` riêng.\n"
            "Nếu câu hỏi, đáp án và lời giải đều chuẩn xác, HÃY BỎ QUA câu đó (KHÔNG đưa vào mảng `reviews`). Nếu tất cả đều chuẩn xác, trả `{\"reviews\": []}`.\n"
            'Trả về JSON: {"reviews": [{"id": "...", "verdict": "pass"|"warning", "note": "...", "improvedExplanation": "..."}]}\n\n'
            f"DANH SÁCH CÂU HỎI CẦN PHẢN BIỆN:\n{json.dumps(compact_items, ensure_ascii=False)}"
        )
        async with sem:
            resp = await asyncio.to_thread(
                generate_fn,
                contents=[{"role": "user", "parts": [prompt]}],
                generation_config={"response_mime_type": "application/json"},
            )
        parsed = parse_json_fn(resp.text)
        return parsed.get("reviews", []) if isinstance(parsed, dict) else []

    results = await asyncio.gather(*[_review_batch(b) for b in batches], return_exceptions=True)
    reviews_by_id: Dict[str, Dict[str, Any]] = {}
    for res in results:
        if isinstance(res, Exception):
            critic_error = str(res)
            continue
        if isinstance(res, list):
            for rv in res:
                if isinstance(rv, dict) and rv.get("id"):
                    reviews_by_id[str(rv["id"])] = rv

    for q in questions:
        qid = str(q.get("id") or "")
        rv = reviews_by_id.get(qid)
        if not rv:
            continue
        verdict = str(rv.get("verdict") or "pass").strip().lower()
        note = str(rv.get("note") or "").strip()
        improved_exp = repair_latex_control_chars(str(rv.get("improvedExplanation") or "").strip())
        if improved_exp and len(improved_exp) >= 25 and verdict == "pass":
            q["explanation"] = improved_exp
        if verdict in ("warning", "fail") and note:
            prev_note = str(q.get("criticNote") or "").strip()
            combined = f"{prev_note} • {note}" if prev_note else f"Phản biện AI: {note}"
            q["needsReview"] = True
            q["needs_review"] = True
            q["criticStatus"] = "warning" if q.get("criticStatus") != "fallback_warning" else "fallback_warning"
            q["critic_status"] = q["criticStatus"]
            q["criticNote"] = combined
            q["critic_note"] = combined

    flagged_total = sum(1 for q in questions if q.get("needsReview"))
    passed_total = len(questions) - flagged_total
    return questions, {
        "criticEnabled": (critic_error is None and len(batches) > 0) or len(reviews_by_id) > 0,
        "criticPassedCount": passed_total,
        "criticFlaggedCount": flagged_total,
        "criticError": critic_error,
    }
