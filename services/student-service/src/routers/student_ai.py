import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import StudentAiMessageDB

router = APIRouter(prefix="/student/ai", tags=["StudentAI"])

# Rate limit: 30 requests / hour / student (free tier protection)
_RATE_BUCKETS: Dict[str, List[float]] = {}
MAX_REQ_PER_HOUR = 30


def _check_rate_limit(email: str) -> None:
    now = time.time()
    cutoff = now - 3600.0
    bucket = [ts for ts in _RATE_BUCKETS.get(email, []) if ts > cutoff]
    if len(bucket) >= MAX_REQ_PER_HOUR:
        raise HTTPException(
            status_code=429,
            detail="Bạn đã hỏi Quanta Student AI khá nhiều trong 1 giờ qua (tối đa 30 lượt/giờ). Hãy nghỉ một lát rồi tiếp tục ôn tập nhé!",
        )
    bucket.append(now)
    _RATE_BUCKETS[email] = bucket


def _load_gemini_key() -> str:
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_KEY"):
        val = (os.getenv(env_name) or "").strip()
        if val:
            return val
    return ""


class StudentChatReq(BaseModel):
    student_email: str
    message: str
    assignment_id: Optional[str] = None
    question_id: Optional[str] = None
    question_context: Optional[str] = None


@router.get("/history")
def get_student_ai_history(student_email: str = Query(...), limit: int = Query(60), db: Session = Depends(get_db)):
    rows = db.execute(
        select(StudentAiMessageDB)
        .filter_by(student_email=student_email.strip().lower())
        .order_by(desc(StudentAiMessageDB.created_at), desc(StudentAiMessageDB.id))
        .limit(max(1, min(120, limit)))
    ).scalars().all()
    rows.reverse()
    messages = []
    for r in rows:
        va = None
        if r.visual_aid_json:
            try:
                va = json.loads(r.visual_aid_json)
            except Exception:
                va = None
        vn_dt = (r.created_at.replace(tzinfo=timezone.utc) + timedelta(hours=7)) if r.created_at else None
        messages.append({
            "id": r.id,
            "role": r.role,
            "content": r.content,
            "visualAid": va,
            "timestamp": vn_dt.strftime("%H:%M") if vn_dt else "",
        })
    return {"status": "success", "messages": messages}


@router.delete("/history")
def clear_student_ai_history(student_email: str = Query(...), db: Session = Depends(get_db)):
    db.execute(delete(StudentAiMessageDB).where(StudentAiMessageDB.student_email == student_email.strip().lower()))
    db.commit()
    return {"status": "success"}


@router.post("/chat")
async def student_ai_chat(req: StudentChatReq, db: Session = Depends(get_db)):
    clean_email = req.student_email.strip().lower()
    clean_msg = (req.message or "").strip()
    if not clean_msg:
        raise HTTPException(status_code=400, detail="Vui lòng nhập câu hỏi cần Quanta giải thích.")

    _check_rate_limit(clean_email)

    recent = db.execute(
        select(StudentAiMessageDB)
        .filter_by(student_email=clean_email)
        .order_by(desc(StudentAiMessageDB.created_at), desc(StudentAiMessageDB.id))
        .limit(6)
    ).scalars().all()
    recent.reverse()

    system_prompt = (
        "Bạn là **Quanta Student AI** — gia sư AI miễn phí dành riêng cho Học sinh / Sinh viên trên QuizGen AI.\n"
        "QUY TẮC TUYỆT ĐỐI:\n"
        "1. CHỈ thực hiện **Hỏi – Đáp, giảng giải kiến thức, phân tích từng bước** giúp học sinh hiểu bản chất.\n"
        "2. KHÔNG có quyền can thiệp hệ thống, KHÔNG tạo đề, KHÔNG sửa dữ liệu, KHÔNG đóng vai Admin hay Giảng viên.\n"
        "3. Trả lời bằng tiếng Việt rõ ràng, thân thiện, đầy đủ ý (dùng Markdown và công thức LaTeX `$...$` nếu là Toán/Lý/Hóa).\n"
        "4. Luôn trình bày trọn vẹn câu trả lời, không bỏ dở giữa chừng.\n"
    )
    if req.question_context:
        system_prompt += f"\nNgữ cảnh câu hỏi HS/SV đang xem:\n{req.question_context[:1500]}\n"

    reply_text = ""
    api_key = _load_gemini_key()
    if api_key:
        contents = []
        for m in recent:
            contents.append({"role": "user" if m.role == "user" else "model", "parts": [{"text": m.content}]})
        contents.append({"role": "user", "parts": [{"text": clean_msg}]})

        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.4,
                "maxOutputTokens": 4096,
                "thinkingConfig": {"thinkingBudget": 0},
            },
        }
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    cands = data.get("candidates") or []
                    if cands:
                        parts = (cands[0].get("content") or {}).get("parts") or []
                        reply_text = "".join(str(p.get("text") or "") for p in parts).strip()
        except Exception:
            reply_text = ""

    if not reply_text:
        reply_text = (
            f"Quanta Student đã ghi nhận câu hỏi của bạn: *\"{clean_msg[:140]}\"*.\n\n"
            "Để giải quyết dạng bài này hiệu quả:\n"
            "1. **Xác định dữ kiện đề bài** và từ khóa chính trong câu hỏi.\n"
            "2. **Loại trừ các phương án nhiễu** không khớp điều kiện.\n"
            "3. **Đối chiếu lại kiến thức trọng tâm** (bạn có thể bấm **Hỏi Quanta câu này** trong phần Xem lại câu sai để mình phân tích sâu hơn)."
        )

    visual_aid = None
    if req.question_id or req.question_context:
        steps = [line.strip("-•* ").strip() for line in reply_text.splitlines() if line.strip()][:4]
        visual_aid = {
            "type": "write_step_hint",
            "questionId": req.question_id or "",
            "steps": steps,
        }

    u_row = StudentAiMessageDB(
        student_email=clean_email,
        assignment_id=req.assignment_id,
        question_id=req.question_id,
        role="user",
        content=clean_msg,
    )
    a_row = StudentAiMessageDB(
        student_email=clean_email,
        assignment_id=req.assignment_id,
        question_id=req.question_id,
        role="assistant",
        content=reply_text,
        visual_aid_json=json.dumps(visual_aid, ensure_ascii=False) if visual_aid else None,
    )
    db.add(u_row)
    db.add(a_row)
    db.commit()
    db.refresh(a_row)

    vn_now = (a_row.created_at.replace(tzinfo=timezone.utc) + timedelta(hours=7)) if a_row.created_at else (datetime.now(timezone.utc) + timedelta(hours=7))
    return {
        "status": "success",
        "id": a_row.id,
        "reply": reply_text,
        "visualAid": visual_aid,
        "timestamp": vn_now.strftime("%H:%M"),
    }
