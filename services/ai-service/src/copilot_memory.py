# -*- coding: utf-8 -*-
"""
Quanta Long-Term Memory Engine (Trí nhớ dài hạn 3 lớp):
- Lớp 1: Tóm tắt cuốn chiếu (Rolling Conversation Summary) khi hội thoại vượt quá cửa sổ ngắn hạn.
- Lớp 2: Tool `search_chat_history` tra cứu toàn bộ lịch sử đã lưu trong CopilotChatMessageDB.
- Lớp 3: Tool chủ động `save_user_memory` / `forget_user_memory` lưu & xóa ghi nhớ học thuật lâu dài.
"""

import asyncio
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

try:
    from .database import SessionLocal, engine as default_engine
    from .models import CopilotChatMessageDB, UserAcademicMemoryDB
except ImportError:
    from src.database import SessionLocal, engine as default_engine
    from src.models import CopilotChatMessageDB, UserAcademicMemoryDB

try:
    from zoneinfo import ZoneInfo
    VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
except Exception:
    VN_TZ = timezone(timedelta(hours=7))

_SCHEMA_ENSURED = False
_SUMMARY_LOCKS: Dict[str, asyncio.Lock] = {}
_FOLLOWUPS_TAG_RE = re.compile(r"\s*\[\[\s*FOLLOWUPS\s*:.*?\]\]\s*", re.IGNORECASE | re.DOTALL)
_PREV_EVAL_TAG_RE = re.compile(r"\s*\[\[\s*PREV_EVAL\s*:.*?\]\]\s*", re.IGNORECASE | re.DOTALL)
_RECOVERY_NOISE_PREFIXES = (
    "[QUANTA_INCIDENT_RECOVERY]",
    "🛠️ [Tự động thức giấc xử lý sự cố]",
    "🛠️ [Bán theo dõi]",
    "🛠️ *[Bán theo dõi]",
)


def _is_recovery_noise(txt: str) -> bool:
    s = (txt or "").strip()
    return any(s.startswith(p) for p in _RECOVERY_NOISE_PREFIXES)


def _clean_summary_text(txt: str) -> str:
    return _PREV_EVAL_TAG_RE.sub("", _FOLLOWUPS_TAG_RE.sub("", str(txt or ""))).strip()


def _strip_accents(value: str) -> str:
    if not value:
        return ""
    norm = unicodedata.normalize("NFD", value)
    stripped = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d").replace("Đ", "D").lower().strip()


def ensure_ai_memory_schema(engine: Any = None) -> None:
    """Bổ sung an toàn các cột mới cho UserAcademicMemoryDB trên SQLite/PostgreSQL cũ."""
    global _SCHEMA_ENSURED
    target_engine = engine or default_engine
    try:
        insp = inspect(target_engine)
        if not insp.has_table("user_academic_memories"):
            return
        cols = {c["name"] for c in insp.get_columns("user_academic_memories")}
        with target_engine.begin() as conn:
            if "conversation_summary" not in cols:
                conn.execute(text("ALTER TABLE user_academic_memories ADD COLUMN conversation_summary TEXT"))
            if "summarized_until_count" not in cols:
                conn.execute(text("ALTER TABLE user_academic_memories ADD COLUMN summarized_until_count INTEGER DEFAULT 0"))
        _SCHEMA_ENSURED = True
    except Exception as exc:
        print(f"[COPILOT-MEMORY] Schema check warning: {exc}")


def _ensure_schema_once() -> None:
    if not _SCHEMA_ENSURED:
        ensure_ai_memory_schema(default_engine)


def get_user_memory_dict(db: Session, effective_user_id: str) -> Dict[str, Any]:
    _ensure_schema_once()
    mem = db.query(UserAcademicMemoryDB).filter(UserAcademicMemoryDB.user_id == effective_user_id).first()
    if not mem:
        return {}
    return {
        "userId": mem.user_id,
        "subject_areas": mem.subject_areas or [],
        "preferred_bloom_ratio": mem.preferred_bloom_ratio,
        "preferred_difficulty": mem.preferred_difficulty,
        "pedagogical_style": mem.pedagogical_style,
        "recent_edits": mem.recent_edits or [],
        "custom_notes": mem.custom_notes or [],
        "conversation_summary": _clean_summary_text(mem.conversation_summary or ""),
        "summarized_until_count": mem.summarized_until_count or 0,
        "interaction_count": mem.interaction_count or 0,
        "updated_at": mem.updated_at.isoformat() if mem.updated_at else None,
    }


def _get_or_create_memory(db: Session, user_id: str) -> UserAcademicMemoryDB:
    _ensure_schema_once()
    mem = db.query(UserAcademicMemoryDB).filter(UserAcademicMemoryDB.user_id == user_id).first()
    if not mem:
        mem = UserAcademicMemoryDB(
            user_id=user_id,
            subject_areas=[],
            recent_edits=[],
            custom_notes=[],
            conversation_summary="",
            summarized_until_count=0,
            interaction_count=0,
        )
        db.add(mem)
    return mem


def learn_from_interaction(
    db: Session,
    effective_user_id: str,
    message: str,
    context: Dict[str, Any],
    actions: Optional[List[Dict[str, Any]]] = None,
) -> None:
    try:
        mem = _get_or_create_memory(db, effective_user_id)
        mem.interaction_count = (mem.interaction_count or 0) + 1

        doc_name = context.get("documentName") or context.get("document_name")
        if doc_name and isinstance(doc_name, str):
            clean_doc = re.sub(r"\.(pdf|docx?|txt)$", "", doc_name.strip(), flags=re.IGNORECASE)
            is_export_artifact = bool(re.match(r"^(?:QuizGen_AI_DeThi|De_Thi_|QuizGen_Bundle)", clean_doc, re.IGNORECASE))
            subjects = list(mem.subject_areas or [])
            if clean_doc and not is_export_artifact and clean_doc not in subjects:
                subjects.append(clean_doc)
                mem.subject_areas = subjects[-15:]

        clean_msg = (message or "").strip()
        pref_triggers = [
            "tôi dạy", "em dạy", "mình dạy", "ưu tiên", "phong cách", "luôn dùng",
            "không dùng", "thích câu hỏi", "giải thích ngắn", "giải thích chi tiết",
            "tập trung vào", "chú trọng", "mức độ khó", "always use", "prefer",
        ]
        if clean_msg and len(clean_msg) <= 280 and any(t in clean_msg.lower() for t in pref_triggers):
            notes = list(mem.custom_notes or [])
            if clean_msg not in notes:
                notes.append(clean_msg)
                mem.custom_notes = notes[-30:]

        for act in (actions or []):
            atype = act.get("type")
            adata = act.get("data") or {}
            if atype == "exam_blueprint" and isinstance(adata.get("bloomRatio"), dict):
                mem.preferred_bloom_ratio = adata["bloomRatio"]
            elif atype == "patch_question" and adata.get("diffSummary"):
                edits = list(mem.recent_edits or [])
                summary = str(adata["diffSummary"]).strip()
                if summary and summary not in edits:
                    edits.append(summary)
                    mem.recent_edits = edits[-12:]

        mem.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
    except Exception as mem_err:
        db.rollback()
        print(f"[COPILOT-MEMORY] Learn warning: {mem_err}")


def reset_conversation_summary(db: Session, effective_user_id: str) -> None:
    _ensure_schema_once()
    try:
        mem = db.query(UserAcademicMemoryDB).filter(UserAcademicMemoryDB.user_id == effective_user_id).first()
        if mem:
            mem.conversation_summary = ""
            mem.summarized_until_count = 0
            mem.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.commit()
    except Exception as exc:
        db.rollback()
        print(f"[COPILOT-MEMORY] Reset summary warning: {exc}")


_INTERNAL_CONTEXT_NOTE_RE = re.compile(r"\n?\(Ghi chú ngữ cảnh nội bộ[^)]*\)", re.IGNORECASE)
_FE_CONFIRM_BADGE_RE = re.compile(r"\n*\s*>\s*\*\*✓\s*Đã\s+(?:xác nhận|thực thi)[^\n]*\*\*", re.IGNORECASE)


def _norm_ws(txt: str) -> str:
    cleaned = _FE_CONFIRM_BADGE_RE.sub("", str(txt or ""))
    cleaned = _INTERNAL_CONTEXT_NOTE_RE.sub("", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def load_authoritative_recent_history(
    db: Session,
    effective_user_id: str,
    fallback_history: Optional[List[Dict[str, Any]]] = None,
    limit: int = 12,
) -> List[Dict[str, Any]]:
    """Ưu tiên nối từ lịch sử mới nhất lưu bền vững trong DB để không bị đứt mạch khi chuyển tab/reload, nhưng tôn trọng fallback_history nếu caller truyền ngữ cảnh riêng chưa có trong DB."""
    fb_clean = [
        item for item in (fallback_history or [])
        if isinstance(item, dict) and str(item.get("content") or "").strip()
    ]
    try:
        rows = (
            db.query(CopilotChatMessageDB)
            .filter(CopilotChatMessageDB.user_id == effective_user_id)
            .order_by(CopilotChatMessageDB.created_at.desc())
            .limit(limit)
            .all()
        )
        if rows:
            ordered = list(reversed(rows))
            if fb_clean:
                last_fb = _norm_ws(str(fb_clean[-1].get("content") or ""))
                db_tails = [_norm_ws(str(r.content or "")) for r in ordered[-6:]]
                if last_fb and not any(last_fb == dt for dt in db_tails if dt):
                    return fb_clean[-limit:]
            history_out: List[Dict[str, Any]] = []
            claim_ui_re = re.compile(
                r"(?:đang|đã|vừa)\s+(?:điều\s+khiển\s+bàn\s+tay\s+ảo|cho\s+bàn\s+tay\s+ảo|gửi\s+tin\s+nhắn|phát\s+sóng|"
                r"duyệt\s+toàn\s+bộ|chuyển\s+(?:sang|thầy|cô)|mở\s+màn\s+hình|xuất\s+(?:file|đề)|đăng\s+bài)",
                re.IGNORECASE,
            )
            for r in ordered:
                txt = str(r.content or "").strip()
                if not txt:
                    continue
                role_val = r.role or "user"
                if role_val == "assistant":
                    acts = r.actions if isinstance(r.actions, list) else []
                    if acts:
                        act_tags: List[str] = []
                        for a in acts[:6]:
                            if not isinstance(a, dict):
                                continue
                            ad = a.get("data") if isinstance(a.get("data"), dict) else {}
                            vh = ad.get("actionType") or a.get("type") or "action"
                            tgt = (ad.get("payload") or {}).get("targetName") or ad.get("targetName") or ""
                            act_tags.append(f"{vh}({tgt})" if tgt else str(vh))
                        if len(acts) > 6:
                            act_tags.append(f"+{len(acts) - 6} hành động")
                        if act_tags:
                            txt += f"\n(Ghi chú ngữ cảnh nội bộ — KHÔNG chép lại ra câu trả lời: đã gọi {', '.join(act_tags)})"
                    elif claim_ui_re.search(txt):
                        txt += "\n(Ghi chú ngữ cảnh nội bộ — KHÔNG chép lại: lượt trên có 0 action được thực thi)"
                entry: Dict[str, Any] = {"role": role_val, "content": txt}
                att_list = getattr(r, "attachments", None)
                if isinstance(att_list, list) and att_list:
                    entry["attachments"] = att_list
                created_at = getattr(r, "created_at", None)
                if created_at is not None and hasattr(created_at, "isoformat"):
                    entry["createdAt"] = created_at.isoformat()
                history_out.append(entry)
            return history_out
    except Exception as exc:
        print(f"[COPILOT-MEMORY] Warning loading authoritative history: {exc}")
    return list(fallback_history or [])[-limit:]


def search_chat_history_tool(user_id: str, query: str = "", limit: int = 8) -> Dict[str, Any]:
    """Lớp 2: Tra cứu toàn bộ lịch sử trò chuyện đã lưu trong CopilotChatMessageDB."""
    db = SessionLocal()
    try:
        capped_limit = max(1, min(int(limit or 8), 20))
        q_raw = (query or "").strip()
        q_norm = _strip_accents(q_raw)
        tokens = [t for t in re.split(r"\s+", q_norm) if len(t) >= 2]

        rows = (
            db.query(CopilotChatMessageDB)
            .filter(CopilotChatMessageDB.user_id == user_id)
            .order_by(CopilotChatMessageDB.created_at.desc())
            .limit(400)
            .all()
        )

        matched: List[Dict[str, Any]] = []
        for r in rows:
            text_val = str(r.content or "")
            if _is_recovery_noise(text_val):
                continue
            hay = _strip_accents(text_val)
            if q_norm:
                score = 0
                if q_norm in hay:
                    score += 5
                for tok in tokens:
                    if tok in hay:
                        score += 1
                if score == 0:
                    continue
            else:
                score = 1

            ts_vn = ""
            if r.created_at:
                dt = r.created_at
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                ts_vn = dt.astimezone(VN_TZ).strftime("%d/%m/%Y %H:%M")

            action_names = []
            if isinstance(r.actions, list):
                for a in r.actions[:4]:
                    if isinstance(a, dict) and a.get("type"):
                        atype = a.get("type")
                        adata = a.get("data") if isinstance(a.get("data"), dict) else {}
                        summary = adata.get("intentSummary") or adata.get("actionType") or adata.get("title") or atype
                        action_names.append(f"{atype}:{summary}")

            matched.append(
                {
                    "_score": score,
                    "_ts": r.created_at.isoformat() if r.created_at else "",
                    "time": ts_vn,
                    "role": r.role,
                    "screen": r.screen or "",
                    "content": text_val[:420] + ("..." if len(text_val) > 420 else ""),
                    "actions": action_names,
                }
            )

        if q_norm:
            matched.sort(key=lambda x: (x["_score"], x["_ts"]), reverse=True)
        else:
            matched = matched[:capped_limit]

        results = [
            {k: v for k, v in item.items() if not k.startswith("_")}
            for item in matched[:capped_limit]
        ]
        return {
            "query": q_raw,
            "totalMatched": len(matched),
            "messages": results,
            "hint": "Dùng đúng ngày giờ và nội dung trích lục ở đây để trả lời chính xác cho người dùng."
            if results
            else "Không tìm thấy tin nhắn cũ nào khớp từ khóa này trong lịch sử đã lưu.",
        }
    finally:
        db.close()


def save_user_memory_tool(
    user_id: str,
    note: Optional[str] = None,
    subject: Optional[str] = None,
    pedagogical_style: Optional[str] = None,
    preferred_difficulty: Optional[str] = None,
    preferred_bloom_ratio: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Lớp 3: Quanta chủ động ghi nhớ sở thích, quy ước, thông tin giảng dạy dài hạn của giảng viên."""
    db = SessionLocal()
    try:
        mem = _get_or_create_memory(db, user_id)
        saved_fields: List[str] = []

        if note and str(note).strip():
            clean_note = str(note).strip()[:300]
            notes = list(mem.custom_notes or [])
            norm_new = _strip_accents(clean_note)
            notes = [n for n in notes if _strip_accents(str(n)) != norm_new]
            notes.append(clean_note)
            mem.custom_notes = notes[-30:]
            saved_fields.append(f"note='{clean_note}'")

        if subject and str(subject).strip():
            clean_sub = str(subject).strip()[:120]
            subs = list(mem.subject_areas or [])
            if clean_sub not in subs:
                subs.append(clean_sub)
                mem.subject_areas = subs[-15:]
            saved_fields.append(f"subject='{clean_sub}'")

        if pedagogical_style and str(pedagogical_style).strip():
            mem.pedagogical_style = str(pedagogical_style).strip()[:300]
            saved_fields.append("pedagogical_style")

        if preferred_difficulty and str(preferred_difficulty).strip():
            mem.preferred_difficulty = str(preferred_difficulty).strip()[:50]
            saved_fields.append("preferred_difficulty")

        if isinstance(preferred_bloom_ratio, dict) and preferred_bloom_ratio:
            mem.preferred_bloom_ratio = preferred_bloom_ratio
            saved_fields.append("preferred_bloom_ratio")

        if not saved_fields:
            return {"status": "ignored", "error": "Cần cung cấp ít nhất 1 thông tin (note, subject, pedagogical_style, preferred_difficulty hoặc preferred_bloom_ratio) để ghi nhớ."}

        mem.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        return {
            "status": "saved",
            "saved": saved_fields,
            "totalNotes": len(mem.custom_notes or []),
            "memory": get_user_memory_dict(db, user_id),
        }
    except Exception as exc:
        db.rollback()
        return {"status": "error", "error": str(exc)}
    finally:
        db.close()


def forget_user_memory_tool(user_id: str, query: Optional[str] = None, reset_style: bool = False) -> Dict[str, Any]:
    """Lớp 3: Quên / xóa ghi nhớ cũ theo từ khóa hoặc đặt lại phong cách khi giảng viên yêu cầu."""
    _ensure_schema_once()
    db = SessionLocal()
    try:
        mem = db.query(UserAcademicMemoryDB).filter(UserAcademicMemoryDB.user_id == user_id).first()
        if not mem:
            return {"status": "empty", "removedCount": 0}

        removed = 0
        q_norm = _strip_accents(query or "")
        if q_norm:
            orig_notes = list(mem.custom_notes or [])
            new_notes = [n for n in orig_notes if q_norm not in _strip_accents(str(n))]
            removed += len(orig_notes) - len(new_notes)
            mem.custom_notes = new_notes

            orig_subs = list(mem.subject_areas or [])
            new_subs = [s for s in orig_subs if q_norm not in _strip_accents(str(s))]
            removed += len(orig_subs) - len(new_subs)
            mem.subject_areas = new_subs

        if reset_style:
            mem.pedagogical_style = None
            mem.preferred_difficulty = None
            mem.preferred_bloom_ratio = None
            removed += 1

        mem.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        return {
            "status": "updated",
            "removedCount": removed,
            "remainingNotes": len(mem.custom_notes or []),
        }
    except Exception as exc:
        db.rollback()
        return {"status": "error", "error": str(exc)}
    finally:
        db.close()


def _fallback_condense_summary(prev_summary: str, chunk_rows: List[CopilotChatMessageDB]) -> str:
    snippets: List[str] = []
    if prev_summary:
        snippets.append(prev_summary.strip())
    for row in chunk_rows[-10:]:
        role_lbl = "GV" if row.role == "user" else "Quanta"
        txt = re.sub(r"\s+", " ", str(row.content or "")).strip()
        if not txt or _is_recovery_noise(txt):
            continue
        txt = _clean_summary_text(txt)
        snippets.append(f"- {role_lbl}: {txt[:160]}")
    combined = "\n".join(snippets)
    return _clean_summary_text(combined)[-1200:]


async def update_rolling_conversation_summary(
    user_id: str,
    generator: Any = None,
    skip_llm: bool = False,
) -> None:
    """
    Lớp 1: Tóm tắt cuốn chiếu không chặn luồng chính khi lịch sử hội thoại vượt quá 12 tin nhắn.
    Luôn đóng DB session trước khi await tác vụ mạng để tránh giữ Postgres connection khi Gemini chờ.
    """
    lock = _SUMMARY_LOCKS.setdefault(user_id, asyncio.Lock())
    async with lock:
        prev_summary = ""
        target_end = 0
        transcript_lines: List[str] = []
        fallback_rows: List[Tuple[str, str]] = []

        db = SessionLocal()
        try:
            total = (
                db.query(CopilotChatMessageDB)
                .filter(CopilotChatMessageDB.user_id == user_id)
                .count()
            )
            if total <= 12:
                return

            mem = _get_or_create_memory(db, user_id)
            already = int(mem.summarized_until_count or 0)
            target_end = total - 10
            if target_end - already < 10:
                return

            rows = (
                db.query(CopilotChatMessageDB)
                .filter(CopilotChatMessageDB.user_id == user_id)
                .order_by(CopilotChatMessageDB.created_at.asc())
                .offset(already)
                .limit(target_end - already)
                .all()
            )
            if not rows:
                return

            prev_summary = _clean_summary_text(mem.conversation_summary or "")
            for r in rows:
                txt = _clean_summary_text(re.sub(r"\s+", " ", str(r.content or "")).strip())
                if not txt or _is_recovery_noise(txt):
                    continue
                who = "Giảng viên" if r.role == "user" else "Quanta"
                transcript_lines.append(f"{who} [{r.screen or ''}]: {txt[:280]}")
                fallback_rows.append((who, txt))
        except Exception as exc:
            print(f"[COPILOT-MEMORY] Rolling summary read warning: {exc}")
            return
        finally:
            db.close()

        new_summary = ""
        if (
            not skip_llm
            and transcript_lines
            and generator
            and (getattr(generator, "api_keys", None) or getattr(generator, "model", None))
        ):
            prompt = (
                "Hãy tóm tắt ngắn gọn (tối đa 8 gạch đầu dòng tiếng Việt, <= 1000 ký tự, KHÔNG chèn thẻ [[FOLLOWUPS]]) "
                "những thông tin cốt lõi cần nhớ dài hạn từ mạch hội thoại dưới đây "
                "(giáo trình, đề thi, nhóm Q-Group, đồng nghiệp, quyết định đã chốt, việc đang dở).\n\n"
                f"TÓM TẮT CŨ:\n{prev_summary or '(Chưa có)'}\n\n"
                "DIỄN BIẾN MỚI CẦN GỘP:\n" + "\n".join(transcript_lines)
            )
            try:
                from google import genai
                from google.genai import types
                try:
                    from .generator import get_genai_client_for_key
                except ImportError:
                    from src.generator import get_genai_client_for_key

                def _run_clean_summary():
                    active_key = generator._get_active_key() if hasattr(generator, "_get_active_key") else None
                    cand_model = getattr(generator, "model_name", "gemini-2.5-flash") or "gemini-2.5-flash"
                    client = get_genai_client_for_key(active_key) if active_key else None
                    if client is None or not hasattr(client, "models"):
                        fallback_client = getattr(generator, "model", None)
                        client = fallback_client if hasattr(fallback_client, "models") else None
                    if client is None:
                        client = genai.Client(api_key=active_key) if active_key else genai.Client()
                    cfg = types.GenerateContentConfig(
                        http_options=types.HttpOptions(timeout=20_000),
                    )
                    return client.models.generate_content(
                        model=cand_model,
                        contents=prompt,
                        config=cfg,
                    )

                resp = await asyncio.to_thread(_run_clean_summary)
                cand = _clean_summary_text(getattr(resp, "text", "") or "")
                if cand:
                    new_summary = cand[:1400]
            except Exception:
                new_summary = ""

        if not new_summary:
            from types import SimpleNamespace
            pseudo_rows = [
                SimpleNamespace(role="user" if who == "Giảng viên" else "assistant", content=txt)
                for who, txt in fallback_rows
            ]
            new_summary = _fallback_condense_summary(prev_summary, pseudo_rows)

        save_db = SessionLocal()
        try:
            mem = _get_or_create_memory(save_db, user_id)
            mem.conversation_summary = _clean_summary_text(new_summary)[:1400]
            mem.summarized_until_count = target_end
            mem.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            save_db.commit()
        except Exception as exc:
            save_db.rollback()
            print(f"[COPILOT-MEMORY] Rolling summary warning: {exc}")
        finally:
            save_db.close()
