# -*- coding: utf-8 -*-
"""
Đợt 6B — Seed & DB verify helper cô lập cho shard `exam_6b_steps123` (tag=`s4`).
100% dùng prefix `__CAP_S4_` / user `usr-cap-s4-lec` / ID `*-cap-s4-*`.
0 đụng dữ liệu user thật hoặc shard khác.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

from quanta_dot5b_seed import PEER_LEC_EMAIL, pg_exec, seed_isolated_users
from quanta_dot6_seed import seed_dot6_fixtures
from quanta_dot6_seed_questions import get_seed_questions

TAG = "s4"
PREFIX = "__CAP_S4_"
S4_USER_ID = "usr-cap-s4-lec"
S4_USER_EMAIL = "__cap_s4_lec@cap-pw.vnu.edu.vn"

DOC_READY_ID = "doc-cap-s4-ready"
DOC_V1_ID = "doc-cap-s4-v1"
DOC_OCR_ID = "doc-cap-s4-ocr"
DOC_FLAGGED_ID = "doc-cap-s4-flag"
DOC_LIB_ID = "doc-cap-s4-lib"
SGRP_ID = "sgrp-cap-s4-1"
SAMPLE_JOB_ID = "job-cap-s4-hist-1"
EMPTY_CFG_JOB_ID = "job-cap-s4-empty-cfg"

Q_MCQ_ID = "q-cap-s4-mcq"
Q_ESSAY_ID = "q-cap-s4-essay"
Q_MATCH_ID = "q-cap-s4-match"
Q_MULTI_WRITTEN_ID = "q-cap-s4-multi-w"


def _sql_esc(s: str) -> str:
    return s.replace("'", "''")


def build_s4_questions(doc_id: str = DOC_READY_ID, doc_name: str = f"{PREFIX}GiaoTrinh_Ready.pdf") -> List[Dict[str, Any]]:
    qs = list(get_seed_questions(doc_id, doc_name, tag=TAG))
    # Ensure MATCHING question uses answerMode="WRITTEN" so ReviewWorkspaceScreen renders
    # MultiTypeReviewEditor (`qType === 'MATCHING' && activeMode !== 'MCQ_OMR'`, line 1973).
    for q in qs:
        if q.get("id") == Q_MATCH_ID:
            q["answerMode"] = "WRITTEN"
    # Add 1 MULTIPLE_RESPONSE + WRITTEN + needsReview=True question so BOTH:
    #   - review-multitype-multi-sample-textarea (MULTIPLE_RESPONSE + WRITTEN)
    #   - review-filter-status-flagged-btn (flaggedCount > 0)
    # render cleanly in ReviewWorkspaceScreen!
    qs.append({
        "id": Q_MULTI_WRITTEN_ID,
        "documentId": doc_id,
        "sourceChunkId": "chk-cap-s4-1",
        "textbookName": doc_name,
        "chapter": "Chương 1: Tổng quan",
        "bloomLevel": "Phân tích",
        "questionType": "MULTIPLE_RESPONSE",
        "answerMode": "WRITTEN",
        "points": 1.5,
        "sectionTitle": "Phần VI-B. Nhiều ý đúng (Tự luận)",
        "question": f"{PREFIX} Liệt kê và phân tích các nhân tố làm dịch chuyển đường cung:",
        "options": [
            {"id": "A", "label": "A", "text": "Công nghệ sản xuất"},
            {"id": "B", "label": "B", "text": "Giá yếu tố đầu vào"},
        ],
        "correctAnswerId": "A",
        "correctAnswerIds": ["A", "B"],
        "sampleAnswer": "Công nghệ tiến bộ và chi phí đầu vào giảm đều làm tăng cung.",
        "explanation": "Đáp án mẫu nhiều ý đúng dạng tự luận.",
        "confidenceScore": 72,
        "status": "pending",
        "needsReview": True,
        "criticStatus": "warning",
        "hasFormula": False,
    })
    return qs


def build_s4_history(lecturer_id: str, questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    doc_name = f"{PREFIX}GiaoTrinh_Ready.pdf"
    return [
        {
            "id": SAMPLE_JOB_ID,
            "createdAt": "2026-12-25T08:30:00Z",
            "documentId": DOC_READY_ID,
            "documentName": doc_name,
            "chapters": ["Chương 1: Tổng quan", "Chương 2: Ứng dụng"],
            "totalQuestions": len(questions),
            "bloomDistribution": {"nhanBiet": 1, "thongHieu": 2, "vanDung": 2, "phanTich": 3},
            "questions": questions,
            "userId": lecturer_id,
        },
        {
            "id": EMPTY_CFG_JOB_ID,
            "createdAt": "2026-12-25T08:00:00Z",
            "documentId": DOC_READY_ID,
            "documentName": f"{PREFIX}CauHinh_LichSu_Rong.pdf",
            "chapters": ["Chương 1: Tổng quan"],
            "totalQuestions": 4,
            "bloomDistribution": {"nhanBiet": 1, "thongHieu": 1, "vanDung": 1, "phanTich": 1},
            "questions": [],
            "userId": lecturer_id,
        },
    ]


def build_s4_audit_payload(total_q: int) -> Dict[str, Any]:
    return {
        "requestedCount": total_q + 2,
        "generatedCount": total_q,
        "domainRequested": "economics",
        "effectiveDomain": "economics",
        "pedagogicalPromptProvided": True,
        "pedagogicalPromptSnippet": "Ưu tiên câu hỏi ứng dụng thực tế",
        "samplingMode": "balanced",
        "sampledChaptersCount": 2,
        "sampledChunksCount": 12,
        "criticEnabled": True,
        "criticPassedCount": max(0, total_q - 1),
        "criticFlaggedCount": 1,
        "fallbackCount": 0,
        "notices": [f"{PREFIX} Kiểm thử thanh thông báo rà soát sinh đề."],
    }


def seed_s4_fixtures(lecturer_id: str, lecturer_email: str, lecturer_name: str) -> Dict[str, Any]:
    seed_isolated_users()
    base = seed_dot6_fixtures(lecturer_id, lecturer_name, tag=TAG)

    # Seed 50 extra chunks on doc-cap-s4-ready spanning 6 distinct chapters so:
    #   - total chunks = 53 > CHUNK_PAGE_BATCH (50) -> `textbook-inspect-load-more-btn` renders!
    #   - chaptersList.length >= 6 (> 5) -> `aigen-config-chapter-search-input` renders!
    ch_names = [
        "Chương 1: Tổng quan",
        "Chương 2: Ứng dụng",
        "Chương 3: Độ co giãn",
        "Chương 4: Lý thuyết hành vi",
        "Chương 5: Cấu trúc thị trường",
        "Chương 6: Chính sách công",
    ]
    chunk_rows: List[str] = []
    for idx in range(1, 51):
        cid = f"chk-cap-s4-x{idx:02d}"
        ch = ch_names[(idx - 1) % len(ch_names)]
        snippet = _sql_esc(f"{PREFIX} Đoạn trích phân trang số {idx:02d}: phân tích cung cầu và cân bằng thị trường.")
        chunk_rows.append(f"('{cid}', '{DOC_READY_ID}', {idx + 3}, '{ch}', 96, '{snippet}', NULL)")
    extra_chunks_sql = (
        "INSERT INTO documents.document_chunks "
        "(id, document_id, page_number, chapter, char_count, text_snippet, images_json) "
        f"VALUES {','.join(chunk_rows)} ON CONFLICT (id) DO NOTHING;"
    )
    r_chk = pg_exec(extra_chunks_sql)
    if r_chk.returncode != 0:
        raise RuntimeError(f"seed_s4 extra chunks failed: {r_chk.stderr.strip()}")

    # Seed 4 extra chapters on doc-cap-s4-ready so chaptersList.length = 6 (> 5)
    # -> triggers `aigen-config-chapter-search-input` in GenerationConfigPanel!
    extra_ch_sql = f"""
    INSERT INTO documents.document_chapters (id, document_id, chapter_index, title, page_start, page_end)
    VALUES
      ('ch-cap-s4-3', '{DOC_READY_ID}', 3, 'Chương 3: Độ co giãn', 46, 60),
      ('ch-cap-s4-4', '{DOC_READY_ID}', 4, 'Chương 4: Lý thuyết hành vi', 61, 75),
      ('ch-cap-s4-5', '{DOC_READY_ID}', 5, 'Chương 5: Cấu trúc thị trường', 76, 90),
      ('ch-cap-s4-6', '{DOC_READY_ID}', 6, 'Chương 6: Chính sách công', 91, 105),
      ('ch-cap-s4-v1-1', '{DOC_V1_ID}', 1, 'Chương 1: Tổng quan v1', 1, 10),
      ('ch-cap-s4-v1-2', '{DOC_V1_ID}', 2, 'Chương 2: Ứng dụng v1', 11, 20),
      ('ch-cap-s4-v1-3', '{DOC_V1_ID}', 3, 'Chương 3: Độ co giãn v1', 21, 30),
      ('ch-cap-s4-v1-4', '{DOC_V1_ID}', 4, 'Chương 4: Thị trường v1', 31, 40)
    ON CONFLICT (id) DO NOTHING;
    UPDATE documents.documents SET chapters_count = 6 WHERE id = '{DOC_READY_ID}';
    UPDATE documents.documents SET chapters_count = 4 WHERE id = '{DOC_V1_ID}';
    """
    r_ch = pg_exec(extra_ch_sql)
    if r_ch.returncode != 0:
        raise RuntimeError(f"seed_s4 extra chapters failed: {r_ch.stderr.strip()}")

    # Seed 1 isolated Study Group owned by s4 lecturer for real AssignToStudyGroupModal submit
    le = _sql_esc(lecturer_email.strip().lower())
    lid = _sql_esc(lecturer_id)
    lname = _sql_esc(lecturer_name)
    sgrp_sql = f"""
    INSERT INTO student.study_groups (
      id, lecturer_id, lecturer_email, lecturer_name, name, subject, semester,
      description, join_code, join_policy, is_public, is_pinned, is_archived,
      created_at, updated_at
    ) VALUES (
      '{SGRP_ID}', '{lid}', '{le}', '{lname}', '{PREFIX}Lớp Học Kiểm Thử',
      'Kinh tế học', 'HK1-2026', 'Lớp học tập cô lập shard s4', 'CAPS4G1',
      'auto', false, false, false, NOW(), NOW()
    ) ON CONFLICT (id) DO NOTHING;
    """
    r_sg = pg_exec(sgrp_sql)
    if r_sg.returncode != 0:
        raise RuntimeError(f"seed_s4 study group failed: {r_sg.stderr.strip()}")

    # Insert the extra MULTIPLE_RESPONSE WRITTEN question into exams.questions too
    qs = build_s4_questions()
    mw = qs[-1]
    meta = {
        "questionType": mw["questionType"],
        "answerMode": mw["answerMode"],
        "points": mw["points"],
        "sectionTitle": mw["sectionTitle"],
        "correctAnswerIds": mw["correctAnswerIds"],
        "sampleAnswer": mw["sampleAnswer"],
        "needsReview": True,
        "criticStatus": "warning",
    }
    q_sql = f"""
    INSERT INTO exams.questions (
      id, document_id, source_chunk_id, textbook_name, chapter, bloom_level,
      question_text, options, correct_answer_id, explanation, confidence_score,
      status, created_by, has_formula, image_url, image_caption, extra_metadata
    ) VALUES (
      '{mw['id']}', '{DOC_READY_ID}', '{mw['sourceChunkId']}', '{_sql_esc(mw['textbookName'])}',
      '{_sql_esc(mw['chapter'])}', '{_sql_esc(mw['bloomLevel'])}', '{_sql_esc(mw['question'])}',
      '{_sql_esc(json.dumps(mw['options'], ensure_ascii=False))}'::jsonb,
      'A', '{_sql_esc(mw['explanation'])}', 72, 'pending', '{lid}', false, NULL, NULL,
      '{_sql_esc(json.dumps(meta, ensure_ascii=False))}'::json
    ) ON CONFLICT (id) DO NOTHING;
    """
    r_q = pg_exec(q_sql)
    if r_q.returncode != 0:
        raise RuntimeError(f"seed_s4 extra question failed: {r_q.stderr.strip()}")

    hist = build_s4_history(lecturer_id, qs)
    return {
        **base,
        "studyGroupId": SGRP_ID,
        "questions": qs,
        "history": hist,
        "peerEmail": PEER_LEC_EMAIL,
        "auditPayload": build_s4_audit_payload(len(qs)),
    }


def verify_s4_appeal_db(doc_id: str = DOC_FLAGGED_ID) -> Dict[str, Any]:
    r = pg_exec(f"SELECT COALESCE(appeal_status, ''), COALESCE(appeal_reason, '') FROM documents.documents WHERE id = '{_sql_esc(doc_id)}';")
    line = (r.stdout or "").strip()
    parts = line.split("|", 1) if line else ["", ""]
    status = parts[0].strip()
    reason = parts[1].strip() if len(parts) > 1 else ""
    ok = r.returncode == 0 and bool(status) and status.lower() not in ("none", "")
    return {"ok": ok, "appeal_status": status, "appeal_reason": reason[:120], "raw": line}


def verify_s4_report_db(doc_id: str = DOC_LIB_ID, reporter_user_id: str = S4_USER_ID) -> Dict[str, Any]:
    r = pg_exec(
        f"SELECT COUNT(*), COALESCE(MAX(status), '') FROM documents.document_reports "
        f"WHERE document_id = '{_sql_esc(doc_id)}' AND reporter_user_id = '{_sql_esc(reporter_user_id)}';"
    )
    line = (r.stdout or "").strip()
    parts = line.split("|", 1) if line else ["0", ""]
    cnt = int(parts[0]) if parts[0].isdigit() else 0
    return {"ok": r.returncode == 0 and cnt >= 1, "count": cnt, "status": parts[1] if len(parts) > 1 else ""}


def verify_s4_assignment_db(group_id: str = SGRP_ID) -> Dict[str, Any]:
    r = pg_exec(
        f"SELECT COUNT(*), COALESCE(MAX(title), '') FROM student.study_assignments "
        f"WHERE group_id = '{_sql_esc(group_id)}';"
    )
    line = (r.stdout or "").strip()
    parts = line.split("|", 1) if line else ["0", ""]
    cnt = int(parts[0]) if parts[0].isdigit() else 0
    return {"ok": r.returncode == 0 and cnt >= 1, "count": cnt, "title": parts[1] if len(parts) > 1 else ""}
