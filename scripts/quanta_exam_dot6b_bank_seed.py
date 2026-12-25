# -*- coding: utf-8 -*-
"""
Đợt 6B — Seed dữ liệu cô lập cho shard `exam_6b_bank` (tag=`s3`, user=`usr-cap-s3-lec`).
Gồm 7 câu mẫu đa định dạng từ `seed_dot6_fixtures(tag="s3")` + 2 câu đặc biệt (`del`, `sa-txt`)
+ 18 câu bổ sung để kích hoạt phân trang tự nhiên trên cả QuestionListView lẫn PaperPreviewView A4.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

from quanta_dot6_seed import pg_exec, seed_dot6_fixtures

TAG = "s3"
PREFIX = "__CAP_S3_"
DOC_READY_ID = "doc-cap-s3-ready"
SAVED_EXAM_ID = "exam-cap-s3-saved-1"
DEL_EXAM_ID = "exam-cap-s3-del-1"

Q_MCQ_ID = "q-cap-s3-mcq"
Q_ESSAY_ID = "q-cap-s3-essay"
Q_TF_ID = "q-cap-s3-tf"
Q_SA_ID = "q-cap-s3-sa"
Q_SA_TXT_ID = "q-cap-s3-sa-txt"
Q_MATCH_ID = "q-cap-s3-match"
Q_MULTI_ID = "q-cap-s3-multi"
Q_PASSAGE_ID = "q-cap-s3-pass"
Q_DEL_ID = "q-cap-s3-del"


def _sql_esc(s: str) -> str:
    return s.replace("'", "''")


def _build_extra_questions(doc_id: str, doc_name: str) -> List[Dict[str, Any]]:
    extras: List[Dict[str, Any]] = [
        {
            "id": Q_DEL_ID,
            "documentId": doc_id,
            "sourceChunkId": f"chk-cap-{TAG}-1",
            "textbookName": doc_name,
            "chapter": "Chương 1: Tổng quan",
            "bloomLevel": "Nhận biết",
            "questionType": "SINGLE_CHOICE",
            "answerMode": "MCQ_OMR",
            "points": 0.25,
            "sectionTitle": "Phần I. Trắc nghiệm nhiều lựa chọn",
            "question": f"{PREFIX} Câu tạm phục vụ kiểm thử nút xóa trong danh sách câu hỏi.",
            "options": [
                {"id": "A", "label": "A", "text": "Phương án A"},
                {"id": "B", "label": "B", "text": "Phương án B"},
                {"id": "C", "label": "C", "text": "Phương án C"},
                {"id": "D", "label": "D", "text": "Phương án D"},
            ],
            "correctAnswerId": "A",
            "explanation": "Bản ghi tạm để test xóa trên shard s3.",
            "confidenceScore": 90,
            "status": "pending",
            "hasFormula": False,
        },
        {
            "id": Q_SA_TXT_ID,
            "documentId": doc_id,
            "sourceChunkId": f"chk-cap-{TAG}-2",
            "textbookName": doc_name,
            "chapter": "Chương 2: Ứng dụng",
            "bloomLevel": "Thông hiểu",
            "questionType": "SHORT_ANSWER",
            "answerMode": "OMR_2025",
            "points": 1.0,
            "sectionTitle": "Phần IV. Trả lời ngắn",
            "question": f"{PREFIX} Nêu tên loại lạm phát phát sinh khi chi phí sản xuất tăng đột biến?",
            "options": [],
            "correctAnswerId": "",
            "shortAnswer": "Lạm phát chi phí đẩy",
            "explanation": "Đáp án chữ (>4 ký tự) kích hoạt cảnh báo chuyển sang kẻ dòng giấy.",
            "confidenceScore": 92,
            "status": "approved",
            "hasFormula": False,
        },
    ]

    for i in range(1, 19):
        is_essay = i % 3 == 0
        qid = f"q-cap-{TAG}-p{i:02d}"
        if is_essay:
            extras.append({
                "id": qid,
                "documentId": doc_id,
                "sourceChunkId": f"chk-cap-{TAG}-2",
                "textbookName": doc_name,
                "chapter": "Chương 2: Ứng dụng",
                "bloomLevel": "Phân tích",
                "questionType": "ESSAY",
                "answerMode": "WRITTEN",
                "points": 0.5,
                "sectionTitle": "Phần II. Tự luận",
                "question": (
                    f"{PREFIX} [P{i:02d}] Trình bày và phân tích cơ chế tác động của chính sách tài khóa mở rộng "
                    f"đến tổng cầu, sản lượng cân bằng và mức giá chung trong nền kinh tế mở (tình huống số {i})."
                ),
                "options": [],
                "correctAnswerId": "",
                "sampleAnswer": f"Phân tích đầy đủ 3 bước tác động cho tình huống số {i}.",
                "essayRubric": [{"step": "Nêu cơ chế", "score": 0.5}],
                "answerLines": 10,
                "explanation": "Câu tự luận dài phục vụ phân trang A4.",
                "confidenceScore": 91,
                "status": "approved",
                "hasFormula": False,
            })
        else:
            extras.append({
                "id": qid,
                "documentId": doc_id,
                "sourceChunkId": f"chk-cap-{TAG}-1",
                "textbookName": doc_name,
                "chapter": "Chương 1: Tổng quan",
                "bloomLevel": "Thông hiểu" if i % 2 == 0 else "Nhận biết",
                "questionType": "SINGLE_CHOICE",
                "answerMode": "MCQ_OMR",
                "points": 0.25,
                "sectionTitle": "Phần I. Trắc nghiệm nhiều lựa chọn",
                "question": (
                    f"{PREFIX} [P{i:02d}] Trong thị trường cạnh tranh hoàn hảo, khi chi phí biên tăng ở mọi mức "
                    f"sản lượng thì quyết định tối ưu ngắn hạn của doanh nghiệp là gì (bài toán {i})?"
                ),
                "options": [
                    {"id": "A", "label": "A", "text": f"Giảm sản lượng cân bằng (mục {i})"},
                    {"id": "B", "label": "B", "text": f"Tăng sản lượng cân bằng (mục {i})"},
                    {"id": "C", "label": "C", "text": f"Giữ nguyên sản lượng cân bằng (mục {i})"},
                    {"id": "D", "label": "D", "text": f"Đóng cửa ngay lập tức dù P > AVC (mục {i})"},
                ],
                "correctAnswerId": "A",
                "explanation": f"Giải thích ngắn cho câu phân trang số {i}.",
                "confidenceScore": 93,
                "status": "approved",
                "hasFormula": False,
            })
    return extras


def _insert_extra_questions(lecturer_id: str, doc_id: str, extras: List[Dict[str, Any]]) -> None:
    lid = _sql_esc(lecturer_id)
    values: List[str] = []
    for q in extras:
        meta = {
            k: q[k] for k in (
                "questionType", "answerMode", "points", "sectionTitle",
                "shortAnswer", "sampleAnswer", "essayRubric", "answerLines",
            ) if k in q and q[k] not in (None, "", [], 0)
        }
        values.append(
            f"('{q['id']}', '{doc_id}', '{q['sourceChunkId']}', '{_sql_esc(q['textbookName'])}', "
            f"'{_sql_esc(q['chapter'])}', '{_sql_esc(q['bloomLevel'])}', '{_sql_esc(q['question'])}', "
            f"'{_sql_esc(json.dumps(q.get('options') or [], ensure_ascii=False))}'::jsonb, "
            f"'{_sql_esc(str(q.get('correctAnswerId') or ''))}', '{_sql_esc(q.get('explanation') or '')}', "
            f"{int(q.get('confidenceScore') or 90)}, '{q['status']}', '{lid}', "
            f"{'true' if q.get('hasFormula') else 'false'}, NULL, NULL, "
            f"'{_sql_esc(json.dumps(meta, ensure_ascii=False))}'::json)"
        )
    sql = f"""
    INSERT INTO exams.questions (
      id, document_id, source_chunk_id, textbook_name, chapter, bloom_level,
      question_text, options, correct_answer_id, explanation, confidence_score,
      status, created_by, has_formula, image_url, image_caption, extra_metadata
    ) VALUES {','.join(values)}
    ON CONFLICT (id) DO NOTHING;
    """
    res = pg_exec(sql)
    if res.returncode != 0:
        raise RuntimeError(f"seed_exam_6b_bank extra questions failed: {res.stderr.strip()}")


def seed_exam_6b_bank(lecturer_id: str, lecturer_name: str = "__CAP_S3_LEC__") -> Dict[str, Any]:
    """Seed toàn bộ dữ liệu s3 cô lập + trả về questions, savedExams để đồng bộ localStorage."""
    base = seed_dot6_fixtures(lecturer_id, lecturer_name, tag=TAG)
    doc_id = base["docReadyId"]
    doc_name = f"{PREFIX}GiaoTrinh_Ready.pdf"
    extras = _build_extra_questions(doc_id, doc_name)
    _insert_extra_questions(lecturer_id, doc_id, extras)

    all_questions = list(base.get("questions") or []) + extras
    q_ids_json = _sql_esc(json.dumps([q["id"] for q in all_questions]))
    snap_json = _sql_esc(json.dumps(all_questions, ensure_ascii=False))
    upd_sql = f"""
    UPDATE exams.exams
    SET selected_question_ids = '{q_ids_json}'::jsonb,
        questions_snapshot = '{snap_json}'
    WHERE id = '{SAVED_EXAM_ID}';
    """
    r_upd = pg_exec(upd_sql)
    if r_upd.returncode != 0:
        raise RuntimeError(f"seed_exam_6b_bank update saved exam failed: {r_upd.stderr.strip()}")

    saved_exams: List[Dict[str, Any]] = [
        {
            "id": SAVED_EXAM_ID,
            "title": f"{PREFIX}EXAM_SAVED__",
            "subject": "Kinh tế học",
            "faculty": "Khoa Kinh tế",
            "university": "ĐH Kiểm Thử",
            "durationMinutes": 60,
            "examCodes": ["101", "102"],
            "createdAt": "2026-12-25T08:00:00Z",
            "questionCount": len(all_questions),
            "questions": all_questions,
            "format": "docx",
        },
        {
            "id": DEL_EXAM_ID,
            "title": f"{PREFIX}EXAM_TEMP_DEL__",
            "subject": "Kinh tế học",
            "faculty": "Khoa Kinh tế",
            "university": "ĐH Kiểm Thử",
            "durationMinutes": 45,
            "examCodes": ["201"],
            "createdAt": "2026-12-25T07:30:00Z",
            "questionCount": len(base.get("questions") or []),
            "questions": list(base.get("questions") or []),
            "format": "docx",
        },
    ]

    return {
        **base,
        "questions": all_questions,
        "savedExams": saved_exams,
        "extraCount": len(extras),
    }
