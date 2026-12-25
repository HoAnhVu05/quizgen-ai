# -*- coding: utf-8 -*-
"""
Đợt 6B — Seed dữ liệu cô lập cho shard `exam_6b_special`:
  - `s5` (Free, 3 tài liệu chạm trần Free + 1 tài liệu public chưa duyệt cho HOD)
  - `pro` (Pro active, 1 bộ Đời sách v1/v2 + 1 tài liệu chờ xác nhận OCR + câu hỏi hợp lệ & câu hỏi lỗi ảnh)
  - `empty` (0 tài liệu, 0 câu hỏi, 0 lịch sử — không seed gì!)
  - `hod` (Head of Department — duyệt `doc-cap-s5-cap-3`)
Chỉ ghi vào đúng tag/user_id của shard `exam_6b_special`!
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List

from quanta_dot5b_seed import pg_exec
from quanta_dot6_seed import build_minimal_pdf_bytes
from quanta_dot6_seed_questions import TINY_SVG_DATA_URI
from quanta_shard_utils import write_sample_png

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRATCH_DIR = REPO_ROOT / "scratch"

S5_DOC_READY = "doc-cap-s5-ready"
S5_DOC_CAP2 = "doc-cap-s5-cap-2"
S5_DOC_HOD_PENDING = "doc-cap-s5-cap-3"

PRO_DOC_READY = "doc-cap-pro-ready"
PRO_DOC_V1 = "doc-cap-pro-v1"
PRO_DOC_OCR = "doc-cap-pro-ocr"
PRO_LINEAGE_ID = "lin-cap-pro-1"

PRO_Q_MCQ = "q-cap-pro-mcq"
PRO_Q_BROKEN = "q-cap-pro-broken"
BROKEN_IMG_URL = "http://cap-broken.invalid/diagram-404.png"


def _sql_esc(s: str) -> str:
    return str(s).replace("'", "''")


def _push_container_pdf(container_path: str, title: str) -> None:
    pdf_bytes = _build_academic_pdf_bytes(title, "seed-ocr-valid")
    subprocess.run(
        [
            "docker", "exec", "-i", "quizgen-document-service", "sh", "-c",
            f"mkdir -p /app/data/uploads && cat > {container_path}",
        ],
        input=pdf_bytes, capture_output=True, check=False,
    )


def _build_academic_pdf_bytes(title: str, variant_tag: str) -> bytes:
    """Sinh PDF giáo trình Kinh tế vi mô nhiều đoạn để qua kiểm duyệt nội dung học thuật tự nhiên (0 unrelated_junk)."""
    lines = [
        f"University Textbook - Microeconomics ({title})",
        f"Edition Code: {variant_tag}",
        "Chapter 1: Principles of Supply, Demand and Market Equilibrium",
        "1.1 The Law of Demand: Other things equal, when the price of a good rises,",
        "the quantity demanded of the good falls. Conversely, when the price falls,",
        "the quantity demanded rises. The demand schedule illustrates this inverse relationship.",
        "1.2 The Law of Supply: When the price of a good rises, producers find it more",
        "profitable to supply additional units, so quantity supplied increases along the curve.",
        "1.3 Market Equilibrium: Equilibrium occurs at the intersection of supply and demand",
        "curves where quantity supplied equals quantity demanded at the equilibrium price.",
        "If market price exceeds equilibrium price, a surplus puts downward pressure on price.",
        "1.4 Price Elasticity of Demand: Defined as the percentage change in quantity demanded",
        "divided by the percentage change in price. Goods with close substitutes tend to be",
        "more elastic, whereas necessities are generally inelastic in the short run.",
        "Chapter 2: Production Costs and Competitive Firm Decisions",
        "2.1 Fixed costs do not vary with output in the short run, while variable costs change",
        "directly with the level of production. Average total cost equals total cost per unit.",
        "2.2 Marginal cost is the additional cost incurred from producing one extra unit of output.",
        "In a perfectly competitive market, profit is maximized where marginal revenue equals marginal cost.",
        "Review Questions: (1) Explain how a rise in consumer income shifts the demand curve.",
        "(2) Distinguish between a movement along the demand curve and a shift of the demand curve.",
    ]
    ops = ["BT /F1 11 Tf 50 750 Td 14 TL"]
    for i, ln in enumerate(lines):
        safe = "".join(c for c in ln if 32 <= ord(c) < 127).replace("(", "[").replace(")", "]")
        ops.append(f"({safe}) Tj" if i == 0 else f"T* ({safe}) Tj")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("ascii") + stream + b"\nendstream endobj\n",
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


def write_special_media_files() -> Dict[str, Path]:
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    nonce = int(time.time())
    png_path = write_sample_png(SCRATCH_DIR / "s5_sample.png", 36, 36)
    pro_upload_pdf = SCRATCH_DIR / "s5_pro_upload.pdf"
    pro_upload_pdf.write_bytes(_build_academic_pdf_bytes("PRO Upload Dedupe", f"UPLOAD-{nonce}"))
    pro_abort_pdf = SCRATCH_DIR / "s5_pro_abort.pdf"
    pro_abort_pdf.write_bytes(_build_academic_pdf_bytes("PRO Abort Upload", f"ABORT-{nonce}"))
    pro_v3_pdf = SCRATCH_DIR / "s5_pro_v3.pdf"
    pro_v3_pdf.write_bytes(_build_academic_pdf_bytes("PRO Lineage v3", f"V3-{nonce}"))
    return {
        "png": png_path,
        "pro_upload_pdf": pro_upload_pdf,
        "pro_abort_pdf": pro_abort_pdf,
        "pro_v3_pdf": pro_v3_pdf,
    }


def seed_s5_free_capped_and_hod_pending(s5_id: str, s5_name: str = "__CAP_S5_LEC__") -> Dict[str, Any]:
    """Seed 3 tài liệu cho user Free `s5` (chạm trần 3 sách), trong đó `doc-cap-s5-cap-3` shared chưa duyệt cho HOD."""
    pdf_path = "/app/data/uploads/__cap_s5_sample.pdf"
    _push_container_pdf(pdf_path, "CAP S5 Free Textbook")
    lid = _sql_esc(s5_id)
    lname = _sql_esc(s5_name)
    sql = f"""
    INSERT INTO documents.documents (
      id, user_id, name, file_path, file_size, total_pages, chapters_count,
      status, progress, error_message, author_name, is_shared, sharing_scope, is_approved,
      subject, major, faculty, university, academic_level, scan_language,
      moderation_status, moderation_reason, lineage_id, version_number, is_active_version
    ) VALUES
      ('{S5_DOC_READY}', '{lid}', '__CAP_S5_GiaoTrinh_1.pdf', '{pdf_path}', '12 KB', 24, 1,
       'ready', 100, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'CNTT', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'approved', NULL, NULL, 1, 1),
      ('{S5_DOC_CAP2}', '{lid}', '__CAP_S5_GiaoTrinh_2.pdf', '{pdf_path}', '10 KB', 18, 1,
       'ready', 100, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'CNTT', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'approved', NULL, NULL, 1, 1),
      ('{S5_DOC_HOD_PENDING}', '{lid}', '__CAP_S5_Cho_HOD_Duyet.pdf', '{pdf_path}', '15 KB', 32, 1,
       'ready', 100, NULL, '{lname}', 1, 'public', 0,
       'Kinh tế học', 'Kinh tế', 'CNTT', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'approved', NULL, NULL, 1, 1)
    ON CONFLICT (id) DO UPDATE SET
      status = 'ready',
      is_shared = EXCLUDED.is_shared,
      sharing_scope = EXCLUDED.sharing_scope,
      is_approved = EXCLUDED.is_approved;

    INSERT INTO documents.document_chapters (id, document_id, chapter_index, title, page_start, page_end)
    VALUES
      ('ch-cap-s5-1', '{S5_DOC_READY}', 1, 'Chương 1: Nhập môn', 1, 24),
      ('ch-cap-s5-2', '{S5_DOC_CAP2}', 1, 'Chương 1: Cơ sở', 1, 18),
      ('ch-cap-s5-3', '{S5_DOC_HOD_PENDING}', 1, 'Chương 1: Thẩm định HOD', 1, 32)
    ON CONFLICT (id) DO NOTHING;

    INSERT INTO documents.document_chunks (id, document_id, page_number, chapter, char_count, text_snippet, images_json)
    VALUES
      ('chk-cap-s5-1', '{S5_DOC_READY}', 1, 'Chương 1: Nhập môn', 95, '__CAP_S5_ Quy luật cung cầu xác định giá cân bằng trên thị trường.', NULL),
      ('chk-cap-s5-3', '{S5_DOC_HOD_PENDING}', 1, 'Chương 1: Thẩm định HOD', 90, '__CAP_S5_ Học liệu chia sẻ chờ Trưởng bộ môn đóng dấu thẩm định.', NULL)
    ON CONFLICT (id) DO NOTHING;
    """
    r = pg_exec(sql)
    if r.returncode != 0:
        raise RuntimeError(f"seed_s5 failed: {r.stderr.strip()}")
    return {"docReady": S5_DOC_READY, "docHodPending": S5_DOC_HOD_PENDING}


def build_pro_local_questions() -> List[Dict[str, Any]]:
    doc_name = "__CAP_PRO_GiaoTrinh_Ready.pdf"
    return [
        {
            "id": PRO_Q_MCQ,
            "documentId": PRO_DOC_READY,
            "sourceChunkId": "chk-cap-pro-1",
            "textbookName": doc_name,
            "chapter": "Chương 1: Tổng quan",
            "bloomLevel": "Thông hiểu",
            "questionType": "SINGLE_CHOICE",
            "answerMode": "MCQ_OMR",
            "points": 0.5,
            "sectionTitle": "Phần I. Trắc nghiệm",
            "question": "__CAP_PRO_ Khi giá hàng hóa tăng và các yếu tố khác không đổi, lượng cầu thay đổi thế nào?",
            "options": [
                {"id": "A", "label": "A", "text": "Giảm xuống"},
                {"id": "B", "label": "B", "text": "Tăng lên"},
                {"id": "C", "label": "C", "text": "Không đổi"},
                {"id": "D", "label": "D", "text": "Tăng gấp đôi"},
            ],
            "correctAnswerId": "A",
            "explanation": "Theo quy luật cầu, giá và lượng cầu nghịch biến.",
            "confidenceScore": 95,
            "status": "approved",
            "hasFormula": False,
            "hasImage": True,
            "imageUrl": TINY_SVG_DATA_URI,
            "imageCaption": "Sơ đồ cầu hợp lệ PRO",
        },
        {
            "id": PRO_Q_BROKEN,
            "documentId": PRO_DOC_READY,
            "sourceChunkId": "chk-cap-pro-2",
            "textbookName": doc_name,
            "chapter": "Chương 1: Tổng quan",
            "bloomLevel": "Nhận biết",
            "questionType": "SINGLE_CHOICE",
            "answerMode": "MCQ_OMR",
            "points": 0.5,
            "sectionTitle": "Phần I. Trắc nghiệm",
            "question": "__CAP_PRO_ Câu hỏi kiểm thử ảnh lỗi trên biên tập và xem trước đề thi.",
            "options": [
                {"id": "A", "label": "A", "text": "Cầu co giãn"},
                {"id": "B", "label": "B", "text": "Cầu không co giãn"},
                {"id": "C", "label": "C", "text": "Cung cố định"},
                {"id": "D", "label": "D", "text": "Cân bằng tĩnh"},
            ],
            "correctAnswerId": "A",
            "explanation": "Ảnh cố ý bị chặn mạng bằng page.route để test fallback.",
            "confidenceScore": 92,
            "status": "pending",
            "hasFormula": False,
            "hasImage": True,
            "imageUrl": BROKEN_IMG_URL,
            "imageCaption": "Sơ đồ lỗi tải mạng",
        },
    ]


def seed_pro_fixtures(pro_id: str, pro_name: str = "__CAP_PRO_LEC__") -> Dict[str, Any]:
    pdf_path = "/app/data/uploads/__cap_pro_sample.pdf"
    _push_container_pdf(pdf_path, "CAP PRO Seed Textbook")
    lid = _sql_esc(pro_id)
    lname = _sql_esc(pro_name)
    chunk_imgs = _sql_esc(json.dumps([{"url": TINY_SVG_DATA_URI, "caption": "Sơ đồ PRO"}]))
    docs_sql = f"""
    INSERT INTO documents.documents (
      id, user_id, name, file_path, file_size, total_pages, chapters_count,
      status, progress, error_message, author_name, is_shared, sharing_scope, is_approved,
      subject, major, faculty, university, academic_level, scan_language,
      moderation_status, moderation_reason, lineage_id, version_number, is_active_version
    ) VALUES
      ('{PRO_DOC_READY}', '{lid}', '__CAP_PRO_GiaoTrinh_Ready.pdf', '{pdf_path}', '14 KB', 40, 1,
       'ready', 100, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'CNTT', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'approved', NULL, '{PRO_LINEAGE_ID}', 2, 1),
      ('{PRO_DOC_V1}', '{lid}', '__CAP_PRO_GiaoTrinh_v1.pdf', '{pdf_path}', '10 KB', 30, 1,
       'ready', 100, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'CNTT', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'approved', NULL, '{PRO_LINEAGE_ID}', 1, 0),
      ('{PRO_DOC_OCR}', '{lid}', '__CAP_PRO_Can_Xac_Nhan_OCR.pdf', '{pdf_path}', '20 KB', 110, 0,
       'awaiting_ocr_confirm', 10, NULL, '{lname}', 0, 'private', 0,
       'Kinh tế học', 'Kinh tế', 'CNTT', 'ĐH Kiểm Thử', 'Đại học', 'vi',
       'pending', NULL, NULL, 1, 1)
    ON CONFLICT (id) DO UPDATE SET
      status = EXCLUDED.status,
      is_active_version = EXCLUDED.is_active_version;

    INSERT INTO documents.document_chapters (id, document_id, chapter_index, title, page_start, page_end)
    VALUES
      ('ch-cap-pro-1', '{PRO_DOC_READY}', 1, 'Chương 1: Tổng quan', 1, 40),
      ('ch-cap-pro-v1', '{PRO_DOC_V1}', 1, 'Chương 1: Tổng quan v1', 1, 30)
    ON CONFLICT (id) DO NOTHING;

    INSERT INTO documents.document_chunks (id, document_id, page_number, chapter, char_count, text_snippet, images_json)
    VALUES
      ('chk-cap-pro-1', '{PRO_DOC_READY}', 1, 'Chương 1: Tổng quan', 130,
       '__CAP_PRO_ Khi giá hàng hóa tăng, lượng cầu có xu hướng giảm theo quy luật cầu. Độ co giãn đo lường mức phản ứng của người mua.', '{chunk_imgs}'),
      ('chk-cap-pro-2', '{PRO_DOC_READY}', 2, 'Chương 1: Tổng quan', 120,
       '__CAP_PRO_ Điểm cân bằng thị trường là giao điểm của đường cung và đường cầu, xác định giá và sản lượng cân bằng.', NULL)
    ON CONFLICT (id) DO NOTHING;
    """
    r = pg_exec(docs_sql)
    if r.returncode != 0:
        raise RuntimeError(f"seed_pro_fixtures docs failed: {r.stderr.strip()}")

    qs = build_pro_local_questions()
    q_vals: List[str] = []
    for q in qs:
        meta = {k: q[k] for k in ("questionType", "answerMode", "points", "sectionTitle", "imageCaption") if q.get(k) is not None}
        q_vals.append(
            f"('{q['id']}', '{PRO_DOC_READY}', '{q['sourceChunkId']}', '{_sql_esc(q['textbookName'])}', "
            f"'{_sql_esc(q['chapter'])}', '{_sql_esc(q['bloomLevel'])}', '{_sql_esc(q['question'])}', "
            f"'{_sql_esc(json.dumps(q['options'], ensure_ascii=False))}'::jsonb, '{q['correctAnswerId']}', "
            f"'{_sql_esc(q['explanation'])}', {int(q['confidenceScore'])}, '{q['status']}', '{lid}', "
            f"false, '{_sql_esc(q['imageUrl'])}', '{_sql_esc(q['imageCaption'])}', "
            f"'{_sql_esc(json.dumps(meta, ensure_ascii=False))}'::json)"
        )
    q_sql = f"""
    INSERT INTO exams.questions (
      id, document_id, source_chunk_id, textbook_name, chapter, bloom_level,
      question_text, options, correct_answer_id, explanation, confidence_score,
      status, created_by, has_formula, image_url, image_caption, extra_metadata
    ) VALUES {','.join(q_vals)}
    ON CONFLICT (id) DO UPDATE SET
      image_url = EXCLUDED.image_url,
      status = EXCLUDED.status;
    """
    r2 = pg_exec(q_sql)
    if r2.returncode != 0:
        raise RuntimeError(f"seed_pro_fixtures questions failed: {r2.stderr.strip()}")
    return {"docReady": PRO_DOC_READY, "docOcr": PRO_DOC_OCR, "questions": qs}


def clear_own_workspace_sync(user_ids: List[str]) -> None:
    """Xóa riêng workspace sync, abuse logs & mở khóa auto-lock CHỈ cho 4 user owned của `exam_6b_special`."""
    allowed = {"usr-cap-empty-lec", "usr-cap-pro-lec", "usr-cap-s5-lec", "usr-cap-hod-lec"}
    safe_ids = [u for u in user_ids if u in allowed]
    if not safe_ids:
        return
    uid_in = ", ".join(f"'{_sql_esc(u)}'" for u in safe_ids)
    stmts = [
        f"DELETE FROM exams.user_workspace_syncs WHERE user_id IN ({uid_in});",
        f"DELETE FROM documents.document_abuse_logs WHERE user_id IN ({uid_in});",
        f"UPDATE auth.users SET is_active = true, status = 'active', locked_until = NULL, locked_at = NULL, lock_type = NULL, lock_reason = NULL WHERE id IN ({uid_in});",
    ]
    for sql in stmts:
        r = pg_exec(sql)
        if r.returncode != 0:
            print(f"[SPECIAL_OWN_RESET_ERR] {sql[:60]} -> {r.stderr.strip()}")


def query_doc_is_approved(doc_id: str) -> str:
    r = pg_exec(f"SELECT is_approved FROM documents.documents WHERE id = '{_sql_esc(doc_id)}';")
    return r.stdout.strip() if r.returncode == 0 else f"ERR:{r.stderr.strip()}"
