import json
import os
from typing import Any, Dict, List
import httpx


def _load_gemini_keys() -> List[str]:
    keys: List[str] = []
    for env_name in ("GEMINI_API_KEYS", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_KEY"):
        raw = (os.getenv(env_name) or "").strip()
        if not raw:
            continue
        for part in raw.split(","):
            k = part.strip()
            if k and k not in keys:
                keys.append(k)
    return keys


def _format_rubric(question: Dict[str, Any]) -> str:
    rubric = question.get("essayRubric")
    if isinstance(rubric, list) and len(rubric) > 0:
        lines: List[str] = []
        for idx, item in enumerate(rubric, start=1):
            if isinstance(item, dict):
                step = str(item.get("step") or item.get("criterion") or "").strip()
                score = item.get("score")
                if step:
                    lines.append(f"{idx}. {step} (Điểm: {score if score is not None else 'theo tỷ lệ'})")
        if lines:
            return "\n".join(lines)
    return "Chấm theo mức độ đầy đủ, chính xác về mặt học thuật và logic lập luận so với đáp án mẫu."


def _fallback_essay_grade(student_answer: str, sample_answer: str) -> Dict[str, Any]:
    clean_ans = student_answer.strip()
    if not clean_ans:
        return {"ratio": 0.0, "is_correct": False, "feedback": "Thí sinh chưa nhập bài làm tự luận."}
    if len(clean_ans) < 15:
        return {
            "ratio": 0.2,
            "is_correct": False,
            "feedback": "Bài làm còn quá ngắn (AI tạm bận, điểm tạm tính 20% để Giảng viên đối chiếu).",
        }
    if sample_answer:
        sample_words = {w for w in sample_answer.lower().split() if len(w) >= 3}
        ans_words = {w for w in clean_ans.lower().split() if len(w) >= 3}
        overlap = len(sample_words & ans_words) / max(1, len(sample_words)) if sample_words else 0.5
        ratio = round(min(0.85, max(0.35, 0.35 + overlap * 0.6)), 2)
    else:
        ratio = 0.6
    return {
        "ratio": ratio,
        "is_correct": ratio >= 0.5,
        "feedback": f"AI tạm bận nên hệ thống tạm tính {int(ratio * 100)}% theo độ khớp nội dung; Giảng viên có thể đối chiếu lại.",
    }


def grade_essay_with_ai(question: Dict[str, Any], student_answer: str) -> Dict[str, Any]:
    """Chấm điểm câu tự luận ngay lập tức dựa trên tiêu chí (essayRubric) và đáp án mẫu của Giảng viên."""
    clean_ans = str(student_answer or "").strip()
    if not clean_ans:
        return {"ratio": 0.0, "is_correct": False, "feedback": "Thí sinh chưa nhập bài làm tự luận."}

    stem = str(question.get("content") or question.get("question") or "").strip()
    sample = str(question.get("sampleAnswer") or question.get("explanation") or "").strip()
    rubric_text = _format_rubric(question)

    keys = _load_gemini_keys()
    if not keys:
        return _fallback_essay_grade(clean_ans, sample)

    prompt = (
        "Bạn là Giám khảo AI chấm bài thi Tự luận đại học/THPT.\n"
        "Hãy chấm điểm bài làm của thí sinh DỰA TRÊN ĐÚNG TIÊU CHÍ (RUBRIC) và ĐÁP ÁN MẪU do Giảng viên cung cấp.\n"
        f"\n[ĐỀ BÀI]:\n{stem}\n"
        f"\n[TIÊU CHÍ CHẤM ĐIỂM CỦA GIẢNG VIÊN]:\n{rubric_text}\n"
        f"\n[ĐÁP ÁN MẪU / GỢI Ý]:\n{sample or '(Không có đáp án mẫu riêng, chấm theo rubric và kiến thức chuẩn)'}\n"
        f"\n[BÀI LÀM CỦA HỌC SINH / SINH VIÊN]:\n{clean_ans}\n"
        "\nHãy trả về JSON hợp lệ với đúng 2 trường:\n"
        '{"earnedRatio": <số thực từ 0.0 đến 1.0 thể hiện tỷ lệ điểm đạt được>, "feedback": "<nhận xét ngắn gọn 1-3 câu bằng tiếng Việt nêu rõ ý đã đạt và ý còn thiếu theo tiêu chí>"}'
    )

    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 512,
            "responseMimeType": "application/json",
        },
    }

    for api_key in keys[:4]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        try:
            resp = httpx.post(url, json=payload, timeout=18.0)
            if resp.status_code != 200:
                continue
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                continue
            parts = (candidates[0].get("content") or {}).get("parts") or []
            raw_text = "".join(str(p.get("text") or "") for p in parts).strip()
            if not raw_text:
                continue
            parsed = json.loads(raw_text)
            ratio = float(parsed.get("earnedRatio", 0.0))
            ratio = round(max(0.0, min(1.0, ratio)), 2)
            feedback = str(parsed.get("feedback") or "").strip() or f"AI chấm đạt {int(ratio * 100)}% theo tiêu chí Giảng viên."
            return {
                "ratio": ratio,
                "is_correct": ratio >= 0.5,
                "feedback": feedback,
            }
        except Exception:
            continue

    return _fallback_essay_grade(clean_ans, sample)
