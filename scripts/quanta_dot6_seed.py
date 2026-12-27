# -*- coding: utf-8 -*-
"""
Đợt 6 — Helper seed dữ liệu test cô lập cho Sinh đề 4 bước (`exam_4step`).
Mọi bản ghi dùng tiền tố `__CAP_PW_` / ID `doc-cap-pw-*` / `q-cap-pw-*` / `exam-cap-pw-*`
và được xóa sạch + kiểm chứng COUNT(*) == 0 trong `cleanup_dot6_isolated_data()`.
0 đụng dữ liệu người dùng thật!
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Dict, List

from quanta_dot5b_seed import PEER_LEC_EMAIL, PEER_LEC_ID, PEER_LEC_NAME, PREFIX, pg_exec
from quanta_dot6_seed_questions import (  # noqa: F401
    DOC_READY_ID,
    Q_ESSAY_ID,
    Q_MATCH_ID,
    Q_MCQ_ID,
    Q_MULTI_ID,
    Q_PASSAGE_ID,
    Q_SA_ID,
    Q_TF_ID,
    TINY_SVG_DATA_URI,
    get_seed_questions,
)

DOC_V1_ID = "doc-cap-pw-v1"
DOC_LIN_DEL_ID = "doc-cap-pw-v3-del"
DOC_OCR_ID = "doc-cap-pw-ocr"
DOC_SIM_ATTACH_ID = "doc-cap-pw-sim1"
DOC_SIM_KEEP_ID = "doc-cap-pw-sim2"
DOC_FLAGGED_ID = "doc-cap-pw-flag"
DOC_ERR_ID = "doc-cap-pw-err"
DOC_EXTRACT_ID = "doc-cap-pw-ext"
DOC_DEL_ID = "doc-cap-pw-del"
DOC_DEL_V1_ID = "doc-cap-pw-del-v1"
DOC_LIB_ID = "doc-cap-pw-lib"
LINEAGE_ID = "lin-cap-pw-1"
DEL_LINEAGE_ID = "lin-cap-pw-del"

SAVED_EXAM_ID = "exam-cap-pw-saved-1"
DEL_EXAM_ID = "exam-cap-pw-del-1"
SAMPLE_JOB_ID = "job-cap-pw-hist-1"
DEL_JOB_ID = "job-cap-pw-del-2"


def _sql_esc(s: str) -> str:
    return s.replace("'", "''")


def build_minimal_pdf_bytes(title: str = "CAP PW Sample Document") -> bytes:
    """Sinh file PDF hợp lệ nhỏ nhất bằng Python thuần để test upload thật (0 phụ thuộc ngoài)."""
    safe_title = "".join(c for c in title if 32 <= ord(c) < 127) or "CAP PW Sample"
    stream = f"BT /F1 14 Tf 72 720 Td ({safe_title} - Noi dung giao trinh kiem thu tu dong Dot 6.) Tj ET"
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream.encode('latin-1'))} >> stream\n{stream}\nendstream endobj\n".encode("latin-1"),
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets: List[int] = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(out)


def write_sample_pdf(dest: Path, title: str = "CAP PW Sample") -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(build_minimal_pdf_bytes(title))
    return dest


def build_seed_generation_history(lecturer_id: str, tag: str = "pw") -> List[Dict[str, Any]]:
    t = str(tag or "pw").strip().lower()
    pfx = f"__CAP_{t.upper()}_"
    doc_ready_id = f"doc-cap-{t}-ready"
    qs = get_seed_questions(doc_ready_id, f"{pfx}GiaoTrinh_Ready.pdf", tag=t)
    return [
        {
            "id": f"job-cap-{t}-hist-1",
            "createdAt": "2026-12-25T08:00:00Z",
            "documentId": doc_ready_id,
            "documentName": f"{pfx}GiaoTrinh_Ready.pdf",
            "chapters": ["Chương 1: Tổng quan", "Chương 2: Ứng dụng"],
            "totalQuestions": len(qs),
            "bloomDistribution": {"nhanBiet": 1, "thongHieu": 2, "vanDung": 2, "phanTich": 2},
            "questions": qs,
            "userId": lecturer_id,
        },
        {
            "id": f"job-cap-{t}-del-2",
            "createdAt": "2026-12-25T07:30:00Z",
            "documentId": doc_ready_id,
            "documentName": f"{pfx}LichSu_Tam_Xoa.pdf",
            "chapters": ["Chương 1: Tổng quan"],
            "totalQuestions": 1,
            "bloomDistribution": {"nhanBiet": 1, "thongHieu": 0, "vanDung": 0, "phanTich": 0},
            "questions": qs[:1],
            "userId": lecturer_id,
        },
    ]


def seed_dot6_fixtures(lecturer_id: str, lecturer_name: str = "Giảng viên E2E", tag: str = "pw") -> Dict[str, Any]:
    t = str(tag or "pw").strip().lower()
    pfx = f"__CAP_{t.upper()}_"
    doc_ready_id = f"doc-cap-{t}-ready"
    doc_v1_id = f"doc-cap-{t}-v1"
    doc_lin_del_id = f"doc-cap-{t}-v3-del"
    doc_ocr_id = f"doc-cap-{t}-ocr"
    doc_sim_attach_id = f"doc-cap-{t}-sim1"
    doc_sim_keep_id = f"doc-cap-{t}-sim2"
    doc_flag_id = f"doc-cap-{t}-flag"
    doc_err_id = f"doc-cap-{t}-err"
    doc_ext_id = f"doc-cap-{t}-ext"
    doc_del_id = f"doc-cap-{t}-del"
    doc_del_v1_id = f"doc-cap-{t}-del-v1"
    doc_lib_id = f"doc-cap-{t}-lib"
    lineage_id = f"lin-cap-{t}-1"
    del_lineage_id = f"lin-cap-{t}-del"
    saved_exam_id = f"exam-cap-{t}-saved-1"
    del_exam_id = f"exam-cap-{t}-del-1"

    sim_meta_esc = _sql_esc(json.dumps({
        "matchedDocId": doc_ready_id,
        "matchedDocName": f"{pfx}GiaoTrinh_Ready.pdf",
        "matchedLineageId": lineage_id,
        "matchedVersionNumber": 2,
        "nextVersionNumber": 4,
        "similarityPct": 91.5,
        "containmentPct": 91.5,
        "jaccardPct": 74.0,
        "simhashPct": 88.0,
        "matchedPageCount": 45,
        "newPageCount": 46,
        "isSameOwner": True,
        "matchedIsShared": False,
    }, ensure_ascii=False))

    lid = _sql_esc(lecturer_id)
    lname = _sql_esc(lecturer_name)
    doc_name = _sql_esc(f"{pfx}GiaoTrinh_Ready.pdf")
    lib_name = _sql_esc(f"{pfx}ThuVien_Chung.pdf")
    sample_pdf_path = f"/app/data/uploads/__cap_{t}_sample.pdf"

    pdf_bytes = build_minimal_pdf_bytes(f"CAP {t.upper()} Seed Textbook")
    subprocess.run(
        ["docker", "exec", "-i", "quizgen-document-service", "sh", "-c",
         f"mkdir -p /app/data/uploads && cat > {sample_pdf_path}"],
        input=pdf_bytes, capture_output=True, check=False,
    )

    chunk_imgs = _sql_esc(json.dumps([{"url": TINY_SVG_DATA_URI, "caption": "Sơ đồ kiểm thử"}]))
    docs_sql = f"""
    INSERT INTO documents.documents (
      id, user_id, name, file_path, file_size, total_pages, chapters_count,
      status, progress, error_message, author_name, is_shared, sharing_scope, is_approved,
      subject, major, faculty, university, academic_level, scan_language,
      moderation_status, moderation_reason, lineage_id, version_number, is_active_version
    ) VALUES
      ('{doc_ready_id}', '{lid}', '{doc_name}', '{sample_pdf_path}', '12 KB', 45, 2,
       'ready', 100, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'approved', NULL, '{lineage_id}', 2, 1),
      ('{doc_v1_id}', '{lid}', '{pfx}GiaoTrinh_Ready_v1.pdf', '{sample_pdf_path}', '10 KB', 38, 2,
       'ready', 100, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'approved', NULL, '{lineage_id}', 1, 0),
      ('{doc_lin_del_id}', '{lid}', '{pfx}GiaoTrinh_Ready_v3_TamXoa.pdf', '{sample_pdf_path}', '11 KB', 40, 2,
       'ready', 100, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'approved', NULL, '{lineage_id}', 3, 0),
      ('{doc_ocr_id}', '{lid}', '{pfx}Can_Xac_Nhan_OCR.pdf', '{sample_pdf_path}', '18 KB', 120, 0,
       'awaiting_ocr_confirm', 10, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'pending', NULL, NULL, 1, 1),
      ('{doc_sim_attach_id}', '{lid}', '{pfx}Trung_Ghep_DoiSach.pdf', '{sample_pdf_path}', '12 KB', 46, 0,
       'awaiting_lineage_confirm', 55, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'pending', NULL, NULL, 1, 1),
      ('{doc_sim_keep_id}', '{lid}', '{pfx}Trung_Luu_DocLap.pdf', '{sample_pdf_path}', '12 KB', 46, 0,
       'awaiting_lineage_confirm', 55, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'pending', NULL, NULL, 1, 1),
      ('{doc_flag_id}', '{lid}', '{pfx}Can_Khieu_Nai.pdf', '{sample_pdf_path}', '14 KB', 20, 0,
       'quarantined', 0, 'Nghi vấn tài liệu cần rà soát', '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'flagged', 'Nội dung đang bị tạm giữ để kiểm tra bản quyền', NULL, 1, 1),
      ('{doc_err_id}', '{lid}', '{pfx}Loi_Quet_Retry.pdf', '{sample_pdf_path}', '11 KB', 15, 0,
       'error', 0, 'Lỗi kết nối OCR tạm thời', '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'pending', NULL, NULL, 1, 1),
      ('{doc_ext_id}', '{lid}', '{pfx}Dang_Quet_Cancel.pdf', '{sample_pdf_path}', '15 KB', 60, 0,
       'extracting', 45, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'pending', NULL, NULL, 1, 1),
      ('{doc_del_id}', '{lid}', '{pfx}Tam_Xoa_Test.pdf', '{sample_pdf_path}', '9 KB', 12, 1,
       'ready', 100, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'approved', NULL, '{del_lineage_id}', 2, 1),
      ('{doc_del_v1_id}', '{lid}', '{pfx}Tam_Xoa_Test_v1.pdf', '{sample_pdf_path}', '8 KB', 10, 1,
       'ready', 100, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'approved', NULL, '{del_lineage_id}', 1, 0),
      ('{doc_lib_id}', '{PEER_LEC_ID}', '{lib_name}', '{sample_pdf_path}', '22 KB', 80, 2,
       'ready', 100, NULL, '{PEER_LEC_NAME}', 1, 'public', 1,
       'Kinh tế học', 'Kinh tế', 'Khoa Kinh tế', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'approved', NULL, NULL, 1, 1)
    ON CONFLICT (id) DO NOTHING;

    UPDATE documents.documents
    SET similar_meta_json = '{sim_meta_esc}'
    WHERE id IN ('{doc_sim_attach_id}', '{doc_sim_keep_id}');

    INSERT INTO documents.document_chapters (id, document_id, chapter_index, title, page_start, page_end)
    VALUES
      ('ch-cap-{t}-1', '{doc_ready_id}', 1, 'Chương 1: Tổng quan', 1, 20),
      ('ch-cap-{t}-2', '{doc_ready_id}', 2, 'Chương 2: Ứng dụng', 21, 45),
      ('ch-cap-{t}-l1', '{doc_lib_id}', 1, 'Chương 1: Cơ sở lý thuyết', 1, 40),
      ('ch-cap-{t}-l2', '{doc_lib_id}', 2, 'Chương 2: Bài tập mẫu', 41, 80)
    ON CONFLICT (id) DO NOTHING;

    INSERT INTO documents.document_chunks (id, document_id, page_number, chapter, char_count, text_snippet, images_json)
    VALUES
      ('chk-cap-{t}-1', '{doc_ready_id}', 2, 'Chương 1: Tổng quan', 120, '{pfx} Cung và cầu xác định giá cân bằng trên thị trường cạnh tranh.', '{chunk_imgs}'),
      ('chk-cap-{t}-2', '{doc_ready_id}', 25, 'Chương 2: Ứng dụng', 110, '{pfx} Thu nhập và thị hiếu làm dịch chuyển toàn bộ đường cầu.', NULL),
      ('chk-cap-{t}-3', '{doc_ready_id}', 30, 'Chương 2: Ứng dụng', 105, '{pfx} Phân biệt chi phí cố định và chi phí biến đổi trong ngắn hạn.', NULL),
      ('chk-cap-{t}-l1', '{doc_lib_id}', 3, 'Chương 1: Cơ sở lý thuyết', 115, '{pfx} Trích đoạn học liệu thư viện chung phục vụ kiểm thử.', NULL)
    ON CONFLICT (id) DO NOTHING;
    """
    r = pg_exec(docs_sql)
    if r.returncode != 0:
        raise RuntimeError(f"seed_dot6_fixtures docs failed: {r.stderr.strip()}")

    qs = get_seed_questions(doc_ready_id, f"{pfx}GiaoTrinh_Ready.pdf", tag=t)
    q_values: List[str] = []
    for q in qs:
        meta = {
            k: q[k] for k in (
                "questionType", "answerMode", "points", "sectionTitle", "correctAnswerIds",
                "shortAnswer", "sampleAnswer", "essayRubric", "statements",
                "matchingPairs", "answerLines", "imageCaption",
            ) if k in q and q[k] not in (None, "", [], 0)
        }
        img_sql = f"'{_sql_esc(q['imageUrl'])}'" if q.get("imageUrl") else "NULL"
        cap_sql = f"'{_sql_esc(q['imageCaption'])}'" if q.get("imageCaption") else "NULL"
        q_values.append(
            f"('{q['id']}', '{doc_ready_id}', '{q['sourceChunkId']}', '{_sql_esc(q['textbookName'])}', "
            f"'{_sql_esc(q['chapter'])}', '{_sql_esc(q['bloomLevel'])}', '{_sql_esc(q['question'])}', "
            f"'{_sql_esc(json.dumps(q.get('options') or [], ensure_ascii=False))}'::jsonb, "
            f"'{_sql_esc(str(q.get('correctAnswerId') or ''))}', '{_sql_esc(q.get('explanation') or '')}', "
            f"{int(q.get('confidenceScore') or 95)}, '{q['status']}', '{lid}', "
            f"{'true' if q.get('hasFormula') else 'false'}, {img_sql}, {cap_sql}, '{_sql_esc(json.dumps(meta, ensure_ascii=False))}'::json)"
        )
    snap_esc = _sql_esc(json.dumps(qs, ensure_ascii=False))
    q_ids_esc = _sql_esc(json.dumps([q["id"] for q in qs]))
    exams_sql = f"""
    INSERT INTO exams.questions (
      id, document_id, source_chunk_id, textbook_name, chapter, bloom_level,
      question_text, options, correct_answer_id, explanation, confidence_score,
      status, created_by, has_formula, image_url, image_caption, extra_metadata
    ) VALUES {','.join(q_values)}
    ON CONFLICT (id) DO NOTHING;

    INSERT INTO exams.exams (
      id, user_id, title, subject, faculty, university, duration_minutes,
      exam_codes, selected_question_ids, questions_snapshot, format
    ) VALUES
      ('{saved_exam_id}', '{lid}', '{pfx}EXAM_SAVED__', 'Kinh tế học', 'Khoa Kinh tế',
       'ĐH Kiểm Thử', 60, '["101","102"]'::jsonb, '{q_ids_esc}'::jsonb, '{snap_esc}', 'docx'),
      ('{del_exam_id}', '{lid}', '{pfx}EXAM_TEMP_DEL__', 'Kinh tế học', 'Khoa Kinh tế',
       'ĐH Kiểm Thử', 45, '["201"]'::jsonb, '{q_ids_esc}'::jsonb, '{snap_esc}', 'docx')
    ON CONFLICT (id) DO NOTHING;
    """
    r2 = pg_exec(exams_sql)
    if r2.returncode != 0:
        raise RuntimeError(f"seed_dot6_fixtures exams failed: {r2.stderr.strip()}")

    return {
        "tag": t, "prefix": pfx,
        "docReadyId": doc_ready_id, "docOcrId": doc_ocr_id, "docFlaggedId": doc_flag_id,
        "docErrId": doc_err_id, "docExtractId": doc_ext_id, "docDelId": doc_del_id,
        "docLibId": doc_lib_id, "savedExamId": saved_exam_id, "delExamId": del_exam_id,
        "questions": qs, "history": build_seed_generation_history(lecturer_id, tag=t), "peerEmail": PEER_LEC_EMAIL,
    }


def cleanup_dot6_isolated_data() -> bool:
    stmts = [
        f"DELETE FROM documents.document_reports WHERE document_id LIKE 'doc-cap-pw-%' OR document_name LIKE '{PREFIX}%' OR reason LIKE '%{PREFIX}%';",
        f"DELETE FROM documents.document_chunks WHERE document_id LIKE 'doc-cap-pw-%' OR id LIKE 'chk-cap-pw-%' OR text_snippet LIKE '{PREFIX}%';",
        f"DELETE FROM documents.document_chapters WHERE document_id LIKE 'doc-cap-pw-%' OR id LIKE 'ch-cap-pw-%';",
        f"DELETE FROM documents.documents WHERE id LIKE 'doc-cap-pw-%' OR name LIKE '{PREFIX}%' OR lineage_id = '{LINEAGE_ID}';",
        f"DELETE FROM exams.question_audit_logs WHERE question_id LIKE 'q-cap-pw-%';",
        f"DELETE FROM exams.exam_audit_logs WHERE exam_id LIKE 'exam-cap-pw-%';",
        f"DELETE FROM exams.exam_variants WHERE exam_id LIKE 'exam-cap-pw-%';",
        f"DELETE FROM exams.exams WHERE id LIKE 'exam-cap-pw-%' OR title LIKE '{PREFIX}%';",
        f"DELETE FROM exams.questions WHERE id LIKE 'q-cap-pw-%' OR question_text LIKE '{PREFIX}%';",
        f"DELETE FROM ai.job_questions WHERE job_id LIKE 'job-cap-pw-%' OR question_id LIKE 'q-cap-pw-%';",
        f"DELETE FROM ai.generation_jobs WHERE id LIKE 'job-cap-pw-%' OR document_id LIKE 'doc-cap-pw-%';",
    ]
    for sql in stmts:
        res = pg_exec(sql)
        if res.returncode != 0:
            print(f"[DOT6_CLEANUP_ERR] {sql[:80]} -> {res.stderr.strip()}")
            return False
    checks = [
        f"SELECT COUNT(*) FROM documents.documents WHERE id LIKE 'doc-cap-pw-%' OR name LIKE '{PREFIX}%';",
        f"SELECT COUNT(*) FROM exams.exams WHERE id LIKE 'exam-cap-pw-%' OR title LIKE '{PREFIX}%';",
        f"SELECT COUNT(*) FROM exams.questions WHERE id LIKE 'q-cap-pw-%' OR question_text LIKE '{PREFIX}%';",
        "SELECT COUNT(*) FROM ai.generation_jobs WHERE id LIKE 'job-cap-pw-%';",
    ]
    for sql in checks:
        chk = pg_exec(sql)
        if chk.returncode != 0 or chk.stdout.strip() != "0":
            print(f"[DOT6_CLEANUP_VERIFY_FAIL] {sql[:80]} -> {chk.stdout.strip()} {chk.stderr.strip()}")
            return False
    subprocess.run(
        ["docker", "exec", "quizgen-document-service", "rm", "-f", "/app/data/uploads/__cap_pw_sample.pdf"],
        capture_output=True, check=False,
    )
    return True
