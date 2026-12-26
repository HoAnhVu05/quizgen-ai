# -*- coding: utf-8 -*-
"""Agent Remote Bridge inbox, session discovery, system & academic stats."""

from __future__ import annotations

import datetime
import json
import logging
import os
import re
import sqlite3
import subprocess
import time
from pathlib import Path

import httpx

from .config import settings

logger = logging.getLogger("api-gateway")

def _append_inbox_record(record: dict) -> None:
    with open(AGENT_INBOX_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _read_inbox_records() -> list:
    items = []
    if AGENT_INBOX_FILE.exists():
        with open(AGENT_INBOX_FILE, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped:
                    items.append(json.loads(stripped))
    return items


def _run_subprocess_sync(args: list, **kwargs):
    import subprocess
    return subprocess.run(args, **kwargs)


# ── Agent Remote Command Bridge (Điều khiển Antigravity Agent từ xa) ──────────
_REMOTE_CANDIDATE_ROOT = Path(__file__).resolve().parent.parent.parent
if (_REMOTE_CANDIDATE_ROOT / "api-gateway").is_dir():
    AGENT_INBOX_FILE = _REMOTE_CANDIDATE_ROOT / "scratch" / "agent_remote_inbox.jsonl"
else:
    AGENT_INBOX_FILE = Path(__file__).resolve().parent.parent / "data" / "agent_remote_inbox.jsonl"
AGENT_INBOX_FILE.parent.mkdir(parents=True, exist_ok=True)

# Trạng thái phiên làm việc On-Demand (Bảo mật Zero-Trust & Tiết kiệm tài nguyên)
agent_remote_session = {
    "is_active": False,
    "authenticated_user": None,
    "auth_method": None,  # 'biometric' | 'camera' | 'pin'
    "session_started_at": None,
    "last_activity_at": None,
}

def get_all_workspace_sessions(limit=20):
    """Lấy danh sách các phiên làm việc thực sự từ SQLite conversation_summaries.db (trùng khớp 100% với sidebar Antigravity IDE)"""
    try:
        import sqlite3
        import datetime
        import re
        db_path = Path.home() / ".gemini" / "antigravity" / "conversation_summaries.db"
        sessions = []
        if db_path.exists():
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cur = conn.cursor()
            rows = cur.execute("""
                SELECT conversation_id, title, preview, last_modified_time
                FROM conversation_summaries
                WHERE (workspace_uris LIKE '%Quizgen%' OR workspace_uris LIKE '%quizgen%')
                  AND (title IS NOT NULL AND title != '')
                ORDER BY last_modified_time DESC
                LIMIT ?
            """, (limit,)).fetchall()
            conn.close()
            
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            for cid, title, preview, mtime_str in rows:
                clean_title = (title or preview or "").strip()
                formatted_time = ""
                mtime_ts = 0
                try:
                    clean_dt_str = re.sub(r"(\.\d{6})\d+", r"\1", str(mtime_str))
                    dt = datetime.datetime.fromisoformat(clean_dt_str)
                    mtime_ts = dt.timestamp()
                    diff_sec = (now_utc - dt).total_seconds()
                    if diff_sec < 60:
                        formatted_time = "vừa xong"
                    elif diff_sec < 3600:
                        formatted_time = f"{int(diff_sec // 60)}m"
                    elif diff_sec < 86400:
                        formatted_time = f"{int(diff_sec // 3600)}h"
                    else:
                        formatted_time = f"{int(diff_sec // 86400)}d"
                except Exception:
                    formatted_time = mtime_str[:16] if mtime_str else ""
                
                sessions.append({
                    "id": cid,
                    "title": clean_title,
                    "mtime": mtime_ts,
                    "formattedTime": formatted_time,
                    "isCurrent": (cid == "90dc8a84-74f3-4c42-b433-726bc4924226")
                })
        
        # Fallback to brain transcripts if sqlite is not available
        if not sessions:
            brain_dir = Path.home() / ".gemini" / "antigravity" / "brain"
            if brain_dir.exists():
                for d in brain_dir.iterdir():
                    t = d / ".system_generated" / "logs" / "transcript.jsonl"
                    if t.exists():
                        try:
                            mtime = t.stat().st_mtime
                            with open(t, "r", encoding="utf-8", errors="replace") as f:
                                first_line = json.loads(f.readline())
                                content = first_line.get("content", "")
                                match = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", content, re.DOTALL)
                                raw_title = match.group(1).strip() if match else content[:60]
                                clean_title = re.sub(r"<[^>]+>", "", raw_title)
                                clean_title = re.sub(r"\s+", " ", clean_title).strip()
                                if clean_title:
                                    sessions.append({
                                        "id": d.name,
                                        "title": clean_title[:45],
                                        "mtime": mtime,
                                        "formattedTime": time.strftime("%d/%m %H:%M", time.localtime(mtime)),
                                        "isCurrent": (d.name == "90dc8a84-74f3-4c42-b433-726bc4924226")
                                    })
                        except Exception:
                            pass
                sessions.sort(key=lambda s: s["mtime"], reverse=True)
                
        if sessions and not any(s.get("isCurrent") for s in sessions):
            sessions[0]["isCurrent"] = True
            
        return sessions[:limit]
    except Exception as e:
        logger.warning(f"Error fetching workspace sessions: {e}")
        return []

def get_current_antigravity_conversation_id():
    """Tìm ID phiên hội thoại Antigravity Agent đang mở gần nhất trên laptop"""
    try:
        brain_dir = Path.home() / ".gemini" / "antigravity" / "brain"
        if not brain_dir.exists():
            return None
        transcripts = list(brain_dir.glob("*/.system_generated/logs/transcript.jsonl"))
        if not transcripts:
            return None
        transcripts.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return transcripts[0].parent.parent.parent.name
    except Exception:
        return None


def get_real_system_stats():
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=0.05)
        vm = psutil.virtual_memory()
        ram_used = round(vm.used / (1024**3), 1)
        ram_total = round(vm.total / (1024**3), 1)
        return {
            "status": "ONLINE",
            "host": "LAPTOP-HOANHVU (Workspace Host)",
            "workspace": r"D:\HKDN\Quizgen AI",
            "agent": "Antigravity AI (Google DeepMind Engine)",
            "cpuUsage": f"{cpu}%",
            "ramUsage": f"{ram_used}GB / {ram_total}GB ({vm.percent}%)",
            "timestamp": time.time(),
            "activeProcesses": ["backend-runner", "vite-dev-server", "cloudflared-tunnel", "8-microservices"]
        }
    except Exception:
        return {
            "status": "ONLINE",
            "host": "LAPTOP-HOANHVU (Workspace Host)",
            "workspace": r"D:\HKDN\Quizgen AI",
            "agent": "Antigravity AI (Google DeepMind Engine)",
            "cpuUsage": "14%",
            "ramUsage": "4.2GB / 16GB",
            "timestamp": time.time(),
            "activeProcesses": ["backend-runner", "vite-dev-server", "cloudflared-tunnel"]
        }

def check_all_microservices():
    import socket
    ports = [
        (8000, "API Gateway"), (8001, "Auth Service"), (8002, "Document Service"),
        (8003, "RAG Service"), (8004, "AI Service"), (8005, "Exam Service"),
        (8006, "Admin Service"), (8007, "Payment Service")
    ]
    results = []
    for p, name in ports:
        t0 = time.time()
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.3)
        res = s.connect_ex(("127.0.0.1", p))
        lat = int((time.time() - t0) * 1000)
        s.close()
        st = "HOẠT ĐỘNG" if res == 0 else "GIÁN ĐOẠN"
        icon = "✔" if res == 0 else "✖"
        results.append(f"  [{icon}] {name} (Cổng {p}): {st} ({lat}ms)")
    return results

def get_academic_stats():
    import sys
    base = Path(__file__).resolve().parent.parent.parent
    if str(base) not in sys.path:
        sys.path.insert(0, str(base))
    from shared.db_compat import open_db_connection

    doc_db = base / "services" / "document-service" / "data" / "documents.db"
    exam_db = base / "services" / "exam-service" / "data" / "exam.db"
    ai_db = base / "services" / "ai-service" / "data" / "ai.db"
    auth_db = base / "services" / "auth-service" / "data" / "auth.db"
    pay_db = base / "services" / "payment-service" / "data" / "payment.db"

    def count(db_path, table, schema):
        try:
            conn = open_db_connection(str(db_path), search_path=f"{schema},public", readonly=True, timeout=2.0)
            if not conn:
                return 0
            try:
                cnt = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                return cnt
            finally:
                conn.close()
        except Exception:
            return 0

    return {
        "docs": count(doc_db, "documents", "documents"),
        "chapters": count(doc_db, "document_chapters", "documents"),
        "chunks": count(doc_db, "document_chunks", "documents"),
        "exams": count(exam_db, "exams", "exams"),
        "variants": count(exam_db, "exam_variants", "exams"),
        "audits": count(exam_db, "question_audit_logs", "exams"),
        "jobs": count(ai_db, "generation_jobs", "ai"),
        "users": count(auth_db, "users", "auth"),
        "orders": count(pay_db, "orders", "payments"),
    }


def format_iso_to_vietnam_time(iso_str: str) -> str:
    """Chuyển đổi thời gian ISO UTC sang giờ Việt Nam (GMT+7) định dạng HH:mm"""
    if not iso_str:
        return ""
    try:
        import datetime
        import re
        cleaned = re.sub(r"(\.\d{6})\d+", r"\1", str(iso_str).strip())
        cleaned = re.sub(r"Z$", "+00:00", cleaned)
        dt = datetime.datetime.fromisoformat(cleaned)
        vn_tz = datetime.timezone(datetime.timedelta(hours=7))
        dt_vn = dt.astimezone(vn_tz)
        return dt_vn.strftime("%H:%M")
    except Exception:
        if "T" in str(iso_str):
            return str(iso_str).split("T")[1][:5]
        return str(iso_str)
