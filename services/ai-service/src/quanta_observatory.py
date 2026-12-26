# -*- coding: utf-8 -*-
"""
Quanta AI Quality Observatory, 4-Signal Auto-Evaluator, Release Gate & Evolution Ledger (`quanta_observatory.py`):
- Lưu vết từng lượt hỏi Quanta (`quanta_turn_traces`) bất đồng bộ không làm chậm chat.
- Chấm Đạt/Gãy tự động qua 4 tín hiệu: Execution Truth, Implicit User Signal, Explicit Feedback (👍/👎), Shadow Audit.
- Quản lý Sổ Lịch Sử Tiến Hóa (`quanta_evolution_releases`) đồng bộ với `docs/quanta_evolution/changelog.json`.
"""

from __future__ import annotations

import json
import os
import re
import threading
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import desc, text
from sqlalchemy.orm import Session

try:
    from .database import Base, engine as default_engine
    from .models import CopilotChatMessageDB, QuantaEpisodicMemoryDB, QuantaEvolutionReleaseDB, QuantaTurnTraceDB
    from .copilot_router import DOMAINS, SCREEN_TO_DOMAIN, _DOMAIN_LEXICAL_PATTERNS
    from .quanta_trace_auditor import audit_turn_advanced_signals, is_implicit_frustration_or_correction
except ImportError:
    from src.database import Base, engine as default_engine
    from src.models import CopilotChatMessageDB, QuantaEpisodicMemoryDB, QuantaEvolutionReleaseDB, QuantaTurnTraceDB
    from src.copilot_router import DOMAINS, SCREEN_TO_DOMAIN, _DOMAIN_LEXICAL_PATTERNS
    from src.quanta_trace_auditor import audit_turn_advanced_signals, is_implicit_frustration_or_correction

_FILE_PARENTS = Path(__file__).resolve().parents
REPO_ROOT = _FILE_PARENTS[3] if len(_FILE_PARENTS) > 3 else _FILE_PARENTS[-1]
_EVO_CANDIDATES = [
    REPO_ROOT / "docs" / "quanta_evolution",
    Path(__file__).resolve().parents[1] / "docs" / "quanta_evolution",
]

_SCHEMA_READY = False
_BACKFILL_LOCK = threading.Lock()

_HIST_QUOTA_429_RE = re.compile(
    r"(?:429|RESOURCE_EXHAUSTED|hệ\s*thống\s*AI\s*đang\s*quá\s*tải|vượt\s*quá\s*giới\s*hạn\s*gọi\s*AI|"
    r"chạm\s*ngưỡng\s*quota\s*gemini|tạm\s*quá\s*tải\s*\(429\))",
    re.IGNORECASE,
)
_HIST_INCIDENT_RE = re.compile(
    r"(?:Lỗi\s*kết\s*nối\s*\(\d{3}\)|Service\s*Unavailable|Temporary\s*failure\s*in\s*name\s*resolution|"
    r"Quanta\s*thấy\s*có\s*sự\s*cố)",
    re.IGNORECASE,
)
_HIST_UI_MISS_RE = re.compile(
    r"(?:UI_ELEMENT_NOT_FOUND|INVALID_UI_TARGET|không\s*tìm\s*thấy\s*nút|không\s*xác\s*định\s*được\s*nút|"
    r"không\s*tìm\s*thấy\s*phần\s*tử\s*tương\s*tác)",
    re.IGNORECASE,
)
_HIST_TOOL_ERR_RE = re.compile(
    r"(?:500\s*Internal\s*Server\s*Error|404\s*Not\s*Found|Traceback\s*\(most\s*recent|"
    r"trả\s*về\s*mã\s*(?:400|404|500|502|503)|Không\s*thể\s*kết\s*nối\s*tới\s*dịch\s*vụ|"
    r"Chưa\s*truy\s*xuất\s*được\s*dữ\s*liệu)",
    re.IGNORECASE,
)
_HIST_RAW_LEAK_RE = re.compile(
    r"(?:data-testid=|```json\s*\{\s*\"actions\"|execute_virtual_hands|tool_code)",
    re.IGNORECASE,
)

_IMPLICIT_NEGATIVE_RE = re.compile(
    r"(?:vẫn\s*(?:bị\s*)?lỗi|còn\s*lỗi|nhầm\s*rồi|sai\s*rồi|không\s*phải\s*(?:cái\s*này|ý\s*này|nút\s*này)|"
    r"đâu\s*(?:có\s*)?thấy|chẳng\s*thấy|làm\s*lại\s*đi|chưa\s*được|chưa\s*xong|kỳ\s*vậy|lỗi\s*nữa\s*rồi|"
    r"bực\s*(?:nha|mình|quá|thật|ghê)|tào\s*lao|nói\s*(?:nhảm|gì\s*kỳ|linh\s*tinh)|"
    r"không\s*đúng\s*ý|trả\s*lời\s*(?:sai|bậy|nhầm)|bó\s*tay|chán\s*(?:thật|quá|ghê)|^thua\b)",
    re.IGNORECASE,
)
_IMPLICIT_POSITIVE_RE = re.compile(
    r"(?:(?:^(?:cảm\s*ơn|thanks?|ok|chuẩn\s*rồi|tốt\s*quá|được\s*rồi|ngon\s*rồi)\b)|tuyệt\s*vời)",
    re.IGNORECASE,
)
_FACTUAL_OR_ACTION_RE = re.compile(
    r"(?:bao\s*nhiêu|mấy\s*(?:cuốn|quyển|câu|bài|lời\s*mời)|liệt\s*kê|kiểm\s*tra|tìm|mở\s+|chuyển\s*(?:sang|tới)|"
    r"tạo\s*(?:đề|nhóm|phiếu)|sinh\s*(?:\d+\s*)?câu|xuất\s*(?:đề|word|pdf|qti)|gửi\s*(?:tin|đề|file)|xóa|sửa\s*bài)",
    re.IGNORECASE,
)
_HARD_TOOL_ERROR_RE = re.compile(
    r"(?:^HTTP_[45]\d\d\b|SERVICE_UNAVAILABLE|OPENAPI_TOOL_NOT_FOUND|MISSING_PATH_PARAM|VARIABLE_BINDING_ERROR|TOOL_EXECUTION_FAILED)",
    re.IGNORECASE,
)
_PURE_CALENDAR_TIME_RE = re.compile(
    r"(?:hôm\s*nay|ngày\s*mai|ngày\s*kia|bây\s*giờ|mấy\s*giờ|ngày\s*bao\s*nhiêu|thứ\s*mấy|âm\s*lịch|tết)",
    re.IGNORECASE,
)
_SYSTEM_ENTITY_RE = re.compile(
    r"(?:đề\s*thi|câu\s*hỏi|giáo\s*trình|sách|tài\s*liệu|nhóm|bạn\s*bè|diễn\s*đàn|gói|quota|token|phiếu|ticket|lịch\s*thi|giao\s*đề)",
    re.IGNORECASE,
)

FAIL_CATEGORY_LABELS: Dict[str, str] = {
    "routing_miss": "Router chọn sai miền / lặp tool",
    "ui_lookup_miss": "Tìm sai nút / ID giao diện (UI Map)",
    "frontend_incident": "Bàn tay ảo bấm hụt trên Web (Incident Recovery)",
    "tool_error": "Lỗi công cụ / Dữ liệu DB không khớp",
    "quota_429": "Chạm giới hạn Quota Gemini (429)",
    "verifier_sanitized": "Verifier phải chặn rò mã / link bịa",
    "user_rejected": "Người dùng đánh giá Sai / Phản đối",
    "empty_tool_miss": "Quanta bỏ qua Read Tool cần thiết",
}

DOMAIN_LABELS: Dict[str, str] = {
    "docs_generate": "Giáo trình & Sinh đề (B1–B2)",
    "review_bank_export": "Review & Ngân hàng Đề (B3–B4)",
    "qgroup": "Hội nhóm Q-Group",
    "forum": "Diễn đàn Học thuật",
    "study_groups": "Lớp học tập & Giao bài SV",
    "qgroup_forum": "Hội nhóm Q-Group & Diễn đàn (v3.1)",
    "billing_support": "Gói cước, Hồ sơ & Hỗ trợ",
    "general": "Chung, Điều hướng & Tra cứu",
    "general_admin": "Chung, Điều hướng & Admin (v3.1)",
}


def _resolve_evo_dir() -> Optional[Path]:
    for cand in _EVO_CANDIDATES:
        if cand.is_dir():
            return cand
    return None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def ensure_observatory_schema(engine: Any = None) -> None:
    global _SCHEMA_READY
    target = engine or default_engine
    try:
        QuantaTurnTraceDB.__table__.create(bind=target, checkfirst=True)
        QuantaEvolutionReleaseDB.__table__.create(bind=target, checkfirst=True)
        QuantaEpisodicMemoryDB.__table__.create(bind=target, checkfirst=True)
        with target.begin() as conn:
            dialect = str(getattr(target.dialect, "name", "") or "").lower()
            if dialect == "postgresql":
                conn.execute(text("ALTER TABLE ai.copilot_messages ADD COLUMN IF NOT EXISTS trace_id VARCHAR(80)"))
            else:
                cols = {str(r[1]) for r in conn.execute(text("PRAGMA table_info(copilot_messages)")).fetchall()}
                if cols and "trace_id" not in cols:
                    conn.execute(text("ALTER TABLE copilot_messages ADD COLUMN trace_id VARCHAR(80)"))
        _SCHEMA_READY = True
    except Exception as exc:
        print(f"[OBSERVATORY] Schema ensure warning: {exc}")


def _seed_releases_if_empty(db: Session) -> None:
    """Đồng bộ không phá hủy các mốc nâng cấp mới từ `docs/quanta_evolution/changelog.json` vào DB."""
    ensure_observatory_schema()
    evo_dir = _resolve_evo_dir()
    if not evo_dir:
        return
    changelog_file = evo_dir / "changelog.json"
    if not changelog_file.is_file():
        return
    try:
        data = json.loads(changelog_file.read_text(encoding="utf-8"))
        changed = False
        for item in data.get("releases") or []:
            ver = str(item.get("version") or "").strip()
            if not ver:
                continue
            exists = db.query(QuantaEvolutionReleaseDB).filter(QuantaEvolutionReleaseDB.version == ver).first()
            if exists:
                cur_metrics = dict(exists.metrics or {})
                new_metrics = item.get("metrics") or {}
                merged_metrics = {**new_metrics, **cur_metrics}
                if len(merged_metrics) > len(cur_metrics):
                    exists.metrics = merged_metrics
                    changed = True
                continue
            db.add(
                QuantaEvolutionReleaseDB(
                    id=str(item.get("id") or f"rel-{uuid4().hex[:8]}"),
                    version=ver,
                    title=str(item.get("title") or ver)[:200],
                    summary=str(item.get("summary") or ""),
                    commit_ref=str(item.get("commitRef") or "")[:80],
                    jira_refs=item.get("jiraRefs") or [],
                    metrics=item.get("metrics") or {},
                    fixed_issues=item.get("fixedIssues") or [],
                    gate_status=str(item.get("gateStatus") or "PASSED"),
                )
            )
            changed = True
        if changed:
            db.commit()
    except Exception as exc:
        db.rollback()
        print(f"[OBSERVATORY] Sync changelog warning: {exc}")


def evaluate_quanta_turn(
    user_query: str,
    reply_text: str,
    routing: Optional[Dict[str, Any]] = None,
    telemetry: Optional[Dict[str, Any]] = None,
    usage: Optional[Dict[str, Any]] = None,
    prev_trace: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Chấm điểm tự động lượt trả lời theo Tín hiệu 1 (Execution Truth)."""
    r = routing or {}
    t = telemetry or {}
    called = t.get("calledTools") or []
    tool_errors = [str(e) for e in (t.get("toolErrors") or []) if e]
    verifier_flags = [str(f) for f in (t.get("verifierFlags") or []) if f]
    incident_triggered = bool(t.get("incidentTriggered")) or ("[QUANTA_INCIDENT_RECOVERY]" in (user_query or ""))
    is_429 = bool(t.get("isQuota429")) or any("quota_429" in e or "429" in e for e in tool_errors)
    route_mode = str(r.get("routeMode") or "fallback_all")

    score = 100
    fail_cat = ""
    notes: List[str] = []

    if is_429:
        score -= 70
        fail_cat = "quota_429"
        notes.append("Chạm giới hạn Quota Gemini (429)")

    if incident_triggered:
        score -= 55
        if not fail_cat:
            fail_cat = "frontend_incident"
        notes.append("Bàn tay ảo trên trình duyệt gặp sự cố và kích hoạt Incident Recovery")

    if any("UI_ELEMENT_NOT_FOUND" in e or "INVALID_UI_TARGET_IS_ZONE" in e for e in tool_errors):
        score -= 45
        if not fail_cat:
            fail_cat = "ui_lookup_miss"
        notes.append("Gọi nhầm ID nút hoặc tên Zone khi điều khiển UI")
    elif any(e.startswith("agent_exception:") for e in tool_errors):
        score -= 60
        if not fail_cat:
            fail_cat = "tool_error"
        notes.append("Ngoại lệ trong vòng lặp Agentic ReAct")
    elif any(_HARD_TOOL_ERROR_RE.search(e.split(":", 1)[-1] if ":" in e and not e.startswith("HTTP_") else e) or e.startswith(("HTTP_4", "HTTP_5")) for e in tool_errors):
        score -= 45
        if not fail_cat:
            fail_cat = "tool_error"
        notes.append(f"Lỗi thực thi công cụ / API nghiêm trọng: {', '.join(tool_errors[:2])}")
    elif tool_errors:
        score -= 20
        if not fail_cat:
            fail_cat = "tool_error"
        notes.append(f"Tool trả về mã kiểm soát: {', '.join(tool_errors[:2])}")

    if verifier_flags:
        real_sanitized = any(str(f) not in ("ui_whitelist_sanitized", "fallback_model") for f in verifier_flags)
        if real_sanitized:
            score -= 25
            if not fail_cat:
                fail_cat = "verifier_sanitized"
            notes.append("Verifier phải cắt vá câu trả lời (rò mã nội bộ hoặc link chưa xác thực)")
        elif "ui_whitelist_sanitized" in verifier_flags:
            score -= 5
            notes.append("Đã tự động che mã ID nội bộ trước khi hiển thị")

    sig_counts = Counter(
        (str(c.get("name") or ""), str(c.get("argsSig") or ""))
        for c in called
        if isinstance(c, dict) and c.get("argsSig")
    )
    has_sig_events = bool(sig_counts)
    if has_sig_events:
        max_repeat = max(sig_counts.values(), default=0)
    else:
        tool_name_counts = Counter(str(c.get("name") or "") for c in called if isinstance(c, dict))
        max_repeat = max(tool_name_counts.values(), default=0)
    failed_repeat = max(
        Counter(
            (str(c.get("name") or ""), str(c.get("errorCode") or ""))
            for c in called
            if isinstance(c, dict) and not c.get("ok", True)
        ).values(),
        default=0,
    )
    if max_repeat >= 3 or failed_repeat >= 2:
        score -= 25
        if not fail_cat:
            fail_cat = "routing_miss"
        if failed_repeat >= 2:
            notes.append(f"Lặp lại lệnh lỗi cùng mã {failed_repeat} lần liên tiếp")
        else:
            notes.append(f"Lặp lại một lời gọi tool y hệt {max_repeat} lần liên tiếp")

    is_historical_clean_answer = (
        bool(t.get("historicalBackfill"))
        and not tool_errors
        and not verifier_flags
        and not incident_triggered
        and len((reply_text or "").strip()) >= 25
    )
    is_pure_time_answer = bool(
        _PURE_CALENDAR_TIME_RE.search(user_query or "")
        and not _SYSTEM_ENTITY_RE.search(user_query or "")
        and len((reply_text or "").strip()) >= 15
    )
    is_valid_cancel_turn = (
        str(r.get("v3Path") or route_mode or "") in ("resume_flow", "cancel_noop")
        and bool(re.match(r"^\s*hủy\s+thao\s+tác\b", user_query or "", re.IGNORECASE))
    ) or (
        bool(re.match(r"^\s*hủy\s+thao\s+tác\s*:", user_query or "", re.IGNORECASE))
        and "đã hủy" in (reply_text or "").lower()
    )
    act_types_set = {str(x).strip().lower() for x in (t.get("actionTypes") or []) if x}
    is_gate_or_clarify = bool(act_types_set & {"confirmation_required", "disambiguation_choices"})
    if (
        not called
        and not is_historical_clean_answer
        and not is_pure_time_answer
        and not is_valid_cancel_turn
        and not is_gate_or_clarify
        and route_mode != "casual_bypass"
        and _FACTUAL_OR_ACTION_RE.search(user_query or "")
        and "giới hạn theo gói" not in (reply_text or "").lower()
    ):
        score -= 22
        if not fail_cat:
            fail_cat = "empty_tool_miss"
        notes.append("Câu hỏi đòi hỏi dữ liệu/thao tác nhưng không gọi tool nào")

    adv_delta, adv_cat, adv_notes = audit_turn_advanced_signals(
        user_query, reply_text, routing=r, telemetry=t, usage=usage, prev_trace=prev_trace
    )
    if adv_delta:
        score += adv_delta
        if adv_cat and (not fail_cat or fail_cat == "empty_tool_miss"):
            fail_cat = adv_cat
        notes.extend(adv_notes)

    score = max(0, min(100, score))
    if score < 60:
        verdict = "FAIL"
    elif score < 85:
        verdict = "SUSPECT"
    else:
        verdict = "PASS"

    return {
        "autoScore": score,
        "verdict": verdict,
        "failCategory": fail_cat,
        "diagnosisNote": "; ".join(notes) if notes else "Thực thi sạch, không phát hiện bất thường.",
        "incidentTriggered": incident_triggered,
    }


def _apply_implicit_user_signal(db: Session, user_id: str, new_query: str) -> None:
    """Tín hiệu 2: Nếu user phản đối hoặc gửi lại y hệt câu trước trong 120s, đánh FAIL lượt ngay trước."""
    q_clean = re.sub(r"\s+", " ", (new_query or "")).strip()
    if not q_clean or re.match(r"^\s*hủy\s+thao\s+tác\s*:", q_clean, re.IGNORECASE):
        return
    prev = (
        db.query(QuantaTurnTraceDB)
        .filter(QuantaTurnTraceDB.user_id == user_id)
        .order_by(desc(QuantaTurnTraceDB.created_at))
        .first()
    )
    if not prev:
        return

    now = _utc_now()
    age_sec = (now - (prev.created_at or now)).total_seconds()
    if age_sec > 900:
        return

    if "[QUANTA_INCIDENT_RECOVERY]" in q_clean:
        prev.incident_triggered = True
        prev.auto_score = min(int(prev.auto_score or 100), 40)
        prev.verdict = "FAIL"
        prev.fail_category = prev.fail_category or "frontend_incident"
        prev.diagnosis_note = f"{prev.diagnosis_note or ''} | Lượt kế tiếp Frontend báo Incident Recovery.".strip(" |")
        _revoke_episode_by_trace_id(str(prev.id))
        return

    prev_q_clean = re.sub(r"\s+", " ", str(prev.user_query or "")).strip().lower()
    is_repeat = len(q_clean) >= 12 and q_clean.lower() == prev_q_clean and age_sec <= 120
    if _IMPLICIT_NEGATIVE_RE.search(q_clean) or is_implicit_frustration_or_correction(q_clean) or is_repeat:
        if prev.user_feedback != "up":
            prev.auto_score = min(int(prev.auto_score or 100), 25)
            prev.verdict = "FAIL"
            prev.fail_category = "user_rejected"
            reason = "User lặp lại y nguyên câu hỏi sau <120s" if is_repeat else f"User phản hồi không đạt ở lượt sau: '{q_clean[:80]}'"
            prev.diagnosis_note = f"{prev.diagnosis_note or ''} | {reason}".strip(" |")
            _revoke_episode_by_trace_id(str(prev.id))
    elif _IMPLICIT_POSITIVE_RE.match(q_clean) and prev.verdict == "PASS":
        prev.auto_score = min(100, max(int(prev.auto_score or 95), 98))


def _apply_piggyback_prev_eval(db: Session, user_id: str, prev_eval: Optional[Dict[str, Any]]) -> bool:
    """Piggyback AI Judge: chỉ hạ PASS -> SUSPECT khi LLM xác nhận lượt trước chưa làm hài lòng user (CẤM lật FAIL -> PASS)."""
    if not isinstance(prev_eval, dict) or prev_eval.get("satisfied") is not False:
        return False
    prev = (
        db.query(QuantaTurnTraceDB)
        .filter(QuantaTurnTraceDB.user_id == user_id)
        .order_by(desc(QuantaTurnTraceDB.created_at))
        .first()
    )
    if not prev:
        return False
    now = _utc_now()
    if (now - (prev.created_at or now)).total_seconds() > 900:
        return False
    if prev.verdict != "PASS" or prev.user_feedback == "up":
        return False

    reason = str(prev_eval.get("reason") or "Phản hồi lượt sau cho thấy chưa đạt kỳ vọng.").strip()[:140]
    prev.auto_score = max(0, int(prev.auto_score or 100) - 25)
    prev.verdict = "SUSPECT"
    flags = list(prev.verifier_flags or [])
    if "ai_prev_turn_unsatisfied" not in flags:
        flags.append("ai_prev_turn_unsatisfied")
    prev.verifier_flags = flags
    prev.fail_category = prev.fail_category or "ai_prev_turn_unsatisfied"
    prev.diagnosis_note = f"{prev.diagnosis_note or ''} | [Piggyback AI Judge] {reason}".strip(" |")
    _revoke_episode_by_trace_id(str(prev.id))
    return True


def record_observatory_turn(
    db: Session,
    user_id: str,
    user_email: str,
    message: str,
    context: Optional[Dict[str, Any]],
    final_event: Dict[str, Any],
    trace_id: Optional[str] = None,
) -> Optional[str]:
    ensure_observatory_schema()
    tid = trace_id or f"tr-{uuid4().hex[:14]}"
    try:
        _apply_implicit_user_signal(db, user_id, message)
        telemetry = final_event.get("telemetry") or {}
        _apply_piggyback_prev_eval(db, user_id, telemetry.get("prevEval"))
        prev_row = (
            db.query(QuantaTurnTraceDB)
            .filter(QuantaTurnTraceDB.user_id == user_id)
            .order_by(desc(QuantaTurnTraceDB.created_at))
            .first()
        )
        prev_trace_ctx: Optional[Dict[str, Any]] = None
        if prev_row and (_utc_now() - (prev_row.created_at or _utc_now())).total_seconds() <= 180:
            prev_trace_ctx = {"actionTypes": list(prev_row.action_types or [])}
        routing = final_event.get("routing") or {}
        usage = final_event.get("usage") or {}
        reply_text = str(final_event.get("reply") or "").strip()

        ev = evaluate_quanta_turn(message, reply_text, routing=routing, telemetry=telemetry, usage=usage, prev_trace=prev_trace_ctx)
        row = QuantaTurnTraceDB(
            id=tid,
            user_id=str(user_id),
            user_email=str(user_email or (context or {}).get("userEmail") or "")[:160],
            screen=str((context or {}).get("currentScreen") or "dashboard")[:50],
            user_query=(message or "")[:4000],
            assistant_reply=reply_text[:6000],
            route_mode=str(routing.get("routeMode") or "fallback_all")[:40],
            domains=routing.get("domains") or [],
            tool_count=int(routing.get("toolCount") or 0),
            called_tools=telemetry.get("calledTools") or [],
            tool_errors=telemetry.get("toolErrors") or [],
            action_types=telemetry.get("actionTypes") or [],
            latency_ms=int(telemetry.get("latencyMs") or 0),
            prompt_tokens=int(usage.get("promptTokens") or 0),
            completion_tokens=int(usage.get("completionTokens") or 0),
            model_name=str(usage.get("model") or "gemini-2.5-flash")[:80],
            verifier_flags=telemetry.get("verifierFlags") or [],
            incident_triggered=bool(ev["incidentTriggered"]),
            auto_score=int(ev["autoScore"]),
            verdict=str(ev["verdict"]),
            fail_category=str(ev["failCategory"]),
            diagnosis_note=str(ev["diagnosisNote"]),
            resolution_status="OPEN",
            created_at=_utc_now(),
        )
        db.add(row)
        db.commit()
        if str(ev.get("verdict") or "") == "PASS" and int(ev.get("autoScore") or 0) >= 85:
            ep_payload = _serialize_trace(row)
            if isinstance(telemetry.get("executedPlan"), list) and telemetry.get("executedPlan"):
                ep_payload["executedPlan"] = telemetry.get("executedPlan")
            _record_episode_from_trace(ep_payload, auto_promote=True)
        return tid
    except Exception as exc:
        db.rollback()
        print(f"[OBSERVATORY] Record trace warning: {exc}")
        return None


_DOWN_NOTE_RE = re.compile(r"\s*\|\s*User bấm 👎[^|]*", re.IGNORECASE)


def record_user_feedback(db: Session, user_id: str, trace_id: str, vote: str, reason: str = "") -> Dict[str, Any]:
    ensure_observatory_schema()
    clean_vote = (vote or "").strip().lower()
    if clean_vote == "none":
        clean_vote = ""
    if clean_vote not in ("up", "down", ""):
        raise ValueError("vote phải là 'up', 'down' hoặc 'none'")
    row = db.query(QuantaTurnTraceDB).filter(QuantaTurnTraceDB.id == trace_id).first()
    if not row:
        raise KeyError("Không tìm thấy trace_id tương ứng")
    if str(row.user_id) != str(user_id):
        raise PermissionError("Không có quyền đánh giá lượt chat của tài khoản khác")

    prev_vote = str(row.user_feedback or "").strip().lower()
    row.user_feedback = clean_vote
    row.feedback_reason = "" if clean_vote == "" else (reason or "").strip()[:255]
    if clean_vote == "":
        if row.fail_category == "user_rejected":
            has_tool_errors = bool(row.tool_errors)
            has_incident = bool(getattr(row, "incident_triggered", False))
            if not has_tool_errors and not has_incident:
                row.verdict = "PASS"
                row.fail_category = ""
                if int(row.auto_score or 0) <= 20:
                    row.auto_score = 90
            cleaned_note = _DOWN_NOTE_RE.sub("", f" | {row.diagnosis_note or ''}").strip(" |")
            row.diagnosis_note = cleaned_note
        if prev_vote == "up" and not bool(getattr(row, "frozen_in_gate", False)):
            _revoke_episode_by_trace_id(str(row.id))
    elif clean_vote == "down":
        row.verdict = "FAIL"
        row.fail_category = row.fail_category or "user_rejected"
        row.auto_score = min(int(row.auto_score or 100), 20)
        base_note = _DOWN_NOTE_RE.sub("", f" | {row.diagnosis_note or ''}").strip(" |")
        suffix = f"User bấm 👎 ({row.feedback_reason})" if row.feedback_reason else "User bấm 👎 đánh giá chưa đạt"
        row.diagnosis_note = f"{base_note} | {suffix}".strip(" |")
        _revoke_episode_by_trace_id(str(row.id))
    else:
        if row.fail_category == "user_rejected" or row.verdict == "SUSPECT":
            row.verdict = "PASS"
            row.fail_category = ""
            row.auto_score = max(int(row.auto_score or 85), 95)
            row.diagnosis_note = _DOWN_NOTE_RE.sub("", f" | {row.diagnosis_note or ''}").strip(" |")
    db.commit()
    if clean_vote == "up" and row.verdict == "PASS":
        _record_episode_from_trace(_serialize_trace(row), auto_promote=True)
    return {"traceId": row.id, "userFeedback": row.user_feedback, "verdict": row.verdict}


def _percentile_int(vals: List[int], pct: float) -> int:
    if not vals:
        return 0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((pct / 100.0) * (len(s) - 1)))))
    return int(s[idx])


def _classify_domains_fast(user_query: str, current_screen: str) -> List[str]:
    text_clean = re.sub(r"\s+", " ", (user_query or "")).strip()
    scores: Dict[str, int] = {dom: len(pat.findall(text_clean)) for dom, pat in _DOMAIN_LEXICAL_PATTERNS.items()}
    scr_dom = SCREEN_TO_DOMAIN.get((current_screen or "").strip().lower(), "")
    if scr_dom and scores.get(scr_dom, 0) > 0:
        scores[scr_dom] += 1
    ranked = sorted(DOMAINS, key=lambda d: scores[d], reverse=True)
    chosen = [d for d in ranked if scores[d] > 0][:2]
    if not chosen:
        chosen = [scr_dom] if scr_dom else ["general"]
    return chosen


def _load_user_email_map(db: Session) -> Dict[str, str]:
    try:
        rows = db.execute(text("SELECT id, email FROM auth.users")).fetchall()
        return {str(r[0]): str(r[1] or "") for r in rows if r and r[0]}
    except Exception:
        return {}


def _detect_historical_telemetry(
    user_query: str,
    reply_text: str,
    actions: Any,
    rag_sources: Any,
) -> Dict[str, Any]:
    act_list = actions if isinstance(actions, list) else []
    rag_list = rag_sources if isinstance(rag_sources, list) else []
    action_types = [str(a.get("type") or "") for a in act_list if isinstance(a, dict) and a.get("type")]
    called_tools: List[Dict[str, Any]] = [{"name": f"ui_action:{at}", "ok": True} for at in action_types]
    if rag_list:
        called_tools.append({"name": "search_textbook_rag", "ok": True})

    tool_errors: List[str] = []
    verifier_flags: List[str] = []
    incident_triggered = "[QUANTA_INCIDENT_RECOVERY]" in (user_query or "")
    is_429 = bool(_HIST_QUOTA_429_RE.search(reply_text or ""))
    if is_429:
        tool_errors.append("quota_429:historical_429")
    if _HIST_INCIDENT_RE.search(reply_text or ""):
        incident_triggered = True
        tool_errors.append("frontend_incident:historical_reply")
    if _HIST_UI_MISS_RE.search(reply_text or ""):
        tool_errors.append("execute_virtual_hands:UI_ELEMENT_NOT_FOUND")
    if _HIST_TOOL_ERR_RE.search(reply_text or ""):
        tool_errors.append("historical_backend_error")
    if _HIST_RAW_LEAK_RE.search(reply_text or ""):
        verifier_flags.append("historical_raw_leak")

    return {
        "historicalBackfill": True,
        "calledTools": called_tools,
        "toolErrors": tool_errors,
        "actionTypes": action_types,
        "verifierFlags": verifier_flags,
        "incidentTriggered": incident_triggered,
        "isQuota429": is_429,
        "latencyMs": 0,
    }


def backfill_traces_from_history(db: Session, max_messages: int = 10000) -> int:
    """
    Idempotent backfill từ bảng lịch sử `ai.copilot_messages` sang `ai.quanta_turn_traces`
    để Admin Portal Quanta Observatory hiển thị đầy đủ dữ liệu thực chiến trước đó.
    """
    ensure_observatory_schema()
    with _BACKFILL_LOCK:
        try:
            asst_ids = {
                str(r[0])
                for r in db.query(CopilotChatMessageDB.id).filter(CopilotChatMessageDB.role == "assistant").all()
            }
            if not asst_ids:
                return 0
            existing_rows = db.query(
                QuantaTurnTraceDB.id,
                QuantaTurnTraceDB.user_id,
                QuantaTurnTraceDB.user_query,
                QuantaTurnTraceDB.created_at,
            ).all()
            existing_ids = {str(r[0]) for r in existing_rows}
            expected_hist_ids = {f"hist-{aid}"[:80] for aid in asst_ids}
            if expected_hist_ids.issubset(existing_ids):
                return 0
            live_signatures = {
                (str(r[1]), re.sub(r"\s+", " ", str(r[2] or "")).strip()[:120], (r[3] or _utc_now()).strftime("%Y%m%d%H%M"))
                for r in existing_rows
                if not str(r[0]).startswith("hist-")
            }
            user_email_map = _load_user_email_map(db)

            all_msgs: List[CopilotChatMessageDB] = (
                db.query(CopilotChatMessageDB)
                .order_by(CopilotChatMessageDB.user_id.asc(), CopilotChatMessageDB.created_at.asc(), CopilotChatMessageDB.id.asc())
                .limit(max_messages)
                .all()
            )

            msgs_by_user: Dict[str, List[CopilotChatMessageDB]] = {}
            for m in all_msgs:
                msgs_by_user.setdefault(str(m.user_id), []).append(m)

            new_rows: List[QuantaTurnTraceDB] = []
            for uid, u_msgs in msgs_by_user.items():
                pending_user: Optional[CopilotChatMessageDB] = None
                prev_trace_row: Optional[QuantaTurnTraceDB] = None
                user_email = user_email_map.get(uid, "")

                for msg in u_msgs:
                    role_clean = (msg.role or "").strip().lower()
                    if role_clean == "user":
                        u_txt = re.sub(r"\s+", " ", (msg.content or "")).strip()
                        if prev_trace_row and u_txt:
                            msg_ts = msg.created_at or _utc_now()
                            prev_ts = prev_trace_row.created_at or msg_ts
                            age_sec = max(0.0, (msg_ts - prev_ts).total_seconds())
                            if age_sec <= 900:
                                if "[QUANTA_INCIDENT_RECOVERY]" in u_txt:
                                    prev_trace_row.incident_triggered = True
                                    prev_trace_row.auto_score = min(int(prev_trace_row.auto_score or 100), 40)
                                    prev_trace_row.verdict = "FAIL"
                                    prev_trace_row.fail_category = prev_trace_row.fail_category or "frontend_incident"
                                    prev_trace_row.diagnosis_note = (
                                        f"{prev_trace_row.diagnosis_note or ''} | Lượt kế tiếp Frontend báo Incident Recovery.".strip(" |")
                                    )
                                else:
                                    prev_q = re.sub(r"\s+", " ", str(prev_trace_row.user_query or "")).strip().lower()
                                    is_repeat = len(u_txt) >= 12 and u_txt.lower() == prev_q and age_sec <= 120
                                    if _IMPLICIT_NEGATIVE_RE.search(u_txt) or is_repeat:
                                        prev_trace_row.auto_score = min(int(prev_trace_row.auto_score or 100), 25)
                                        prev_trace_row.verdict = "FAIL"
                                        prev_trace_row.fail_category = "user_rejected"
                                        reason = (
                                            "User lặp lại y nguyên câu hỏi sau <120s"
                                            if is_repeat
                                            else f"User phản hồi không đạt ở lượt sau: '{u_txt[:80]}'"
                                        )
                                        prev_trace_row.diagnosis_note = f"{prev_trace_row.diagnosis_note or ''} | {reason}".strip(" |")
                                    elif _IMPLICIT_POSITIVE_RE.match(u_txt) and prev_trace_row.verdict == "PASS":
                                        prev_trace_row.auto_score = min(100, max(int(prev_trace_row.auto_score or 95), 98))
                        pending_user = msg
                        continue

                    if role_clean != "assistant":
                        continue

                    tid = f"hist-{msg.id}"[:80]
                    q_text = (pending_user.content if pending_user else "") or "[Phản hồi chủ động / Lịch sử hệ thống]"
                    screen = (
                        (pending_user.screen if pending_user and pending_user.screen else None)
                        or msg.screen
                        or "dashboard"
                    )
                    reply_text = str(msg.content or "").strip()
                    created_ts = msg.created_at or (pending_user.created_at if pending_user else None) or _utc_now()
                    sig = (uid, re.sub(r"\s+", " ", q_text).strip()[:120], created_ts.strftime("%Y%m%d%H%M"))
                    pending_user = None

                    if tid in existing_ids or sig in live_signatures:
                        continue

                    domains = _classify_domains_fast(q_text, screen)
                    routing = {"domains": domains, "routeMode": "lexical_backfill", "toolCount": 0}
                    telemetry = _detect_historical_telemetry(q_text, reply_text, msg.actions, msg.rag_sources)
                    ev = evaluate_quanta_turn(q_text, reply_text, routing=routing, telemetry=telemetry)

                    row = QuantaTurnTraceDB(
                        id=tid,
                        user_id=uid[:120],
                        user_email=user_email[:160],
                        screen=str(screen)[:50],
                        user_query=q_text[:4000],
                        assistant_reply=reply_text[:6000],
                        route_mode="lexical_backfill",
                        domains=domains,
                        tool_count=len(telemetry["calledTools"]),
                        called_tools=telemetry["calledTools"],
                        tool_errors=telemetry["toolErrors"],
                        action_types=telemetry["actionTypes"],
                        latency_ms=0,
                        prompt_tokens=max(12, len(q_text) // 4),
                        completion_tokens=max(12, len(reply_text) // 4),
                        model_name="historical-chat-log",
                        verifier_flags=telemetry["verifierFlags"],
                        incident_triggered=bool(ev["incidentTriggered"]),
                        auto_score=int(ev["autoScore"]),
                        verdict=str(ev["verdict"]),
                        fail_category=str(ev["failCategory"]),
                        diagnosis_note=str(ev["diagnosisNote"]),
                        resolution_status="OPEN",
                        created_at=created_ts,
                    )
                    new_rows.append(row)
                    existing_ids.add(tid)
                    prev_trace_row = row

            if new_rows:
                db.add_all(new_rows)
                db.commit()
            return len(new_rows)
        except Exception as exc:
            db.rollback()
            print(f"[OBSERVATORY] History backfill warning: {exc}")
            return 0


def get_observatory_overview(db: Session, days: int = 14) -> Dict[str, Any]:
    ensure_observatory_schema()
    backfill_traces_from_history(db)
    since = _utc_now() - timedelta(days=max(1, min(90, int(days or 14))))
    rows: List[QuantaTurnTraceDB] = (
        db.query(QuantaTurnTraceDB)
        .filter(QuantaTurnTraceDB.created_at >= since)
        .order_by(QuantaTurnTraceDB.created_at.asc())
        .all()
    )

    total = len(rows)
    pass_cnt = sum(1 for r in rows if r.verdict == "PASS")
    suspect_cnt = sum(1 for r in rows if r.verdict == "SUSPECT")
    fail_cnt = sum(1 for r in rows if r.verdict == "FAIL")
    inc_cnt = sum(1 for r in rows if r.incident_triggered)
    dislike_cnt = sum(1 for r in rows if r.user_feedback == "down")
    open_fail_cnt = sum(1 for r in rows if r.verdict in ("FAIL", "SUSPECT") and r.resolution_status == "OPEN")
    frozen_cnt = db.query(QuantaTurnTraceDB).filter(QuantaTurnTraceDB.frozen_in_gate.is_(True)).count()

    lats = [int(r.latency_ms or 0) for r in rows if (r.latency_ms or 0) > 0]
    toks = [int(r.prompt_tokens or 0) for r in rows if (r.prompt_tokens or 0) > 0]

    by_day: Dict[str, Dict[str, int]] = {}
    for r in rows:
        d_key = (r.created_at or _utc_now()).strftime("%d/%m")
        slot = by_day.setdefault(d_key, {"total": 0, "pass": 0, "suspect": 0, "fail": 0})
        slot["total"] += 1
        if r.verdict == "PASS":
            slot["pass"] += 1
        elif r.verdict == "SUSPECT":
            slot["suspect"] += 1
        else:
            slot["fail"] += 1

    daily_trend = [
        {
            "date": d,
            "total": s["total"],
            "pass": s["pass"],
            "suspect": s["suspect"],
            "fail": s["fail"],
            "passRatePct": round(100.0 * s["pass"] / max(1, s["total"]), 1),
        }
        for d, s in by_day.items()
    ]

    cat_counts: Counter = Counter(r.fail_category for r in rows if r.fail_category)
    failure_breakdown = [
        {
            "category": cat,
            "label": FAIL_CATEGORY_LABELS.get(cat, cat),
            "count": cnt,
        }
        for cat, cnt in cat_counts.most_common()
    ]

    dom_stats: Dict[str, Dict[str, int]] = {d: {"total": 0, "pass": 0, "fail": 0} for d in DOMAIN_LABELS}
    for r in rows:
        doms = r.domains if isinstance(r.domains, list) and r.domains else ["general"]
        primary = str(doms[0])
        if primary == "general_admin":
            primary = "general"
        if primary not in dom_stats:
            primary = "general"
        dom_stats[primary]["total"] += 1
        if r.verdict == "PASS":
            dom_stats[primary]["pass"] += 1
        elif r.verdict == "FAIL":
            dom_stats[primary]["fail"] += 1

    domain_breakdown = [
        {
            "domain": d,
            "label": DOMAIN_LABELS[d],
            "total": st["total"],
            "pass": st["pass"],
            "fail": st["fail"],
            "passRatePct": round(100.0 * st["pass"] / st["total"], 1) if st["total"] > 0 else None,
        }
        for d, st in dom_stats.items()
    ]

    return {
        "windowDays": int(days),
        "kpis": {
            "totalTurns": total,
            "passCount": pass_cnt,
            "suspectCount": suspect_cnt,
            "failCount": fail_cnt,
            "passRatePct": round(100.0 * pass_cnt / total, 1) if total > 0 else 0.0,
            "incidentCount": inc_cnt,
            "dislikeCount": dislike_cnt,
            "openIssuesCount": open_fail_cnt,
            "frozenCasesCount": frozen_cnt,
            "avgLatencyMs": int(round(sum(lats) / len(lats))) if lats else 0,
            "p95LatencyMs": _percentile_int(lats, 95),
            "avgPromptTokens": int(round(sum(toks) / len(toks))) if toks else 0,
        },
        "dailyTrend": daily_trend,
        "failureBreakdown": failure_breakdown,
        "domainBreakdown": domain_breakdown,
    }


def _serialize_trace(r: QuantaTurnTraceDB) -> Dict[str, Any]:
    return {
        "id": r.id,
        "userId": r.user_id,
        "userEmail": r.user_email or "",
        "screen": r.screen or "dashboard",
        "userQuery": r.user_query,
        "assistantReply": r.assistant_reply,
        "routeMode": r.route_mode or "fallback_all",
        "domains": r.domains or [],
        "toolCount": int(r.tool_count or 0),
        "calledTools": r.called_tools or [],
        "toolErrors": r.tool_errors or [],
        "actionTypes": r.action_types or [],
        "latencyMs": int(r.latency_ms or 0),
        "promptTokens": int(r.prompt_tokens or 0),
        "completionTokens": int(r.completion_tokens or 0),
        "modelName": r.model_name or "",
        "verifierFlags": r.verifier_flags or [],
        "incidentTriggered": bool(r.incident_triggered),
        "autoScore": int(r.auto_score or 0),
        "verdict": r.verdict,
        "failCategory": r.fail_category or "",
        "failCategoryLabel": FAIL_CATEGORY_LABELS.get(r.fail_category or "", ""),
        "diagnosisNote": r.diagnosis_note or "",
        "userFeedback": r.user_feedback or "",
        "feedbackReason": r.feedback_reason or "",
        "resolutionStatus": r.resolution_status or "OPEN",
        "frozenInGate": bool(r.frozen_in_gate),
        "fixedVersion": r.fixed_version or "",
        "createdAt": r.created_at.isoformat() if r.created_at else "",
    }


def list_observatory_traces(
    db: Session,
    verdict: Optional[str] = None,
    domain: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    user_email: Optional[str] = None,
    days: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    feedback: Optional[str] = None,
    fail_category: Optional[str] = None,
    incident_only: Optional[bool] = None,
    limit: int = 40,
    offset: int = 0,
    max_limit: int = 100,
) -> Dict[str, Any]:
    ensure_observatory_schema()
    backfill_traces_from_history(db)
    q = db.query(QuantaTurnTraceDB)
    if verdict and verdict.upper() in ("PASS", "SUSPECT", "FAIL"):
        q = q.filter(QuantaTurnTraceDB.verdict == verdict.upper())
    elif verdict and verdict.upper() == "ISSUES":
        q = q.filter(QuantaTurnTraceDB.verdict.in_(["FAIL", "SUSPECT"]))
    if status and status.upper() in ("OPEN", "FROZEN_GATE", "FIXED", "IGNORED"):
        q = q.filter(QuantaTurnTraceDB.resolution_status == status.upper())
    if user_email and user_email.strip():
        q = q.filter(QuantaTurnTraceDB.user_email.ilike(f"%{user_email.strip()}%"))
    if days is not None and int(days) > 0:
        since_dt = _utc_now() - timedelta(days=max(1, min(365, int(days))))
        q = q.filter(QuantaTurnTraceDB.created_at >= since_dt)
    if date_from and date_from.strip():
        try:
            df = datetime.fromisoformat(date_from.strip().replace("Z", "+00:00"))
            if df.tzinfo is not None:
                df = df.astimezone(timezone.utc).replace(tzinfo=None)
            q = q.filter(QuantaTurnTraceDB.created_at >= df)
        except ValueError:
            pass
    if date_to and date_to.strip():
        try:
            dt_end = datetime.fromisoformat(date_to.strip().replace("Z", "+00:00"))
            if dt_end.tzinfo is not None:
                dt_end = dt_end.astimezone(timezone.utc).replace(tzinfo=None)
            q = q.filter(QuantaTurnTraceDB.created_at <= dt_end)
        except ValueError:
            pass
    fb_clean = str(feedback or "").strip().lower()
    if fb_clean in ("up", "down"):
        q = q.filter(QuantaTurnTraceDB.user_feedback == fb_clean)
    elif fb_clean == "none":
        q = q.filter((QuantaTurnTraceDB.user_feedback == "") | (QuantaTurnTraceDB.user_feedback.is_(None)))
    if fail_category and fail_category.strip():
        q = q.filter(QuantaTurnTraceDB.fail_category == fail_category.strip())
    if incident_only is True:
        q = q.filter(QuantaTurnTraceDB.incident_triggered.is_(True))
    if search and search.strip():
        like_pat = f"%{search.strip()}%"
        q = q.filter(
            (QuantaTurnTraceDB.user_query.ilike(like_pat))
            | (QuantaTurnTraceDB.user_email.ilike(like_pat))
            | (QuantaTurnTraceDB.diagnosis_note.ilike(like_pat))
        )

    scan_cap = max(300, min(2000, int(max_limit or 100) * 2))
    rows = q.order_by(desc(QuantaTurnTraceDB.created_at)).limit(scan_cap).all()
    if domain and domain.strip():
        dom_f = domain.strip()
        rows = [r for r in rows if isinstance(r.domains, list) and dom_f in r.domains]

    total = len(rows)
    cap = max(1, min(max(1, int(max_limit or 100)), int(limit or 40)))
    off = max(0, int(offset or 0))
    return {
        "total": total,
        "items": [_serialize_trace(r) for r in rows[off : off + cap]],
    }


def _revoke_episode_by_trace_id(trace_id: str) -> None:
    try:
        try:
            from .quanta_v3.episodic_memory import revoke_verified_episode
        except ImportError:
            try:
                from src.quanta_v3.episodic_memory import revoke_verified_episode
            except ImportError:
                from quanta_v3.episodic_memory import revoke_verified_episode
        revoke_verified_episode(trace_id)
    except Exception as exc:
        print(f"[OBSERVATORY] Could not revoke episode {trace_id}: {exc}")


def _record_episode_from_trace(
    trace_dict: Dict[str, Any],
    correction_note: str = "",
    auto_promote: bool = False,
) -> None:
    """Đẩy trace đã kiểm chứng sang Quanta v3 Episodic Memory (an toàn với lỗi import/IO)."""
    try:
        try:
            from .quanta_v3.episodic_memory import record_verified_episode
        except ImportError:
            try:
                from src.quanta_v3.episodic_memory import record_verified_episode
            except ImportError:
                from quanta_v3.episodic_memory import record_verified_episode
        record_verified_episode(trace_dict, correction_note=correction_note, auto_promote=auto_promote)
    except Exception as exc:
        print(f"[OBSERVATORY] Could not record verified episode: {exc}")


def freeze_trace_to_gate(db: Session, trace_id: str) -> Dict[str, Any]:
    ensure_observatory_schema()
    row = db.query(QuantaTurnTraceDB).filter(QuantaTurnTraceDB.id == trace_id).first()
    if not row:
        raise KeyError("Không tìm thấy trace_id")
    row.frozen_in_gate = True
    if row.resolution_status == "OPEN":
        row.resolution_status = "FROZEN_GATE"
    db.commit()

    case_entry = {
        "id": f"frozen-{row.id}",
        "traceId": row.id,
        "domain": (row.domains or ["general"])[0],
        "screen": row.screen or "dashboard",
        "query": row.user_query,
        "failCategory": row.fail_category or "",
        "diagnosisNote": row.diagnosis_note or "",
        "frozenAt": _utc_now().replace(microsecond=0).isoformat() + "Z",
    }

    evo_dir = _resolve_evo_dir()
    if evo_dir:
        try:
            f_path = evo_dir / "frozen_cases.json"
            existing = json.loads(f_path.read_text(encoding="utf-8")) if f_path.is_file() else {"frozenCases": []}
            cases = existing.get("frozenCases") or []
            if not any(c.get("traceId") == row.id for c in cases):
                cases.append(case_entry)
                f_path.write_text(json.dumps({"frozenCases": cases}, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            print(f"[OBSERVATORY] Could not write frozen_cases.json: {exc}")

    serialized = _serialize_trace(row)
    # Chống tự đầu độc Episodic Memory: KHÔNG BAO GIỜ promote trace FAIL/SUSPECT thành ACTIVE episode khi chưa có expectedPlan chuẩn
    if str(row.verdict or "").upper() == "PASS":
        _record_episode_from_trace(serialized, correction_note=str(row.diagnosis_note or ""))
    else:
        _revoke_episode_by_trace_id(str(row.id))
    return {"trace": serialized, "frozenCase": case_entry}


def resolve_trace(
    db: Session,
    trace_id: str,
    resolution_status: str = "FIXED",
    fixed_version: str = "",
    expected_plan: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    ensure_observatory_schema()
    row = db.query(QuantaTurnTraceDB).filter(QuantaTurnTraceDB.id == trace_id).first()
    if not row:
        raise KeyError("Không tìm thấy trace_id")
    clean_st = (resolution_status or "FIXED").strip().upper()
    if clean_st not in ("OPEN", "FROZEN_GATE", "FIXED", "IGNORED"):
        raise ValueError("Trạng thái resolutionStatus không hợp lệ")
    row.resolution_status = clean_st
    if fixed_version.strip():
        row.fixed_version = fixed_version.strip()[:40]
    db.commit()
    serialized = _serialize_trace(row)
    if clean_st == "FIXED":
        has_verified_plan = isinstance(expected_plan, list) and len(expected_plan) > 0
        if str(row.verdict or "").upper() == "PASS" or has_verified_plan:
            if has_verified_plan:
                serialized["executedPlan"] = expected_plan
            note = f"Fixed in {row.fixed_version}: {row.diagnosis_note or ''}".strip(": ")
            _record_episode_from_trace(serialized, correction_note=note)
        else:
            _revoke_episode_by_trace_id(str(row.id))
    return serialized


def get_release_gate_report(db: Session) -> Dict[str, Any]:
    ensure_observatory_schema()
    frozen_cnt = db.query(QuantaTurnTraceDB).filter(QuantaTurnTraceDB.frozen_in_gate.is_(True)).count()
    evo_dir = _resolve_evo_dir()
    report: Dict[str, Any] = {
        "gateVersion": "v2.0",
        "overallStatus": "PASSED",
        "checks": [],
        "thresholds": {},
        "frozenCasesCount": frozen_cnt,
    }
    if evo_dir and (evo_dir / "latest_gate.json").is_file():
        try:
            parsed = json.loads((evo_dir / "latest_gate.json").read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                report.update(parsed)
                report["frozenCasesCount"] = max(int(parsed.get("frozenCasesCount") or 0), frozen_cnt)
        except Exception:
            pass
    return report


def get_evolution_history(db: Session) -> List[Dict[str, Any]]:
    _seed_releases_if_empty(db)
    rows = db.query(QuantaEvolutionReleaseDB).order_by(QuantaEvolutionReleaseDB.created_at.asc()).all()
    return [
        {
            "id": r.id,
            "version": r.version,
            "title": r.title,
            "summary": r.summary or "",
            "commitRef": r.commit_ref or "",
            "jiraRefs": r.jira_refs or [],
            "metrics": r.metrics or {},
            "fixedIssues": r.fixed_issues or [],
            "gateStatus": r.gate_status or "PASSED",
            "createdAt": r.created_at.isoformat() if r.created_at else "",
        }
        for r in rows
    ]


def upsert_evolution_release(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    _seed_releases_if_empty(db)
    ver = str(payload.get("version") or "").strip()
    title = str(payload.get("title") or "").strip()
    if not ver or not title:
        raise ValueError("version và title là bắt buộc")
    row = db.query(QuantaEvolutionReleaseDB).filter(QuantaEvolutionReleaseDB.version == ver).first()
    if not row:
        row = QuantaEvolutionReleaseDB(
            id=f"rel-{uuid4().hex[:8]}",
            version=ver[:40],
            title=title[:200],
            summary=str(payload.get("summary") or ""),
            commit_ref=str(payload.get("commitRef") or "")[:80],
            jira_refs=payload.get("jiraRefs") or [],
            metrics=payload.get("metrics") or {},
            fixed_issues=payload.get("fixedIssues") or [],
            gate_status=str(payload.get("gateStatus") or "PASSED"),
        )
        db.add(row)
    else:
        row.title = title[:200]
        row.summary = str(payload.get("summary") or row.summary or "")
        if payload.get("commitRef"):
            row.commit_ref = str(payload["commitRef"])[:80]
        if payload.get("jiraRefs") is not None:
            row.jira_refs = payload["jiraRefs"]
        if payload.get("metrics") is not None:
            row.metrics = payload["metrics"]
        if payload.get("fixedIssues") is not None:
            row.fixed_issues = payload["fixedIssues"]
        if payload.get("gateStatus"):
            row.gate_status = str(payload["gateStatus"])
    db.commit()
    return {
        "id": row.id,
        "version": row.version,
        "title": row.title,
        "summary": row.summary or "",
        "commitRef": row.commit_ref or "",
        "jiraRefs": row.jira_refs or [],
        "metrics": row.metrics or {},
        "fixedIssues": row.fixed_issues or [],
        "gateStatus": row.gate_status,
        "createdAt": row.created_at.isoformat() if row.created_at else "",
    }
