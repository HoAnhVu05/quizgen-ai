# -*- coding: utf-8 -*-
"""Document, AI job, and Redis batch pipeline collectors for Admin NOC."""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger("admin-service.pipelines")


def _parse_iso_dt(raw: Any) -> Optional[datetime]:
    if not raw:
        return None
    s = str(raw).strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        clean = s.replace("Z", "").split("+")[0].split(".")[0]
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(clean, fmt)
            except Exception:
                pass
        return None


def collect_document_pipelines(
    doc_conn: Any,
    rag_conn: Any,
    now_dt: datetime,
    resolve_user: Any,
) -> Dict[str, Any]:
    _resolve_user = resolve_user
    chunks_by_doc: Dict[str, int] = {}
    doc_names_map: Dict[str, str] = {}
    vector_indexed_at: Dict[str, datetime] = {}
    if rag_conn:
        try:
            for vr in rag_conn.execute("SELECT document_id, indexed_at FROM vector_indexes").fetchall():
                if vr["document_id"] and vr["indexed_at"]:
                    dt_v = _parse_iso_dt(vr["indexed_at"])
                    if dt_v:
                        vector_indexed_at[vr["document_id"]] = dt_v
        except Exception:
            pass
        finally:
            rag_conn.close()

    documents_list = []
    active_count = 0
    completed_count = 0
    stalled_count = 0
    parse_pages_sum = 0
    parse_sec_sum = 0.0
    embed_chunks_sum = 0
    embed_sec_sum = 0.0
    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)

    if doc_conn:
        try:
            cursor = doc_conn.cursor()
            try:
                for cr in cursor.execute("SELECT document_id, COUNT(*) AS cnt FROM document_chunks GROUP BY document_id").fetchall():
                    chunks_by_doc[cr["document_id"]] = int(cr["cnt"] or 0)
            except Exception:
                pass

            cursor.execute("""
                SELECT id, user_id, name, file_size, total_pages, chapters_count,
                       status, progress, error_message, created_at, updated_at
                FROM documents
                ORDER BY
                    CASE
                        WHEN status IN ('uploading', 'extracting', 'embedding') THEN 0
                        WHEN status = 'error' THEN 1
                        ELSE 2
                    END ASC,
                    COALESCE(updated_at, created_at) DESC
                LIMIT 35
            """)
            rows = cursor.fetchall()

            for r in rows:
                doc_names_map[r["id"]] = r["name"]
                status_val = r["status"] or "ready"
                prog_val = r["progress"] if r["progress"] is not None else 100
                err_msg = r["error_message"]

                c_dt = _parse_iso_dt(r["created_at"])
                u_dt = _parse_iso_dt(r["updated_at"])
                v_dt = vector_indexed_at.get(r["id"])
                elapsed_sec: Optional[int] = None
                is_running = status_val in ["extracting", "embedding", "uploading"]

                if c_dt:
                    if status_val == "ready":
                        end_dt = v_dt or u_dt
                        if end_dt:
                            diff = int((end_dt - c_dt).total_seconds())
                            # Chỉ ghi nhận thời lượng chạy thực tế trong 1 phiên (<= 3600s); tránh 1,641,416s khi giáo trình được reprocess sau nhiều ngày
                            if 0 <= diff <= 3600:
                                elapsed_sec = diff
                    elif is_running:
                        base_dt = u_dt if (u_dt and u_dt >= c_dt) else c_dt
                        diff = max(1, int((now_dt - base_dt).total_seconds()))
                        elapsed_sec = diff if diff <= 86400 else None
                    elif status_val == "error":
                        base_dt = u_dt or c_dt
                        diff = int((base_dt - c_dt).total_seconds())
                        if 0 <= diff <= 3600:
                            elapsed_sec = diff

                # Collect measured parsing & embedding velocities only from real positive durations
                pages_cnt = int(r["total_pages"] or 0)
                chunks_cnt = chunks_by_doc.get(r["id"], 0)
                if status_val == "ready" and elapsed_sec and 0 < elapsed_sec <= 3600:
                    if pages_cnt > 0:
                        parse_pages_sum += pages_cnt
                        parse_sec_sum += float(elapsed_sec)
                    if chunks_cnt > 0:
                        embed_end = v_dt or u_dt
                        if c_dt and embed_end:
                            e_diff = (embed_end - c_dt).total_seconds()
                            if 0 < e_diff <= 3600:
                                embed_chunks_sum += chunks_cnt
                                embed_sec_sum += float(e_diff)

                is_running = status_val in ["extracting", "embedding", "uploading"]
                raw_idle_sec = (
                    max(1, int((now_dt - (u_dt if (u_dt and u_dt >= c_dt) else c_dt)).total_seconds()))
                    if (is_running and c_dt)
                    else None
                )
                is_stalled = is_running and raw_idle_sec is not None and raw_idle_sec > 300
                is_dead_zombie = is_running and raw_idle_sec is not None and raw_idle_sec > 1800

                if is_running and not is_dead_zombie:
                    active_count += 1
                elif status_val == "ready":
                    completed_count += 1

                if status_val == "error" or is_stalled:
                    stalled_count += 1

                u_info = _resolve_user(r["user_id"])

                if status_val == "ready":
                    stage_text = "Hoàn tất 100% (Sẵn sàng sinh đề)"
                    diag_note = f"Đã nạp {chunks_cnt} chunks vào kho tri thức" if chunks_cnt > 0 else "Hoàn tất xử lý tài liệu"
                elif status_val == "error":
                    stage_text = "Gặp sự cố gián đoạn"
                    diag_note = err_msg or "Lỗi xử lý tài liệu hoặc kết nối dịch vụ"
                elif status_val == "extracting":
                    if prog_val <= 15:
                        stage_text = "Hàng đợi tiếp nhận (Chờ bộ phân tích)"
                        diag_note = "Đang xếp hàng điều phối bóc tách an toàn phần cứng"
                    else:
                        stage_text = f"Bóc tách văn bản PyMuPDF ({pages_cnt} trang)"
                        diag_note = "Đang chạy bộ phân tích cú pháp PDF đa luồng"
                elif status_val == "embedding":
                    if prog_val >= 80:
                        stage_text = f"Lập chỉ mục Vector RAG ({r['chapters_count'] or 0} chương)"
                        diag_note = "Đang tính toán vector ngữ nghĩa E5 Đa ngữ INT8"
                    else:
                        stage_text = f"Hàng đợi điều phối AI ({r['chapters_count'] or 0} chương)"
                        diag_note = "Đang xếp hàng chờ tài nguyên nhúng vector"
                else:
                    stage_text = "Đang chuẩn bị tiếp nhận"
                    diag_note = "Tệp đang tải vào hàng đợi xử lý"

                documents_list.append({
                    "id": r["id"],
                    "type": "document",
                    "userId": r["user_id"],
                    "userName": u_info["name"],
                    "userEmail": u_info["email"],
                    "userRole": u_info["role"],
                    "userDept": u_info["department"],
                    "title": r["name"],
                    "fileSize": r["file_size"],
                    "totalPages": r["total_pages"],
                    "chaptersCount": r["chapters_count"],
                    "status": status_val,
                    "progress": prog_val,
                    "stage": stage_text,
                    "elapsedSeconds": elapsed_sec,
                    "isStalled": is_stalled,
                    "errorMessage": err_msg,
                    "diagnosticNote": diag_note,
                    "createdAt": str(r["created_at"]) if r["created_at"] else "",
                    "updatedAt": str(r["updated_at"]) if r["updated_at"] else ""
                })
        except Exception as e:
            logger.error(f"[ADMIN LIVE PIPELINE] Lỗi truy vấn documents.db: {e}")
        finally:
            doc_conn.close()
    return {
        "documents_list": documents_list,
        "doc_names_map": doc_names_map,
        "active_count": active_count,
        "completed_count": completed_count,
        "stalled_count": stalled_count,
        "parse_pages_sum": parse_pages_sum,
        "parse_sec_sum": parse_sec_sum,
        "embed_chunks_sum": embed_chunks_sum,
        "embed_sec_sum": embed_sec_sum,
    }


def collect_ai_and_batch_pipelines(
    ai_conn: Any,
    now_dt: datetime,
    resolve_user: Any,
    state: Dict[str, Any],
) -> int:
    _resolve_user = resolve_user
    documents_list = state["documents_list"]
    doc_names_map = state["doc_names_map"]
    active_count = state["active_count"]
    completed_count = state["completed_count"]
    stalled_count = state["stalled_count"]
    # Thống kê tiến trình sinh câu hỏi AI thực tế từ ai.db (generation_jobs)
    if ai_conn:
        try:
            import json as _json
            cursor = ai_conn.cursor()
            cursor.execute("""
                SELECT id, user_id, document_id, chapters, total_requested, total_generated,
                       status, llm_provider, model_version, prompt_tokens, completion_tokens,
                       error_message, created_at, completed_at
                FROM generation_jobs
                ORDER BY created_at DESC
                LIMIT 30
            """)
            for jr in cursor.fetchall():
                ju_info = _resolve_user(jr["user_id"])
                c_dt = _parse_iso_dt(jr["created_at"])
                done_dt = _parse_iso_dt(jr["completed_at"])
                j_elapsed: Optional[int] = None
                j_status_raw = str(jr["status"] or "").lower()

                if c_dt:
                    if j_status_raw in ("completed", "ready", "success", "done"):
                        if done_dt:
                            diff = int((done_dt - c_dt).total_seconds())
                            if 0 <= diff <= 3600:
                                j_elapsed = diff
                    elif j_status_raw in ("running", "processing", "pending", "queued"):
                        diff = max(1, int((now_dt - c_dt).total_seconds()))
                        j_elapsed = diff if diff <= 86400 else None

                chap_count = 0
                if jr["chapters"]:
                    try:
                        parsed_ch = _json.loads(jr["chapters"]) if isinstance(jr["chapters"], str) else jr["chapters"]
                        if isinstance(parsed_ch, list):
                            chap_count = len(parsed_ch)
                    except Exception:
                        chap_count = 0

                if j_status_raw in ("completed", "ready", "success", "done"):
                    mapped_status = "ready"
                    j_prog = 100
                    completed_count += 1
                    stage_lbl = f"Sinh {jr['total_generated'] or 0}/{jr['total_requested'] or 0} câu hỏi hoàn tất"
                elif j_status_raw in ("failed", "error", "cancelled"):
                    mapped_status = "error"
                    j_prog = 0
                    stalled_count += 1
                    stage_lbl = "Tác vụ sinh câu hỏi AI gặp lỗi"
                else:
                    mapped_status = "generating"
                    req_cnt = int(jr["total_requested"] or 0)
                    gen_cnt = int(jr["total_generated"] or 0)
                    j_prog = min(95, int((gen_cnt / req_cnt) * 100)) if req_cnt > 0 else 50
                    stage_lbl = f"Đang sinh câu hỏi AI ({gen_cnt}/{req_cnt} câu)"

                raw_job_idle_sec = (
                    max(1, int((now_dt - c_dt).total_seconds()))
                    if (mapped_status == "generating" and c_dt)
                    else None
                )
                is_job_stalled = mapped_status == "generating" and raw_job_idle_sec is not None and raw_job_idle_sec > 300
                is_job_zombie = mapped_status == "generating" and raw_job_idle_sec is not None and raw_job_idle_sec > 1800
                if mapped_status == "generating" and not is_job_zombie:
                    active_count += 1
                if is_job_stalled:
                    stalled_count += 1

                tot_tok = int(jr["prompt_tokens"] or 0) + int(jr["completion_tokens"] or 0)
                model_lbl = jr["model_version"] or jr["llm_provider"] or "LLM"
                doc_title = doc_names_map.get(jr["document_id"]) or f"Tác vụ AI #{str(jr['id'])[:8]}"
                diag_parts = [f"Model: {model_lbl}", f"Sinh {jr['total_generated'] or 0}/{jr['total_requested'] or 0} câu"]
                if tot_tok > 0:
                    diag_parts.append(f"{tot_tok:,} tokens")
                if jr["error_message"]:
                    diag_parts.append(f"Lỗi: {jr['error_message']}")

                documents_list.append({
                    "id": jr["id"],
                    "type": "exam",
                    "userId": jr["user_id"],
                    "userName": ju_info["name"],
                    "userEmail": ju_info["email"],
                    "userRole": ju_info["role"],
                    "userDept": ju_info["department"],
                    "title": doc_title,
                    "fileSize": f"{jr['total_generated'] or 0} câu hỏi",
                    "totalPages": None,
                    "chaptersCount": chap_count,
                    "status": mapped_status,
                    "progress": j_prog,
                    "stage": stage_lbl,
                    "elapsedSeconds": j_elapsed,
                    "isStalled": is_job_stalled,
                    "errorMessage": jr["error_message"],
                    "diagnosticNote": " · ".join(diag_parts),
                    "createdAt": str(jr["created_at"]) if jr["created_at"] else "",
                    "updatedAt": str(jr["completed_at"] or jr["created_at"] or "")
                })
        except Exception as e:
            logger.error(f"[ADMIN LIVE PIPELINE] Lỗi truy vấn ai.db: {e}")
        finally:
            ai_conn.close()

    documents_list.sort(key=lambda item: item.get("createdAt") or "", reverse=True)

    # Bổ sung tiến trình hàng loạt Sửa Font & Đồng bộ RAG từ Redis nếu đang chạy
    batch_active_count = 0
    try:
        import json as _bjson
        for redis_url_env in (os.getenv("ADMIN_REDIS_URL"), os.getenv("REDIS_URL"), "redis://redis:6379/0", "redis://localhost:6379/0"):
            if not redis_url_env:
                continue
            try:
                import redis as _redis
                rc = _redis.Redis.from_url(redis_url_env, socket_connect_timeout=0.5, socket_timeout=0.5, decode_responses=True)
                raw_batch = rc.get("task:batch:reprocess_corrupted")
                rc.close()
                if raw_batch:
                    b_state = _bjson.loads(raw_batch)
                    if isinstance(b_state, dict) and b_state.get("running"):
                        hb_ts = float(b_state.get("lastHeartbeatAt") or b_state.get("startedAt") or 0)
                        hb_age = time.time() - hb_ts if hb_ts > 0 else 999999.0
                        if hb_ts > 0 and hb_age <= 180:
                            batch_active_count = 1
                            active_count += 1
                            documents_list.insert(0, {
                                "id": "batch-font-rag",
                                "type": "rag_batch",
                                "userId": "admin",
                                "userName": "Hệ thống Admin",
                                "userEmail": "admin",
                                "userRole": "admin",
                                "userDept": "Quản trị hệ thống",
                                "title": f"Quét Font & Đồng bộ RAG ({b_state.get('processed', 0)}/{b_state.get('total', 0)} cuốn)",
                                "fileSize": f"{b_state.get('total', 0)} giáo trình",
                                "totalPages": None,
                                "chaptersCount": None,
                                "status": "embedding",
                                "progress": int(b_state.get("overallPercent") or 10),
                                "stage": f"Đang xử lý: {b_state.get('currentDocName') or 'Khởi tạo...'}",
                                "elapsedSeconds": max(1, int(time.time() - float(b_state.get("startedAt") or time.time()))),
                                "isStalled": False,
                                "errorMessage": None,
                                "diagnosticNote": f"Hoàn tất {b_state.get('repairedCount', 0)} · Lỗi {b_state.get('failedCount', 0)}",
                                "createdAt": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
                                "updatedAt": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
                            })
                    break
            except Exception:
                continue
    except Exception:
        pass

    state["active_count"] = active_count
    state["completed_count"] = completed_count
    state["stalled_count"] = stalled_count
    return batch_active_count
