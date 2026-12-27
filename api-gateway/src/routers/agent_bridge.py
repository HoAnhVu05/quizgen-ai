# -*- coding: utf-8 -*-
"""Agent Remote Bridge HTTP control & live-mirror routes."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Request

from ..agent_bridge_exec import (
    AGENT_COMMAND_QUEUE,
    execute_remote_agent_command,
    get_live_antigravity_feed,
    is_antigravity_agent_busy,
    start_queue_worker_if_needed,
)
from ..agent_bridge_state import (
    AGENT_INBOX_FILE,
    _append_inbox_record,
    _read_inbox_records,
    agent_remote_session,
    check_all_microservices,
    format_iso_to_vietnam_time,
    get_academic_stats,
    get_all_workspace_sessions,
    get_current_antigravity_conversation_id,
    get_real_system_stats,
)

logger = logging.getLogger("api-gateway")
router = APIRouter()


@router.get("/api/v1/agent-bridge/sessions")
@router.get("/agent-bridge/sessions")
def get_agent_bridge_sessions():
    sessions = get_all_workspace_sessions(15)
    return {
        "status": "success",
        "sessions": sessions,
        "currentSessionId": sessions[0]["id"] if sessions else None
    }



@router.post("/api/v1/agent-bridge/session/start")
@router.post("/agent-bridge/session/start")
async def start_agent_remote_session(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}
    user = str(data.get("user") or "admin@quizgen.ai")
    auth_method = str(data.get("authMethod") or "biometric")
    
    agent_remote_session["is_active"] = True
    agent_remote_session["authenticated_user"] = user
    agent_remote_session["auth_method"] = auth_method
    agent_remote_session["session_started_at"] = time.time()
    agent_remote_session["last_activity_at"] = time.time()
    
    logger.info(f"[Agent Remote] 🟢 Session ACTIVATED for {user} via {auth_method}")
    return {
        "status": "success",
        "message": "Agent Remote đã được kích hoạt thành công.",
        "session": agent_remote_session
    }

@router.post("/api/v1/agent-bridge/session/stop")
@router.post("/agent-bridge/session/stop")
def stop_agent_remote_session():
    agent_remote_session["is_active"] = False
    agent_remote_session["session_started_at"] = None
    logger.info("[Agent Remote] 🛑 Session DEACTIVATED (Dormant mode)")
    return {
        "status": "success",
        "message": "Agent Remote đã quay về chế độ ngủ đông (Dormant)."
    }

@router.get("/api/v1/agent-bridge/session/status")
@router.get("/agent-bridge/session/status")
def get_agent_remote_session_status():
    return {
        "status": "success",
        "session": agent_remote_session
    }



@router.get("/api/v1/agent-bridge/system-status")
@router.get("/agent-bridge/system-status")
def get_agent_bridge_status():
    return get_real_system_stats()

@router.post("/api/v1/agent-bridge/cancel")
@router.post("/agent-bridge/cancel")
async def cancel_agent_command(request: Request):
    """Hủy thực thi hoặc xóa các lệnh đang chờ trong hàng đợi theo yêu cầu của anh Vũ"""
    global AGENT_COMMAND_QUEUE
    try:
        data = await request.json()
        item_id = data.get("id")
    except Exception:
        item_id = None
        
    import datetime
    now_vn = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).strftime("%H:%M")
    
    if item_id:
        AGENT_COMMAND_QUEUE = [c for c in AGENT_COMMAND_QUEUE if c.get("id") != item_id]
        return {"status": "success", "message": "Đã hủy lệnh trong hàng đợi"}
    else:
        cancelled_count = len([c for c in AGENT_COMMAND_QUEUE if c.get("status") == "queued"])
        AGENT_COMMAND_QUEUE.clear()
        
        record = {
            "id": f"cancel-{int(time.time()*1000)}",
            "timestamp": time.time(),
            "formattedTime": now_vn,
            "callerName": "Hồ Anh Vũ",
            "prompt": "[HỦY LỆNH / STOP]",
            "status": "cancelled",
            "output": "⛔ Quản trị viên Hồ Anh Vũ đã yêu cầu Dừng / Hủy thực thi từ điện thoại."
        }
        try:
            await asyncio.to_thread(_append_inbox_record, record)
        except Exception:
            pass
            
        return {
            "status": "success",
            "message": f"Đã dừng thực thi và xóa {cancelled_count} lệnh chờ trong hàng đợi.",
            "cancelledCount": cancelled_count
        }

@router.post("/api/v1/agent-bridge/command")
@router.post("/agent-bridge/command")
async def post_agent_remote_command(request: Request):
    try:
        data = await request.json()
        cmd_id = str(data.get("id") or f"cmd-{int(time.time()*1000)}")
        prompt = str(data.get("prompt") or "").strip()
        caller_name = str(data.get("callerName") or "Hồ Anh Vũ").strip()
        caller_email = str(data.get("callerEmail") or "admin@quizgen.ai").strip()
        has_image = bool(data.get("image"))
        session_id = data.get("sessionId")
        create_new = bool(data.get("createNew"))
        
        start_queue_worker_if_needed()
        
        import datetime
        now_vn = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).strftime("%H:%M")
        
        is_busy = is_antigravity_agent_busy(session_id)
        if is_busy or len(AGENT_COMMAND_QUEUE) > 0:
            # Cho vào hàng đợi an toàn, không làm trôi hay mất lệnh
            queued_item = {
                "id": cmd_id,
                "prompt": prompt,
                "callerName": caller_name,
                "callerEmail": caller_email,
                "hasImage": has_image,
                "image": data.get("image"),
                "sessionId": session_id,
                "createNew": create_new,
                "status": "queued",
                "timestamp": time.time(),
                "formattedTime": now_vn
            }
            AGENT_COMMAND_QUEUE.append(queued_item)
            q_pos = len([c for c in AGENT_COMMAND_QUEUE if c.get("status") == "queued"])
            return {
                "status": "queued",
                "id": cmd_id,
                "sessionId": session_id,
                "queuePosition": q_pos,
                "output": f"⏳ Yêu cầu đã vào hàng đợi (vị trí #{q_pos}). Antigravity sẽ thực thi ngay khi xong tác vụ hiện tại.",
                "timestamp": time.time()
            }
        
        # Execute command immediately if idle
        output_reply, resolved_session_id = await execute_remote_agent_command(
            prompt, caller_name, has_image, data.get("image"), session_id=session_id, create_new=create_new
        )
        
        record = {
            "id": cmd_id,
            "timestamp": time.time(),
            "formattedTime": now_vn,
            "callerName": caller_name,
            "callerEmail": caller_email,
            "prompt": prompt,
            "hasImage": has_image,
            "sessionId": resolved_session_id,
            "status": "completed",
            "output": output_reply
        }
        
        await asyncio.to_thread(_append_inbox_record, record)

        return {
            "status": "success",
            "id": cmd_id,
            "sessionId": resolved_session_id,
            "output": output_reply,
            "timestamp": time.time()
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

@router.get("/api/v1/agent-bridge/history")
@router.get("/agent-bridge/history")
def get_agent_bridge_history():
    if not AGENT_INBOX_FILE.exists():
        return {"status": "success", "history": []}
    try:
        lines = []
        with open(AGENT_INBOX_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    lines.append(json.loads(line))
        return {"status": "success", "history": lines[-50:]}
    except Exception as e:
        return {"status": "error", "message": str(e), "history": []}

@router.post("/api/v1/agent-bridge/clear")
@router.post("/agent-bridge/clear")
def clear_agent_bridge_history():
    try:
        with open(AGENT_INBOX_FILE, "w", encoding="utf-8") as f:
            f.write("")
        return {"status": "success", "message": "Cleared remote agent history"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.get("/api/v1/agent-bridge/live-mirror")
@router.get("/agent-bridge/live-mirror")
def get_agent_bridge_live_mirror(sessionId: Optional[str] = None):
    # Luôn duy trì active khi người quản trị mở giao diện chỉ đạo
    agent_remote_session["is_active"] = True
    agent_remote_session["last_activity_at"] = time.time()
    
    feed, dialogue, resolved_cid = get_live_antigravity_feed(session_id=sessionId, limit=35)
    inbox = []
    if AGENT_INBOX_FILE.exists():
        try:
            inbox = _read_inbox_records()
        except Exception:
            pass
            
    return {
        "status": "success",
        "isActive": True,
        "isBusy": is_antigravity_agent_busy(resolved_cid),
        "session": agent_remote_session,
        "activeSessionId": resolved_cid,
        "liveFeed": feed,
        "chatDialogue": dialogue,
        "remoteInbox": inbox[-10:],
        "commandQueue": [
            {
                "id": c["id"],
                "prompt": c["prompt"],
                "formattedTime": c.get("formattedTime", ""),
                "status": c.get("status", "queued")
            }
            for c in AGENT_COMMAND_QUEUE if c.get("status") == "queued"
        ],
        "workspace": r"D:\HKDN\Quizgen AI",
        "systemStats": get_real_system_stats()
    }

@router.post("/api/v1/agent-bridge/session/rename")
@router.post("/agent-bridge/session/rename")
async def rename_session(request: Request):
    """Đổi tên phiên làm việc trong SQLite database của Antigravity IDE trên laptop"""
    try:
        data = await request.json()
        session_id = data.get("sessionId")
        new_title = (data.get("title") or "").strip()
        if not session_id or not new_title:
            return {"status": "error", "message": "Thiếu sessionId hoặc tiêu đề mới"}
            
        import sqlite3
        db_path = Path.home() / ".gemini" / "antigravity" / "conversation_summaries.db"
        if db_path.exists():
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            cur.execute("""
                UPDATE conversation_summaries
                SET title = ?, preview = ?
                WHERE conversation_id = ?
            """, (new_title, new_title, session_id))
            conn.commit()
            conn.close()
            
        return {
            "status": "success",
            "message": f"Đã đổi tên phiên thành: \"{new_title}\"",
            "sessionId": session_id,
            "title": new_title
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

@router.post("/api/v1/agent-bridge/session/delete")
@router.post("/agent-bridge/session/delete")
async def delete_session(request: Request):
    """Xóa vĩnh viễn phiên làm việc trong SQLite database và thư mục brain trên laptop"""
    try:
        data = await request.json()
        session_id = data.get("sessionId")
        if not session_id:
            return {"status": "error", "message": "Thiếu sessionId"}
            
        import sqlite3
        import shutil
        db_path = Path.home() / ".gemini" / "antigravity" / "conversation_summaries.db"
        if db_path.exists():
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            cur.execute("DELETE FROM conversation_summaries WHERE conversation_id = ?", (session_id,))
            conn.commit()
            conn.close()
            
        # Xóa thư mục não bộ tương ứng trong brain
        brain_dir = Path.home() / ".gemini" / "antigravity" / "brain" / session_id
        if brain_dir.exists():
            try:
                shutil.rmtree(brain_dir, ignore_errors=True)
            except Exception:
                pass
                
        return {
            "status": "success",
            "message": f"Đã xóa vĩnh viễn phiên {session_id} trên cả laptop và điện thoại.",
            "sessionId": session_id
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}
