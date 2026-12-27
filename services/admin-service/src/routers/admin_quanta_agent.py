# -*- coding: utf-8 -*-
"""Admin Quanta AI router facade (history & chat endpoints)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AdminCopilotMessageDB
from .admin_quanta_actions import (
    _execute_support_ticket_server_side,
    _normalize_admin_action_type,
    _validate_and_enrich_virtual_hand,
)
from .admin_quanta_community import _execute_community_server_side
from .admin_quanta_react import (
    MAX_AGENT_STEPS,
    _deterministic_virtual_hands_fallback,
    _run_admin_react_agent,
)
from .admin_quanta_tools import (
    _build_admin_tool_declarations,
    _json_safe,
    _read_json_list_safe,
    _tool_get_system_config_and_services,
    _tool_inspect_support_ticket_detail,
    _tool_lookup_admin_users,
    _tool_lookup_moderation_items,
    _tool_lookup_pending_orders,
    _tool_lookup_pipelines_and_exams,
    _tool_lookup_plans_and_vouchers,
    _tool_lookup_support_tickets,
)

router = APIRouter(prefix="/quanta", tags=["Admin Quanta AI"])


class AdminQuantaChatRequest(BaseModel):
    message: str
    admin_email: Optional[str] = "quizgen.ai.team@gmail.com"
    active_tab: Optional[str] = "overview"


@router.get("/history")
def get_admin_quanta_history(admin_email: str = Query("quizgen.ai.team@gmail.com"), limit: int = Query(80), db: Session = Depends(get_db)):
    rows = db.execute(select(AdminCopilotMessageDB).filter(AdminCopilotMessageDB.admin_email == admin_email.strip().lower()).order_by(desc(AdminCopilotMessageDB.created_at)).limit(max(1, min(150, limit)))).scalars().all()
    rows.reverse()
    messages = []
    for r in rows:
        actions, follow_ups = [], []
        try:
            if r.actions_json:
                actions = json.loads(r.actions_json)
        except Exception:
            pass
        try:
            if r.follow_ups_json:
                follow_ups = json.loads(r.follow_ups_json)
        except Exception:
            pass
        vn_dt = (r.created_at.replace(tzinfo=timezone.utc) + timedelta(hours=7)) if r.created_at else None
        messages.append({
            "id": r.id, "role": r.role, "content": r.content, "actions": actions,
            "suggestedActions": follow_ups, "recommendedTab": r.recommended_tab,
            "model": r.model, "latencyMs": r.latency_ms,
            "createdAt": r.created_at.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z") if r.created_at else None,
            "timestamp": vn_dt.strftime("%H:%M") if vn_dt else "",
        })
    return {"status": "success", "messages": messages}


@router.delete("/history")
def clear_admin_quanta_history(admin_email: str = Query("quizgen.ai.team@gmail.com"), db: Session = Depends(get_db)):
    db.execute(delete(AdminCopilotMessageDB).where(AdminCopilotMessageDB.admin_email == admin_email.strip().lower()))
    db.commit()
    return {"status": "success", "message": "Đã xóa sạch lịch sử Quanta Admin."}


@router.post("/chat")
async def admin_quanta_chat(req: AdminQuantaChatRequest, db: Session = Depends(get_db)):
    clean_msg = (req.message or "").strip()
    if not clean_msg:
        return {"status": "error", "reply": "Vui lòng nhập yêu cầu quản trị.", "actions": [], "suggestedActions": []}

    clean_email = (req.admin_email or "quizgen.ai.team@gmail.com").strip().lower()
    recent_rows = (
        db.execute(
            select(AdminCopilotMessageDB)
            .filter(AdminCopilotMessageDB.admin_email == clean_email)
            .order_by(desc(AdminCopilotMessageDB.created_at), desc(AdminCopilotMessageDB.id))
            .limit(8)
        )
        .scalars()
        .all()
    )
    recent_rows.reverse()

    reply_txt, actions, follow_ups, rec_tab, used_model, latency_ms = await _run_admin_react_agent(
        clean_msg, req.active_tab or "overview", recent_rows, db, admin_email=clean_email
    )
    if not reply_txt:
        fb = _deterministic_virtual_hands_fallback(clean_msg)
        if fb:
            reply_txt, actions, follow_ups, rec_tab = fb
            for act in actions:
                d = act.get("data") if isinstance(act, dict) else None
                if not isinstance(d, dict):
                    continue
                atype = str(d.get("actionType") or "")
                p_fb = d.get("payload") or {}
                if atype in ("resolve_ticket", "reply_ticket"):
                    exec_err, p_fb = await _execute_support_ticket_server_side(atype, p_fb, admin_email=clean_email)
                    d["payload"] = p_fb
                    if exec_err:
                        reply_txt = f"Chưa thể gửi phản hồi tự động cho phiếu này: {exec_err}"
                elif atype in ("create_qgroup", "moderate_qgroup", "qgroup_member", "qgroup_message", "create_forum_post", "moderate_forum", "forum_comment"):
                    exec_err, p_fb = _execute_community_server_side(atype, p_fb, db=db, admin_email=clean_email)
                    d["payload"] = p_fb
                    if exec_err:
                        reply_txt = f"Chưa thể thực thi thao tác Diễn đàn/Q-Group: {exec_err}"
        else:
            reply_txt = (
                f"Quanta Admin hiện chưa kết nối được với mô hình AI để trả lời trực tiếp câu hỏi: *\"{clean_msg[:120]}\"* "
                "(có thể do khóa Gemini API hết quota hoặc mạng tạm gián đoạn).\n\n"
                "Admin có thể thử gửi lại sau vài giây hoặc nêu lệnh thao tác trực tiếp (ví dụ: *\"kiểm tra 9 dịch vụ\"*, *\"duyệt đơn QR\"*, *\"xử lý phiếu #...\"*)."
            )
            follow_ups = ["Thử lại câu hỏi vừa rồi", "Kiểm tra 9 dịch vụ"]

    u_row = AdminCopilotMessageDB(admin_email=clean_email, role="user", content=clean_msg)
    a_row = AdminCopilotMessageDB(
        admin_email=clean_email, role="assistant", content=reply_txt,
        actions_json=json.dumps(actions, ensure_ascii=False),
        follow_ups_json=json.dumps(follow_ups, ensure_ascii=False),
        recommended_tab=str(rec_tab) if rec_tab else None,
        model=used_model, latency_ms=int(round(latency_ms)),
    )
    db.add(u_row)
    db.add(a_row)
    db.commit()

    vn_now = (a_row.created_at.replace(tzinfo=timezone.utc) + timedelta(hours=7)) if a_row.created_at else (datetime.now(timezone.utc) + timedelta(hours=7))
    return {
        "status": "success",
        "id": a_row.id,
        "reply": reply_txt,
        "answer": reply_txt,
        "actions": actions,
        "suggestedActions": follow_ups,
        "recommendedTab": rec_tab,
        "model": used_model,
        "latencyMs": latency_ms,
        "createdAt": a_row.created_at.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z") if a_row.created_at else None,
        "timestamp": vn_now.strftime("%H:%M"),
    }
