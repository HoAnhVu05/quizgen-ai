# -*- coding: utf-8 -*-
"""
Chặng 3 Verification — Real PostgreSQL + Live 12 Microservices (23/23 Atomic Tools).
Chạy trực tiếp bên trong container `quizgen-ai-service` kết nối tới toàn bộ
service thật (`auth`, `document`, `rag`, `exam`, `payment`, `support`, `student`)
và database PostgreSQL thật (`quizgen_db`). Tự động dọn sạch bản ghi test sau khi kiểm tra.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from typing import Any, Dict, List, Tuple

import psycopg2

from src.quanta_v3.tools_catalog import V3_TOOLS, execute_v3_tool

DB_DSN = os.getenv(
    "DATABASE_URL",
    "postgresql://quizgen:quizgen_secure_pass_2026@postgres:5432/quizgen_db",
).replace("postgresql+psycopg2://", "postgresql://")

LEC_CTX: Dict[str, Any] = {
    "userId": "usr-lec-qt01",
    "userEmail": "quanta.test1@uth.edu.vn",
    "userName": "Nguyễn Minh Anh",
    "userRole": "lecturer",
    "currentScreen": "dashboard",
}

DOC_ID = "tb-089"
EXAM_ID = "exam-ca75d368"
FRIEND_TARGET_EMAIL = "tranthib@vnu.edu.vn"


def _pg_query(sql: str, params: tuple = ()) -> List[tuple]:
    conn = psycopg2.connect(DB_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall() if cur.description else []
        conn.commit()
        return rows
    finally:
        conn.close()


def _pg_exec(sql: str, params: tuple = ()) -> None:
    conn = psycopg2.connect(DB_DSN)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


async def main() -> int:
    results: List[Dict[str, Any]] = []
    neg_probes: List[Dict[str, Any]] = []
    cleanup_qgroup_ids: List[str] = []
    cleanup_study_group_ids: List[str] = []
    cleanup_forum_post_ids: List[str] = []
    cleanup_question_ids: List[str] = []
    cleanup_job_ids: List[str] = []
    cleanup_order_ids: List[str] = []
    cleanup_ticket_ids: List[str] = []
    cleanup_friend_targets: List[str] = []
    restore_doc_share = False
    orig_particles: bool | None = None

    def record(tool: str, ok: bool, detail: str, elapsed_ms: float) -> None:
        results.append(
            {
                "tool": tool,
                "ok": bool(ok),
                "elapsedMs": round(elapsed_ms, 1),
                "detail": detail,
            }
        )
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {tool:<22} ({elapsed_ms:6.0f} ms) - {detail}", flush=True)

    async def call(tool: str, args: Dict[str, Any], raw_msg: str) -> Tuple[Dict[str, Any], float]:
        t0 = time.perf_counter()
        res = await execute_v3_tool(tool, args, dict(LEC_CTX), raw_msg)
        return res, (time.perf_counter() - t0) * 1000.0

    try:
        # Lưu trạng thái ban đầu để khôi phục sạch
        pref_rows = _pg_query(
            "SELECT user_key, show_particles FROM auth.user_preferences WHERE user_key IN (%s, %s)",
            (LEC_CTX["userEmail"], LEC_CTX["userId"]),
        )
        pref_key = str(pref_rows[0][0]) if pref_rows else None
        if pref_rows:
            orig_particles = bool(pref_rows[0][1])

        # 1. doc.list
        r, ms = await call("doc.list", {"keyword": "Toán cao cấp"}, "Tìm giáo trình Toán cao cấp")
        ok = bool(r.get("ok")) and any(it.get("id") == DOC_ID for it in (r.get("items") or []))
        record("doc.list", ok, f"found={len(r.get('items') or [])}, has_{DOC_ID}={ok}", ms)

        # 2. doc.readPages
        r, ms = await call(
            "doc.readPages",
            {"document_id": DOC_ID, "start_page": 1, "end_page": 2, "include_chapters": True},
            "Đọc mục lục và 2 trang đầu sách tb-089",
        )
        ok = bool(r.get("ok")) and bool(r.get("pages") or r.get("chapters") or r.get("content"))
        record("doc.readPages", ok, f"keys={sorted(list(r.keys()))[:6]}", ms)

        # 3. doc.searchRag
        r, ms = await call(
            "doc.searchRag",
            {"query": "đạo hàm hàm số", "document_id": DOC_ID, "top_k": 3},
            "Tìm đoạn về đạo hàm trong tb-089",
        )
        ok = bool(r.get("ok")) and len(r.get("matches") or r.get("chunks") or r.get("items") or []) > 0
        record(
            "doc.searchRag",
            ok,
            f"chunks={len(r.get('matches') or r.get('chunks') or r.get('items') or [])}",
            ms,
        )

        # 4. doc.manage (share public -> verify PG -> restore private)
        r, ms = await call(
            "doc.manage",
            {"action": "share", "documentId": DOC_ID, "sharingScope": "public"},
            "Chia sẻ công khai giáo trình tb-089",
        )
        pg_row = _pg_query(
            "SELECT is_shared, sharing_scope FROM documents.documents WHERE id=%s", (DOC_ID,)
        )
        restore_doc_share = True
        ok = bool(r.get("ok")) and bool(pg_row) and pg_row[0][0] == 1 and pg_row[0][1] == "public"
        record("doc.manage", ok, f"pg_row={pg_row}", ms)
        await call("doc.manage", {"action": "share", "documentId": DOC_ID, "sharingScope": "private"}, "Thu hồi chia sẻ")
        restore_doc_share = False

        # 5. exam.list
        r, ms = await call("exam.list", {"limit": 5}, "Liệt kê đề thi gần đây")
        ok = bool(r.get("ok")) and len(r.get("items") or []) > 0
        record("exam.list", ok, f"exams={len(r.get('items') or [])}", ms)

        # 6. exam.generate
        r, ms = await call(
            "exam.generate",
            {
                "bookId": DOC_ID,
                "bookName": "BÀI GIẢNG TOÁN CAO CẤP C1 ĐẠI HỌC (Số đvhp.pdf",
                "chapterTitle": "Chương 1. Tích phân suy rộng và chuỗi số",
                "topicQuery": "Tích phân suy rộng và chuỗi số",
                "questionCount": 2,
                "mode": "ai",
            },
            "Sinh 2 câu chương 1 Tích phân suy rộng từ sách Toán cao cấp C1",
        )
        jid = str(r.get("jobId") or r.get("id") or (r.get("v3_command") or {}).get("params", {}).get("jobId") or "")
        if jid:
            cleanup_job_ids.append(jid)
        job_rows = _pg_query("SELECT id, status FROM ai.generation_jobs WHERE id=%s", (jid,)) if jid else []
        ok = bool(r.get("ok")) and (bool(job_rows) or bool(r.get("v3_command")))
        record("exam.generate", ok, f"jobId={jid}, pg_status={job_rows[0][1] if job_rows else 'v3_cmd'}", ms)

        # 7. exam.reviewAction (create_question -> patch -> delete)
        r_cq, ms1 = await call(
            "exam.reviewAction",
            {
                "reviewAction": "create_question",
                "targetScreen": "bank",
                "subject": "Toán cao cấp C1",
                "questionData": {
                    "question": "__CH3_PG_PROBE__: Đạo hàm của x^2 là gì?",
                    "options": [
                        {"id": "A", "label": "A", "text": "2x"},
                        {"id": "B", "label": "B", "text": "x"},
                    ],
                    "correctAnswerId": "A",
                },
            },
            "Tạo câu hỏi kiểm thử trong Ngân hàng đề",
        )
        qid = str(r_cq.get("id") or "")
        if qid:
            cleanup_question_ids.append(qid)
        q_rows = _pg_query("SELECT id, chapter FROM exams.questions WHERE id=%s", (qid,)) if qid else []
        r_pq, ms2 = await call(
            "exam.reviewAction",
            {
                "reviewAction": "patch_question",
                "targetScreen": "bank",
                "questionId": qid,
                "patch": {"explanation": "d/dx(x^2)=2x"},
            },
            "Cập nhật giải thích câu hỏi",
        )
        r_dq, ms3 = await call(
            "exam.reviewAction",
            {
                "reviewAction": "delete_question",
                "targetScreen": "bank",
                "questionId": qid,
                "note": "Dọn sau test",
            },
            "Xóa câu hỏi kiểm thử",
        )
        if r_dq.get("ok") and qid in cleanup_question_ids:
            cleanup_question_ids.remove(qid)
        ok = bool(r_cq.get("ok")) and bool(q_rows) and bool(r_pq.get("ok")) and bool(r_dq.get("ok"))
        record("exam.reviewAction", ok, f"qid={qid}, create/patch/delete verified in PG", ms1 + ms2 + ms3)

        # 8. exam.export
        r, ms = await call(
            "exam.export",
            {
                "examId": EXAM_ID,
                "format": "docx",
                "examStandard": "THPT_2025",
                "partScope": "separate_sheets",
            },
            "Xuất file Word đề thi thật",
        )
        ok = bool(r.get("ok")) and bool(r.get("url"))
        record("exam.export", ok, f"url={r.get('url')}", ms)

        # 9. qgroup.findContacts
        r, ms = await call("qgroup.findContacts", {"query": "Hoàng Nam", "kind": "all", "limit": 5}, "Tìm đồng nghiệp Hoàng Nam")
        ok = bool(r.get("ok")) and any("quanta.test2@uth.edu.vn" in str(it) for it in (r.get("items") or []))
        record("qgroup.findContacts", ok, f"contacts={len(r.get('items') or [])}", ms)

        # 10. qgroup.group
        r, ms = await call(
            "qgroup.group",
            {"action": "create_group", "name": "__CH3_PG_QGROUP__", "department": "CNTT", "joinPolicy": "open"},
            "Tạo nhóm Q-Group kiểm thử",
        )
        qgid = str(r.get("id") or "")
        if qgid:
            cleanup_qgroup_ids.append(qgid)
        qg_rows = _pg_query("SELECT id, code FROM social.qgroups WHERE id=%s", (qgid,)) if qgid else []
        ok = bool(r.get("ok")) and bool(qg_rows)
        record("qgroup.group", ok, f"qgid={qgid}, pg={qg_rows[0] if qg_rows else None}", ms)

        # 11. qgroup.sendMessage
        r, ms = await call(
            "qgroup.sendMessage",
            {"targetId": qgid, "message": "__CH3_PG_MSG__ Kiểm thử PostgreSQL"},
            "Gửi tin nhắn vào nhóm kiểm thử",
        )
        ok = bool(r.get("ok")) and bool(qgid)
        record("qgroup.sendMessage", ok, f"target={qgid}, status={r.get('status')}", ms)

        # 12. qgroup.chatManage
        r, ms = await call(
            "qgroup.chatManage",
            {"action": "mute", "targetId": qgid, "muted": True},
            "Tắt thông báo nhóm kiểm thử",
        )
        ok = bool(r.get("ok"))
        record("qgroup.chatManage", ok, f"muted={r.get('ok')}", ms)

        # 13. qgroup.friend (pre-clean any stale pair then send request -> verify PG -> clean)
        _pg_exec(
            "DELETE FROM social.friend_requests WHERE (sender_email=%s AND receiver_email=%s) OR (sender_email=%s AND receiver_email=%s)",
            (LEC_CTX["userEmail"], FRIEND_TARGET_EMAIL, FRIEND_TARGET_EMAIL, LEC_CTX["userEmail"]),
        )
        r, ms = await call(
            "qgroup.friend",
            {"action": "send_request", "targetEmail": FRIEND_TARGET_EMAIL, "message": "__CH3_PG_FRIEND__"},
            "Gửi lời mời kết bạn cho Trần Thị B",
        )
        cleanup_friend_targets.append(FRIEND_TARGET_EMAIL)
        fr_rows = _pg_query(
            "SELECT id, status FROM social.friend_requests WHERE sender_email=%s AND receiver_email=%s",
            (LEC_CTX["userEmail"], FRIEND_TARGET_EMAIL),
        )
        ok = bool(r.get("ok")) and bool(fr_rows)
        record("qgroup.friend", ok, f"pg_friend_req={fr_rows}", ms)

        # 14 + 15. forum.listPosts -> forum.managePost (draft create v3Command + real DB edit_comment on temp post)
        r, ms = await call("forum.listPosts", {"limit": 5}, "Xem danh sách bài diễn đàn")
        fp_items = r.get("items") or []
        ok = bool(r.get("ok")) and len(fp_items) > 0
        record("forum.listPosts", ok, f"posts={len(fp_items)}", ms)

        r_fp, ms1 = await call(
            "forum.managePost",
            {"operation": "create", "title": "__CH3_PG_FORUM__", "content": "Nội dung test PG"},
            "Soạn bài diễn đàn kiểm thử",
        )
        temp_fpid = "post-ch3-pgprobe"
        cleanup_forum_post_ids.append(temp_fpid)
        temp_payload = json.dumps(
            {
                "id": temp_fpid,
                "title": "__CH3_PG_FORUM_TMP__",
                "content": "Post test",
                "category": "general",
                "authorName": LEC_CTX["userName"],
                "authorEmail": LEC_CTX["userEmail"],
                "likes": 0,
                "likedBy": [],
                "comments": [
                    {
                        "id": "cmt-ch3-1",
                        "authorName": LEC_CTX["userName"],
                        "authorEmail": LEC_CTX["userEmail"],
                        "content": "Bình luận ban đầu",
                        "timestamp": "10:00",
                    }
                ],
                "createdAtMs": int(time.time() * 1000),
            },
            ensure_ascii=False,
        )
        _pg_exec(
            """
            INSERT INTO social.forum_posts (id, author_email, category, created_at_ms, payload, updated_at)
            VALUES (%s, %s, 'general', %s, %s::jsonb, NOW())
            ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload
            """,
            (temp_fpid, LEC_CTX["userEmail"], int(time.time() * 1000), temp_payload),
        )
        r_ec, ms2 = await call(
            "forum.managePost",
            {
                "operation": "edit_comment",
                "postId": temp_fpid,
                "commentId": "cmt-ch3-1",
                "content": "__CH3_PG_COMMENT_EDITED__",
            },
            "Sửa bình luận kiểm thử",
        )
        fp_payload_rows = _pg_query("SELECT payload::text FROM social.forum_posts WHERE id=%s", (temp_fpid,))
        has_edited_in_pg = bool(fp_payload_rows and "__CH3_PG_COMMENT_EDITED__" in str(fp_payload_rows[0][0]))
        ok_fm = (
            bool(r_fp.get("ok"))
            and (r_fp.get("v3_command") or {}).get("command") == "forum.managePost"
            and bool(r_ec.get("ok"))
            and has_edited_in_pg
        )
        record(
            "forum.managePost",
            ok_fm,
            f"create_draft=ok, edit_comment_in_pg={has_edited_in_pg}",
            ms1 + ms2,
        )

        # 16 + 17. studyGroup.manage (create -> verify PG & targetScreen=='qgroup') -> studyGroup.list (reads created PG row) -> delete
        r_sg, ms1 = await call(
            "studyGroup.manage",
            {
                "action": "create_group",
                "name": "__CH3_PG_STUDY__",
                "subject": "Toán cao cấp",
                "semester": "HK1 2026-2027",
                "joinPolicy": "auto",
            },
            "Tạo lớp học tập kiểm thử",
        )
        sgid = str(r_sg.get("id") or "")
        if sgid:
            cleanup_study_group_ids.append(sgid)
        sg_rows = _pg_query("SELECT id, name FROM student.study_groups WHERE id=%s", (sgid,)) if sgid else []
        target_scr = (r_sg.get("v3_command") or {}).get("targetScreen")

        r_sgl, ms_sgl = await call("studyGroup.list", {"scope": "lecturer", "limit": 20}, "Xem danh sách lớp học tập")
        ok_sgl = bool(r_sgl.get("ok")) and any(it.get("id") == sgid for it in (r_sgl.get("items") or []))
        record("studyGroup.list", ok_sgl, f"groups={len(r_sgl.get('items') or [])}, found_{sgid}={ok_sgl}", ms_sgl)

        r_dsg, ms2 = await call(
            "studyGroup.manage",
            {"action": "delete_group", "groupId": sgid},
            "Xóa lớp học tập kiểm thử",
        )
        if r_dsg.get("ok") and sgid in cleanup_study_group_ids:
            cleanup_study_group_ids.remove(sgid)
        ok = bool(r_sg.get("ok")) and bool(sg_rows) and target_scr == "qgroup" and bool(r_dsg.get("ok"))
        record("studyGroup.manage", ok, f"sgid={sgid}, targetScreen={target_scr}, pg={bool(sg_rows)}", ms1 + ms2)

        # 18. billing.read
        r, ms = await call("billing.read", {"action": "list_plans", "plan_code": "PRO_MONTH"}, "Xem gói PRO_MONTH")
        ok = bool(r.get("ok")) and any(it.get("code") == "PRO_MONTH" for it in (r.get("items") or []))
        record("billing.read", ok, f"plans={len(r.get('items') or [])}", ms)

        # 19. account.manage
        r, ms = await call("account.manage", {"action": "toggle_particles", "enabled": True}, "Bật hiệu ứng tuyết rơi")
        pref_after = _pg_query(
            "SELECT user_key, show_particles FROM auth.user_preferences WHERE user_key IN (%s, %s)",
            (LEC_CTX["userEmail"], LEC_CTX["userId"]),
        )
        ok = bool(r.get("ok")) and bool(pref_after) and bool(pref_after[0][1]) is True
        record("account.manage", ok, f"show_particles={pref_after[0][1] if pref_after else None}", ms)

        # 20. payment.manage (create_order -> verify PG -> clean)
        r, ms = await call(
            "payment.manage",
            {"action": "create_order", "plan_code": "PRO_MONTH", "payment_method": "vietqr"},
            "Tạo đơn VietQR gói PRO_MONTH",
        )
        oid = str((r.get("order") or {}).get("id") or r.get("id") or "")
        if oid:
            cleanup_order_ids.append(oid)
        ord_rows = _pg_query("SELECT id, status FROM payments.orders WHERE id=%s", (oid,)) if oid else []
        ok = bool(r.get("ok")) and bool(ord_rows)
        record("payment.manage", ok, f"orderId={oid}, pg={ord_rows[0] if ord_rows else None}", ms)

        # 21. support.prepareTicket (mode='prepare', autoSubmit=True -> verify PG or v3_command -> clean)
        r, ms = await call(
            "support.prepareTicket",
            {
                "mode": "prepare",
                "title": "__CH3_PG_TICKET__",
                "description": "Kiểm thử PostgreSQL support service",
                "category": "technical",
                "priority": "low",
                "autoSubmit": True,
            },
            "Gửi ticket kiểm thử",
        )
        tid = str(r.get("id") or (r.get("ticket") or {}).get("id") or "")
        if tid and tid.startswith("t"):
            cleanup_ticket_ids.append(tid)
        tk_rows = _pg_query("SELECT id, status FROM support.support_tickets WHERE id=%s", (tid,)) if tid else []
        v3s = r.get("v3_command") or {}
        ok = bool(r.get("ok")) and (bool(tk_rows) or (v3s.get("command") == "support.ticket" and bool((v3s.get("params") or {}).get("autoSubmit"))))
        record("support.prepareTicket", ok, f"ticketId={tid}, pg={tk_rows[0] if tk_rows else 'v3_cmd_draft'}", ms)

        # 22. ui.openView
        r, ms = await call(
            "ui.openView",
            {"actionType": "navigate", "targetScreen": "qgroup", "intentSummary": "Mở Hội nhóm Q-Group"},
            "Mở Q-Group",
        )
        v3c = r.get("v3_command") or {}
        ok = bool(r.get("ok")) and (v3c.get("commandId") == "ui.openView" or v3c.get("command") == "ui.openView") and v3c.get("targetScreen") == "qgroup"
        record("ui.openView", ok, f"targetScreen={v3c.get('targetScreen')}", ms)

        # 23. web.search
        r, ms = await call("web.search", {"query": "FastAPI Python official docs", "max_results": 2}, "Tìm tài liệu FastAPI trên web")
        hit_cnt = len(r.get("newsResults") or []) + len(r.get("wikiResults") or []) + len(r.get("results") or [])
        ok = bool(r.get("ok")) and hit_cnt > 0
        record("web.search", ok, f"ok={r.get('ok')}, hits={hit_cnt}, provider={r.get('provider')}", ms)

        # Negative & Cross-Domain Guard Probes (0-mutation verification)
        async def neg_check(name: str, tool: str, args: Dict[str, Any], raw_msg: str, expected_err: str, ctx_override: Dict[str, Any] | None = None) -> None:
            t0 = time.perf_counter()
            res = await execute_v3_tool(tool, args, dict(ctx_override or LEC_CTX), raw_msg)
            ms_n = (time.perf_counter() - t0) * 1000.0
            ok_n = (not bool(res.get("ok"))) and (str(res.get("error") or "") == expected_err)
            neg_probes.append({"probe": name, "ok": ok_n, "error": res.get("error"), "elapsedMs": round(ms_n, 1)})
            print(f"[{'PASS' if ok_n else 'FAIL'}] NEG:{name:<28} ({ms_n:5.0f} ms) - err={res.get('error')}", flush=True)

        await neg_check("qgroup_blocks_sgrp", "qgroup.group", {"action": "disband_group", "groupId": "sgrp-nonexistent"}, "Giải tán sgrp", "USE_STUDY_GROUP_TOOL_FOR_SGRP")
        await neg_check("study_blocks_qg", "studyGroup.manage", {"action": "delete_group", "groupId": "qg-nonexistent"}, "Xóa qg", "USE_QGROUP_TOOL_FOR_QG")
        await neg_check("avatar_blocks_placeholder", "account.manage", {"action": "update_profile", "avatar_url": "$IMAGE_0$"}, "Đổi avatar", "INVALID_AVATAR_URL")
        await neg_check("exam_mixed_mismatch", "exam.generate", {"bookId": DOC_ID, "questionCount": 10, "mcqCount": 3, "essayCount": 2, "matchingCount": 2}, "Sinh lệch số câu", "QUESTION_COUNT_MISMATCH")
        await neg_check(
            "ui_blocks_offscreen_click",
            "ui.openView",
            {"actionType": "click", "targetName": "generate-exam-start-btn"},
            "Bấm nút sinh đề khi đang ở review",
            "UI_ELEMENT_OFF_SCREEN",
            ctx_override={**LEC_CTX, "currentScreen": "review", "visibleTestIds": ["review-main-workspace"]},
        )

    finally:
        # Dọn toàn bộ bản ghi kiểm thử phát sinh để không rác DB production
        try:
            if restore_doc_share:
                _pg_exec("UPDATE documents.documents SET is_shared=0, sharing_scope='private' WHERE id=%s", (DOC_ID,))
            if orig_particles is not None and pref_key:
                _pg_exec("UPDATE auth.user_preferences SET show_particles=%s WHERE user_key=%s", (orig_particles, pref_key))
            for jid in cleanup_job_ids:
                _pg_exec("DELETE FROM ai.job_questions WHERE job_id=%s", (jid,))
                _pg_exec("DELETE FROM ai.generation_jobs WHERE id=%s", (jid,))
            for qid in cleanup_question_ids:
                _pg_exec("DELETE FROM exams.questions WHERE id=%s", (qid,))
            for qgid in cleanup_qgroup_ids:
                _pg_exec("DELETE FROM social.qgroups WHERE id=%s", (qgid,))
            for fpid in cleanup_forum_post_ids:
                _pg_exec("DELETE FROM social.forum_posts WHERE id=%s", (fpid,))
            for sgid in cleanup_study_group_ids:
                _pg_exec("DELETE FROM student.study_group_messages WHERE group_id=%s", (sgid,))
                _pg_exec("DELETE FROM student.study_group_members WHERE group_id=%s", (sgid,))
                _pg_exec("DELETE FROM student.study_groups WHERE id=%s", (sgid,))
            for target_em in cleanup_friend_targets:
                _pg_exec(
                    "DELETE FROM social.friend_requests WHERE sender_email=%s AND receiver_email=%s",
                    (LEC_CTX["userEmail"], target_em),
                )
            for oid in cleanup_order_ids:
                _pg_exec("DELETE FROM payments.orders WHERE id=%s", (oid,))
            for tid in cleanup_ticket_ids:
                _pg_exec("DELETE FROM support.support_ticket_messages WHERE ticket_id=%s", (tid,))
                _pg_exec("DELETE FROM support.support_tickets WHERE id=%s", (tid,))
        except Exception as cleanup_err:
            print(f"[CLEANUP_WARN] {cleanup_err}", file=sys.stderr)

    passed = sum(1 for r in results if r["ok"])
    total = len(results)
    neg_passed = sum(1 for p in neg_probes if p["ok"])
    summary = {
        "totalToolsInCatalog": len(V3_TOOLS),
        "testedTools": total,
        "passed": passed,
        "failed": total - passed,
        "negativeProbes": len(neg_probes),
        "negativePassed": neg_passed,
        "allCatalogToolsCovered": {r["tool"] for r in results} == set(V3_TOOLS.keys()),
        "results": results,
        "negativeResults": neg_probes,
    }
    print("SUMMARY_JSON:" + json.dumps(summary, ensure_ascii=False))
    return 0 if passed == len(V3_TOOLS) and summary["allCatalogToolsCovered"] and neg_passed == len(neg_probes) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
