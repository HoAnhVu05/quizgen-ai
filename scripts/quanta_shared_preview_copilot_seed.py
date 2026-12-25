# -*- coding: utf-8 -*-
"""
Đợt 8 — Seed & Media Generator cô lập cho shard `shared_preview_copilot` (`s10`).
- Sinh tệp PDF, PNG, XLSX (130 hàng, 2 sheet bằng stdlib `zipfile`, 0 dùng npm `xlsx`),
  XLS cũ (để mở nhánh báo lỗi Excel nguyên bản), DOCX (stdlib `zipfile`), TXT.
- Upload tệp thật qua `POST /api/v1/documents/qgroups/upload-attachment`.
- Seed cô lập: Q-Group `qg-cap-s10-preview`, bài viết Forum có ảnh `post-cap-s10-lightbox`,
  `ai.user_academic_memories`, và 105 tin nhắn `ai.copilot_messages` (0 gọi Gemini!).
"""

from __future__ import annotations

import json
import subprocess
import urllib.request
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from quanta_dot5b_seed import pg_exec
from quanta_shard_utils import write_sample_png

REPO_ROOT = Path(__file__).resolve().parents[1]
PREFIX = "__CAP_S10_"
PREVIEW_QG_ID = "qg-cap-s10-preview"
PREVIEW_QG_CODE = "CAPS10PV"
PREVIEW_QG_NAME = f"{PREFIX}PREVIEW_QG__"
LIGHTBOX_POST_ID = "post-cap-s10-lightbox"
LIGHTBOX_POST_TITLE = f"{PREFIX}LIGHTBOX_POST__"
API_BASE = "http://127.0.0.1:8000/api/v1"


def _sql_esc(s: str) -> str:
    return str(s).replace("'", "''")


def _build_minimal_pdf(path: Path, text: str) -> Path:
    stream = f"BT /F1 14 Tf 50 740 Td ({text}) Tj ET".encode("latin-1", errors="replace")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    path.write_bytes(bytes(buf))
    return path


def _build_minimal_xlsx(path: Path, row_count: int = 130) -> Path:
    def _row_xml(r_idx: int, cells: List[str]) -> str:
        parts = []
        for c_idx, val in enumerate(cells):
            col = chr(65 + c_idx)
            esc = val.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            if val.isdigit():
                parts.append(f'<c r="{col}{r_idx}"><v>{esc}</v></c>')
            else:
                parts.append(f'<c r="{col}{r_idx}" t="inlineStr"><is><t>{esc}</t></is></c>')
        return f'<row r="{r_idx}">{"".join(parts)}</row>'

    rows1 = [_row_xml(1, ["MSSV", "HoTen", "MonHoc", "Diem"])]
    for i in range(1, row_count + 1):
        label = "ALPHA_MATCH" if i == 5 else f"SV_{i:03d}"
        rows1.append(_row_xml(i + 1, [f"240{i:04d}", label, "Quanta QA", str((i % 10) + 1)]))
    sheet1 = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(rows1)}</sheetData></worksheet>'
    )
    sheet2 = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{_row_xml(1, ["ChiSo", "GiaTri"])}{_row_xml(2, ["TongSV", str(row_count)])}</sheetData></worksheet>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '</Types>'
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets>'
        '<sheet name="BangDiem" sheetId="1" r:id="rId1"/>'
        '<sheet name="TongHop" sheetId="2" r:id="rId2"/>'
        '</sheets></workbook>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>'
    )
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
        '</styleSheet>'
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/styles.xml", styles)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1)
        zf.writestr("xl/worksheets/sheet2.xml", sheet2)
    return path


def _build_minimal_docx(path: Path, text: str) -> Path:
    esc = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )
    doc = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body><w:p><w:r><w:t>{esc}</w:t></w:r></w:p></w:body></w:document>'
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc)
    return path


def prepare_s10_media_files() -> Dict[str, Path]:
    d = REPO_ROOT / "scratch"
    d.mkdir(parents=True, exist_ok=True)
    pdf = _build_minimal_pdf(d / "__cap_s10_sample.pdf", "QuizGen AI CAP S10 Preview PDF")
    png = write_sample_png(d / "__cap_s10_sample.png", 64, 48)
    xlsx = _build_minimal_xlsx(d / "__cap_s10_sample.xlsx", row_count=130)
    xls = d / "__cap_s10_legacy.xls"
    xls.write_bytes(b"LEGACY_XLS_STUB_CAP_S10")
    docx = _build_minimal_docx(d / "__cap_s10_sample.docx", "QuizGen AI CAP S10 Preview DOCX")
    txt = d / "__cap_s10_sample.txt"
    txt.write_text(f"{PREFIX} Tep van ban mau dinh kem Quanta Copilot.\n", encoding="utf-8")
    return {"pdf": pdf, "png": png, "xlsx": xlsx, "xls": xls, "docx": docx, "txt": txt}


def upload_qgroup_file(file_path: Path, mime_type: str, auth_token: str = "") -> Dict[str, Any]:
    boundary = f"----CapS10{uuid.uuid4().hex}"
    raw = file_path.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
        f"Content-Type: {mime_type}\r\n\r\n"
    ).encode("utf-8") + raw + f"\r\n--{boundary}--\r\n".encode("utf-8")
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"
    req = urllib.request.Request(f"{API_BASE}/documents/qgroups/upload-attachment", data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def seed_s10_preview_fixtures(owner_email: str, owner_name: str, auth_token: str) -> Dict[str, Any]:
    files = prepare_s10_media_files()
    up_pdf = upload_qgroup_file(files["pdf"], "application/pdf", auth_token)
    up_png = upload_qgroup_file(files["png"], "image/png", auth_token)
    up_xlsx = upload_qgroup_file(files["xlsx"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", auth_token)
    up_xls = upload_qgroup_file(files["xls"], "application/vnd.ms-excel", auth_token)
    up_docx = upload_qgroup_file(files["docx"], "application/vnd.openxmlformats-officedocument.wordprocessingml.document", auth_token)

    attachments = [
        {"id": "att-s10-pdf", "type": "file", "name": "__cap_s10_sample.pdf", "size": up_pdf["size"], "fileUrl": up_pdf["fileUrl"], "fileType": "application/pdf"},
        {"id": "att-s10-pdf-err", "type": "file", "name": "__cap_s10_missing.pdf", "size": "1 KB", "fileUrl": "/api/v1/documents/qgroups/attachments/__cap_s10_missing_404.pdf", "fileType": "application/pdf"},
        {"id": "att-s10-xlsx", "type": "file", "name": "__cap_s10_sample.xlsx", "size": up_xlsx["size"], "fileUrl": up_xlsx["fileUrl"], "fileType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
        {"id": "att-s10-xls-err", "type": "file", "name": "__cap_s10_legacy.xls", "size": up_xls["size"], "fileUrl": up_xls["fileUrl"], "fileType": "application/vnd.ms-excel"},
        {"id": "att-s10-png", "type": "file", "name": "__cap_s10_sample.png", "size": up_png["size"], "fileUrl": up_png["fileUrl"], "fileType": "image/png"},
        {"id": "att-s10-docx", "type": "file", "name": "__cap_s10_sample.docx", "size": up_docx["size"], "fileUrl": up_docx["fileUrl"], "fileType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    ]
    em = owner_email.strip().lower()
    nm = owner_name.strip() or "__CAP_S10_LEC__"
    qg_payload = json.dumps({
        "id": PREVIEW_QG_ID, "code": PREVIEW_QG_CODE, "name": PREVIEW_QG_NAME,
        "description": "Kênh tạm kiểm thử DocumentPreviewModal shard s10",
        "department": "CNTT", "ownerEmail": em, "ownerName": nm, "joinPolicy": "open",
        "isDirect": False, "isStudyChannel": False, "members": [em], "memberCount": 1, "pinnedBy": [],
        "messages": [{
            "id": "msg-cap-s10-files", "senderEmail": em, "senderName": nm,
            "content": f"{PREFIX} Bộ tệp xem trước PDF, XLSX, XLS, PNG, DOCX",
            "timestamp": "10:00", "createdAt": "2026-12-25T03:00:00Z", "attachments": attachments,
        }],
    }, ensure_ascii=False)
    r1 = pg_exec(
        "INSERT INTO social.qgroups (id, code, is_direct, owner_email, updated_at_ms, payload) "
        f"VALUES ('{PREVIEW_QG_ID}', '{PREVIEW_QG_CODE}', false, '{_sql_esc(em)}', 1798000100000, '{_sql_esc(qg_payload)}'::jsonb) "
        "ON CONFLICT (id) DO UPDATE SET owner_email = EXCLUDED.owner_email, payload = EXCLUDED.payload;"
    )
    if r1.returncode != 0:
        raise RuntimeError(f"seed qgroup s10 failed: {r1.stderr.strip()}")

    post_payload = json.dumps({
        "id": LIGHTBOX_POST_ID, "title": LIGHTBOX_POST_TITLE,
        "content": f"{PREFIX} Bài viết kiểm thử ImageLightboxModal.",
        "authorEmail": em, "authorName": nm, "authorRole": "lecturer",
        "category": "general", "tags": ["CAPS10"], "imageUrl": up_png["fileUrl"],
        "likes": [], "comments": [], "createdAt": "2026-12-25T03:00:00Z", "timestamp": "Vừa xong",
    }, ensure_ascii=False)
    r2 = pg_exec(
        "INSERT INTO social.forum_posts (id, author_email, category, created_at_ms, payload) "
        f"VALUES ('{LIGHTBOX_POST_ID}', '{_sql_esc(em)}', 'general', 1798000100000, '{_sql_esc(post_payload)}'::jsonb) "
        "ON CONFLICT (id) DO UPDATE SET author_email = EXCLUDED.author_email, payload = EXCLUDED.payload;"
    )
    if r2.returncode != 0:
        raise RuntimeError(f"seed forum post s10 failed: {r2.stderr.strip()}")
    return {"files": files, "pngUrl": up_png["fileUrl"], "pdfUrl": up_pdf["fileUrl"], "qgId": PREVIEW_QG_ID, "postId": LIGHTBOX_POST_ID}


def seed_s10_copilot_history(user_id: str) -> None:
    """Seed `ai.user_academic_memories` + 106 tin nhắn `ai.copilot_messages` chứa mọi loại markdown card (0 Gemini!)."""
    uid = _sql_esc(user_id)
    pg_exec(
        "INSERT INTO ai.user_academic_memories (user_id, subject_areas, preferred_bloom_ratio, custom_notes, interaction_count) "
        f"VALUES ('{uid}', '[\"Kiểm thử Phần mềm\", \"Cơ sở dữ liệu\"]'::jsonb, '{{\"know\":30,\"understand\":40,\"apply\":20,\"analyze\":10}}'::jsonb, "
        "'[\"__CAP_S10_ Ghi chú mẫu\"]'::jsonb, 5) "
        "ON CONFLICT (user_id) DO UPDATE SET subject_areas = EXCLUDED.subject_areas, interaction_count = 5;"
    )
    sample_q = {
        "id": "q-cap-s10-1", "question": f"{PREFIX} Thuật toán sắp xếp nào có độ phức tạp trung bình O(n log n)?",
        "options": [{"id": "A", "text": "Bubble Sort"}, {"id": "B", "text": "Merge Sort"}, {"id": "C", "text": "Linear Search"}, {"id": "D", "text": "Selection Sort"}],
        "correctAnswerId": "B", "explanation": "Merge Sort chia để trị đạt O(n log n).", "bloomLevel": "Thông hiểu",
    }
    sample_qs = [sample_q, {**sample_q, "id": "q-cap-s10-2", "question": f"{PREFIX} Khóa chính (Primary Key) có tính chất gì?"}, {**sample_q, "id": "q-cap-s10-3", "question": f"{PREFIX} Chuẩn hóa 3NF loại bỏ phụ thuộc gì?"}]
    base_dt = datetime(2026, 12, 24, 1, 0, 0, tzinfo=timezone.utc)
    values_sql: List[str] = []
    # 98 tin nhắn cũ để limit=100 luôn có hasMore=true -> hiện copilot-load-older-btn!
    for i in range(98):
        ts = (base_dt + timedelta(seconds=i * 10)).isoformat()
        role = "user" if i % 2 == 0 else "assistant"
        values_sql.append(f"('msg-cap-s10-old-{i:03d}', '{uid}', '{role}', '{PREFIX} Tin nhan lich su #{i}', '[]'::jsonb, '{ts}')")

    rich_cards: List[tuple[str, str, List[Dict[str, Any]]]] = [
        ("code", "Ví dụ mã nguồn kiểm thử:\n```python\nprint('__CAP_S10_OK__')\n```", []),
        ("nav", "Điều hướng nhanh tới màn hình:", [{"type": "navigate", "data": {"targetScreen": "dashboard", "label": f"{PREFIX} Mở Bảng Điều Khiển"}}]),
        ("vh", "Liên kết ngoài từ Bàn tay ảo:", [{"type": "virtual_hands", "data": {"actionType": "open_url", "targetName": "Trang tham khảo", "payload": {"href": "https://example.com/cap-s10-ext"}}}]),
        ("exp", "Tệp xuất đề kiểm thử:", [{"type": "export_docx", "data": {"title": f"{PREFIX} Đề xuất Word", "questionCount": 3, "questions": sample_qs, "format": "docx"}}]),
        ("patch", "Đề xuất chỉnh sửa câu hỏi:", [{"type": "patch_question", "data": {"questionId": "q-cap-s10-1", "diffSummary": f"{PREFIX} Tăng mức Bloom", "patch": {"question": f"{PREFIX} Câu đã vá", "bloomLevel": "Vận dụng", "correctAnswerId": "B"}}}]),
        ("bp1", "Kế hoạch sinh đề 1 (Tự chỉnh & Bắt đầu):", [{"type": "exam_blueprint", "data": {"documentName": f"{PREFIX} Giáo trình mẫu", "chapter": "Chương 1", "questionCount": 4, "bloomRatio": {"know": 25, "understand": 25, "apply": 25, "analyze": 25}}}]),
        ("imp1", "Bộ đề nhập vào Bước 4:", [{"type": "import_exam", "data": {"title": f"{PREFIX} Bộ đề nạp Ngân hàng", "questions": sample_qs}}]),
        ("imp2", "Bộ đề nhập vào Bước 3:", [{"type": "import_exam", "data": {"title": f"{PREFIX} Bộ đề nạp Thẩm định", "questions": sample_qs}}]),
        ("tkt", "Phiếu hỗ trợ kỹ thuật:", [{"type": "support_ticket", "data": {"title": f"{PREFIX} Ticket kiểm thử", "category": "system_bug", "description": f"{PREFIX} Mô tả sự cố kiểm thử shard s10", "autoSubmit": False}}]),
    ]
    for idx, (tag, content, actions) in enumerate(rich_cards):
        ts = (base_dt + timedelta(seconds=(100 + idx) * 10)).isoformat()
        act_json = _sql_esc(json.dumps(actions, ensure_ascii=False))
        values_sql.append(f"('msg-cap-s10-card-{tag}', '{uid}', 'assistant', '{_sql_esc(content)}', '{act_json}'::jsonb, '{ts}')")

    sql = (
        "INSERT INTO ai.copilot_messages (id, user_id, role, content, actions, created_at) VALUES "
        + ",\n".join(values_sql)
        + " ON CONFLICT (id) DO UPDATE SET content = EXCLUDED.content, actions = EXCLUDED.actions, created_at = EXCLUDED.created_at;"
    )
    res = pg_exec(sql)
    if res.returncode != 0:
        raise RuntimeError(f"seed copilot history s10 failed: {res.stderr.strip()}")


def cleanup_s10_extra_state(user_id: str) -> None:
    """Dọn phần dư riêng của `s10`: academic memory + file upload có `__cap_s10_`."""
    pg_exec(f"DELETE FROM ai.user_academic_memories WHERE user_id = '{_sql_esc(user_id)}';")
    subprocess.run(
        ["docker", "exec", "quizgen-document-service", "sh", "-c", "rm -f /app/data/uploads/qgroup_attachments/*cap_s10_* /app/data/uploads/__cap_s10_*"],
        capture_output=True, check=False,
    )
