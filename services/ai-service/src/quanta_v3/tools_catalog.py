# -*- coding: utf-8 -*-
"""
Quanta v3.3 — Clean 3-Layer 7-Domain Composable Atomic Tools Catalog (`tools_catalog.py`):
- Định nghĩa đúng 23 Composable Atomic Commands chuẩn hóa (9 Read + 14 Write/UI) trên 7 miền:
  `docs_generate`, `review_bank_export`, `qgroup`, `forum`, `study_groups`, `billing_support`, `general`.
- Tách bạch tuyệt đối Read != Write (`READONLY_ACTION_ALLOWLIST = {}`):
  - Read (9):  doc.list, doc.readPages, doc.searchRag, exam.list, qgroup.findContacts,
               forum.listPosts, studyGroup.list, billing.read, web.search
  - Write (14): doc.manage, exam.generate, exam.reviewAction, exam.export, qgroup.sendMessage,
                qgroup.chatManage, qgroup.group, qgroup.friend, forum.managePost,
                studyGroup.manage, account.manage, payment.manage, support.prepareTicket, ui.openView
- Hỗ trợ cầu tương thích 5->7 miền (`qgroup_forum` -> `qgroup` + `forum`, `general_admin` -> `general`)
  và chuẩn hóa biến thể tên tool cũ (`qgroup.setMute` -> `qgroup.chatManage`).
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, Iterable, List, Optional, Set

from google.genai import types

try:
    from ..copilot_router import DOMAINS, route_intent
except (ImportError, ValueError):
    try:
        from src.copilot_router import DOMAINS, route_intent
    except ImportError:
        from copilot_router import DOMAINS, route_intent

try:
    from .executors import execute_domain_tool, norm_result as _norm_result
except ImportError:
    from src.quanta_v3.executors import execute_domain_tool, norm_result as _norm_result

T = types.Type
Schema = types.Schema
FuncDecl = types.FunctionDeclaration


def _s(desc: str, enum: Optional[List[str]] = None) -> Schema:
    return Schema(type=T.STRING, description=desc, enum=enum) if enum else Schema(type=T.STRING, description=desc)


def _i(desc: str) -> Schema:
    return Schema(type=T.INTEGER, description=desc)


def _b(desc: str) -> Schema:
    return Schema(type=T.BOOLEAN, description=desc)


def _obj(props: Dict[str, Schema], required: Optional[List[str]] = None, desc: str = "") -> Schema:
    return Schema(type=T.OBJECT, properties=props, required=required or [], description=desc)


def _arr(item: Schema, desc: str = "") -> Schema:
    return Schema(type=T.ARRAY, items=item, description=desc)


_ATTACHMENT_SCHEMA = _obj(
    {
        "id": _s("ID tệp đính kèm"),
        "type": _s("Loại tệp", enum=["image", "file", "textbook"]),
        "name": _s("Tên hiển thị"),
        "fileType": _s("MIME type"),
        "fileUrl": _s("URL tệp"),
        "documentId": _s("ID giáo trình"),
        "size": _i("Bytes"),
    },
    desc="Tệp/sách đính kèm",
)


READ_TOOL_NAMES: Set[str] = {
    "doc.list",
    "doc.readPages",
    "doc.searchRag",
    "exam.list",
    "qgroup.findContacts",
    "forum.listPosts",
    "studyGroup.list",
    "billing.read",
    "web.search",
}

WRITE_TOOL_NAMES: Set[str] = {
    "doc.manage",
    "exam.generate",
    "exam.reviewAction",
    "exam.export",
    "qgroup.sendMessage",
    "qgroup.chatManage",
    "qgroup.group",
    "qgroup.friend",
    "forum.managePost",
    "studyGroup.manage",
    "account.manage",
    "payment.manage",
    "support.prepareTicket",
    "ui.openView",
}

V3_DOMAIN_TOOLS: Dict[str, Set[str]] = {
    "docs_generate": {
        "doc.list",
        "doc.readPages",
        "doc.searchRag",
        "doc.manage",
        "exam.generate",
        "ui.openView",
    },
    "review_bank_export": {
        "doc.list",
        "exam.list",
        "exam.reviewAction",
        "exam.export",
        "ui.openView",
    },
    "qgroup": {
        "qgroup.findContacts",
        "qgroup.sendMessage",
        "qgroup.chatManage",
        "qgroup.group",
        "qgroup.friend",
        "exam.list",
        "ui.openView",
    },
    "forum": {
        "forum.listPosts",
        "forum.managePost",
        "doc.list",
        "ui.openView",
    },
    "study_groups": {
        "studyGroup.list",
        "studyGroup.manage",
        "exam.list",
        "ui.openView",
    },
    "billing_support": {
        "billing.read",
        "account.manage",
        "payment.manage",
        "support.prepareTicket",
        "doc.searchRag",
        "ui.openView",
    },
    "general": {
        "doc.list",
        "doc.searchRag",
        "exam.list",
        "billing.read",
        "account.manage",
        "web.search",
        "ui.openView",
    },
}

_DOMAIN_COMPAT_MAP: Dict[str, tuple[str, ...]] = {
    "qgroup_forum": ("qgroup", "forum"),
    "general_admin": ("general",),
}

V3_TOOL_STATUS_LABELS: Dict[str, str] = {
    "doc.list": "Đang tra cứu thư viện giáo trình...",
    "doc.readPages": "Đang đọc nội dung trang & mục lục giáo trình...",
    "doc.searchRag": "Đang tìm kiếm ngữ nghĩa trong giáo trình & tri thức hệ thống...",
    "doc.manage": "Đang thao tác quản lý, xem trước hoặc chia sẻ giáo trình...",
    "exam.list": "Đang tra cứu Ngân hàng Đề thi & chi tiết câu hỏi...",
    "exam.inspect": "Đang đọc chi tiết câu hỏi trong đề thi...",
    "exam.generate": "Đang khởi chạy quy trình sinh đề trên Exam Studio...",
    "exam.reviewAction": "Đang thao tác duyệt/chỉnh sửa câu hỏi Bước 3...",
    "exam.export": "Đang xuất tệp đề thi chuẩn A4...",
    "qgroup.findContacts": "Đang tra cứu danh bạ bạn bè & hội nhóm Q-Group...",
    "qgroup.sendMessage": "Đang gửi tin nhắn/tài liệu qua Q-Group...",
    "qgroup.chatManage": "Đang cập nhật cài đặt hội thoại Q-Group...",
    "qgroup.setMute": "Đang cập nhật trạng thái thông báo Q-Group...",
    "qgroup.group": "Đang thao tác quản lý nhóm chuyên môn Q-Group...",
    "qgroup.friend": "Đang xử lý kết nối bạn bè Q-Group...",
    "forum.listPosts": "Đang tìm kiếm bài viết trên Diễn đàn Học thuật...",
    "forum.managePost": "Đang thực hiện thao tác trên Diễn đàn Học thuật...",
    "studyGroup.list": "Đang tra cứu Kênh học tập, thành viên & bài tập sinh viên...",
    "studyGroup.manage": "Đang thao tác Kênh học tập & giao bài cho sinh viên...",
    "billing.read": "Đang tra cứu hồ sơ, gói cước, hạn mức token & phiếu hỗ trợ...",
    "support.prepareTicket": "Đang tạo/soạn phiếu hỗ trợ kỹ thuật...",
    "account.manage": "Đang cập nhật hồ sơ cá nhân, tùy chọn & phiên đăng nhập...",
    "payment.manage": "Đang xử lý mã giảm giá & tạo đơn nâng cấp gói cước...",
    "ui.openView": "Quanta đang điều hướng & thao tác giao diện...",
    "web.search": "Đang tra cứu thông tin thực tế trên Internet...",
}


V3_TOOLS: Dict[str, Dict[str, Any]] = {
    "doc.list": {
        "name": "doc.list",
        "readOnly": True,
        "domains": ["docs_generate", "review_bank_export", "general"],
        "description": "Tra cứu giáo trình, tiến độ, preflight chương, phiên bản, tổng quan hoặc hạn mức tải lên.",
        "schema": _obj(
            {
                "scope": _s(
                    "Mặc định documents",
                    enum=["documents", "progress", "preflight", "versions", "dashboard_summary", "upload_guard"],
                ),
                "document_id": _s("ID sách (progress/preflight/versions)"),
                "chapters": _s("Chương cách '||'"),
                "keyword": _s("Từ khóa tên"),
                "include_shared": _b("Gồm sách chung"),
                "limit": _i("1-50"),
                "offset": _i("Offset"),
            }
        ),
    },
    "doc.readPages": {
        "name": "doc.readPages",
        "readOnly": True,
        "domains": ["docs_generate"],
        "description": "Đọc mục lục chương hoặc trang cụ thể theo `document_id` (tìm nội dung dùng `doc.searchRag`).",
        "schema": _obj(
            {
                "document_id": _s("ID giáo trình"),
                "start_page": _i("Trang đầu"),
                "end_page": _i("Trang cuối"),
                "include_chapters": _b("Kèm danh sách chương"),
                "chapter_query": _s("Từ khóa chương"),
            },
            required=["document_id"],
        ),
    },
    "doc.searchRag": {
        "name": "doc.searchRag",
        "readOnly": True,
        "domains": ["docs_generate", "billing_support", "general"],
        "description": "Tìm ngữ nghĩa RAG trong giáo trình (`textbook`) hoặc hướng dẫn hệ thống (`system`).",
        "schema": _obj(
            {
                "query": _s("Câu hỏi/từ khóa cần tìm"),
                "document_id": _s("Lọc ID giáo trình"),
                "scope": _s("Mặc định textbook", enum=["textbook", "system"]),
                "top_k": _i("Số đoạn (mặc định 5)"),
            },
            required=["query"],
        ),
    },
    "doc.manage": {
        "name": "doc.manage",
        "readOnly": False,
        "domains": ["docs_generate"],
        "description": "Quản lý sách: xem, sửa, chia sẻ, xóa, OCR, xử lý lại, bản mặc định, ghép trùng, báo cáo/khiếu nại/HOD.",
        "schema": _obj(
            {
                "action": _s(
                    "Lệnh",
                    enum=[
                        "preview", "update", "share", "share_email", "delete", "confirm_ocr", "cancel_ocr",
                        "retry", "reprocess", "analyze_metadata", "set_default_version", "resolve_similar", "report", "appeal", "approve_hod",
                    ],
                ),
                "documentId": _s("ID"),
                "documentName": _s("Tên"),
                "pageNumber": _i("Trang"),
                "name": _s("Tên mới"),
                "authorName": _s("TG"),
                "subject": _s("Môn"),
                "major": _s("Ngành"),
                "faculty": _s("Khoa"),
                "university": _s("Trường"),
                "academicLevel": _s("Bậc"),
                "sharingScope": _s("Phạm vi", enum=["private", "public", "qgroup", "department"]),
                "is_shared": _b("Share?"),
                "recipientEmails": _arr(_s("Email"), desc="DS email"),
                "shareWith": _s("Email"),
                "message": _s("Nhắn"),
                "attachFile": _b("Đính?"),
                "versionId": _s("ID bản"),
                "deleteScope": _s("Phạm vi xóa", enum=["version", "lineage"]),
                "resolveAction": _s("Trùng", enum=["attach_lineage", "keep_independent", "discard_use_existing"]),
                "reason": _s("Lý do"),
                "category": _s(
                    "Loại",
                    enum=["font_or_math_error", "inappropriate_18plus", "junk_non_academic", "wrong_metadata_duplicate", "other"],
                ),
                "pageHint": _s("Trang lỗi"),
                "ocrAction": _s("OCR", enum=["proceed", "cancel"]),
                "mode": _s("Mode", enum=["unified", "font", "rag", "force_reparse"]),
                "isApproved": _b("HOD?"),
            },
            required=["action"],
        ),
    },
    "exam.list": {
        "name": "exam.list",
        "readOnly": True,
        "domains": ["review_bank_export", "qgroup", "study_groups", "general"],
        "description": "Tra cứu đề thi, vết khảo thí, thống kê, Bloom, dashboard, hoạt động hoặc môn học.",
        "schema": _obj(
            {
                "scope": _s(
                    "Mặc định exams",
                    enum=["exams", "audit_logs", "analytics", "bloom", "dashboard", "activities", "subjects"],
                ),
                "keyword": _s("Từ khóa tên đề/môn/câu hỏi"),
                "exam_id": _s("ID đề thi"),
                "examId": _s("Alias exam_id"),
                "question_id": _s("ID câu hỏi (audit_logs)"),
                "status": _s("Lọc Bloom", enum=["approved", "pending", "rejected", "all"]),
                "document_id": _s("Lọc ID giáo trình"),
                "include_questions": _b("Kèm danh sách câu hỏi"),
                "limit": _i("1-50 (mặc định 20)"),
            }
        ),
    },
    "exam.generate": {
        "name": "exam.generate",
        "readOnly": False,
        "domains": ["docs_generate"],
        "description": (
            "Sinh đề/câu hỏi mới Bước 2 (`ui_workflow` mặc định; `blueprint` chỉ khi user yêu cầu dựng ma trận). "
            "KHÔNG dùng để mở/xem đề cũ (dùng `exam.list` hoặc `ui.openView`). Hỗ trợ đa phần & chuẩn đề."
        ),
        "schema": _obj(
            {
                "bookId": _s("ID giáo trình"),
                "bookName": _s("Tên giáo trình"),
                "topicQuery": _s("Chủ đề môn thuần (không gộp số câu/giờ giao bài)"),
                "chapterTitle": _s("Tên chương/phạm vi"),
                "questionCount": _i("Tổng số câu"),
                "bloomRatio": _s("VD '40/30/20/10'"),
                "know": _i("% Nhận biết"),
                "understand": _i("% Thông hiểu"),
                "apply": _i("% Vận dụng"),
                "analyze": _i("% Phân tích"),
                "pedagogicalPrompt": _s("Chỉ dẫn sư phạm"),
                "mode": _s("Mặc định ui_workflow", enum=["ui_workflow", "blueprint"]),
                "mcqCount": _i("Số câu MCQ 4 chọn 1"),
                "essayCount": _i("Số câu tự luận"),
                "trueFalseCount": _i("Số câu Đúng/Sai"),
                "shortAnswerCount": _i("Số câu trả lời ngắn"),
                "matchingCount": _i("Số câu ghép đôi"),
                "sections": _arr(
                    _obj(
                        {
                            "title": _s("Tên phần"),
                            "questionType": _s("Loại câu", enum=["SINGLE_CHOICE", "MULTIPLE_RESPONSE", "TRUE_FALSE_GROUP", "SHORT_ANSWER", "MATCHING", "ESSAY"]),
                            "answerMode": _s("Chế độ trả lời", enum=["MCQ_OMR", "OMR_2025", "WRITTEN"]),
                            "totalQuestions": _i("Số câu phần này"),
                            "scorePerQuestion": Schema(type=T.NUMBER, description="Điểm/câu"),
                            "instruction": _s("Hướng dẫn"),
                        },
                        required=["questionType", "totalQuestions"],
                    ),
                    desc="Cấu trúc đa phần tùy biến",
                ),
                "examStandard": _s("Chuẩn đề", enum=["UNIVERSITY_ABCD", "THPT_2025", "GENERAL_PAPER"]),
                "domain": _s("Lĩnh vực", enum=["auto", "stem", "language", "social", "medical"]),
            }
        ),
    },
    "exam.reviewAction": {
        "name": "exam.reviewAction",
        "readOnly": False,
        "domains": ["review_bank_export"],
        "description": (
            "Duyệt/sửa Bước 3 & Ngân hàng Đề Bước 4 (không xuất file — dùng `exam.export`). "
            "Khi `patch_question` đổi `bloomLevel`, viết lại nội dung/đáp án khớp mức mới trừ khi user chỉ đòi đổi nhãn."
        ),
        "schema": _obj(
            {
                "reviewAction": _s(
                    "Thao tác duyệt/ngân hàng",
                    enum=[
                        "approve", "reject", "approve_all", "select_question", "proceed_to_bank",
                        "patch_question", "delete_exam", "create_question", "delete_question", "generate_variants",
                    ],
                ),
                "questionId": _s("ID câu hỏi"),
                "questionIndex": _i("Thứ tự 1-based"),
                "examId": _s("ID đề (delete_exam/generate_variants)"),
                "targetScreen": _s("Mặc định review", enum=["review", "bank"]),
                "title": _s("Tiêu đề đề"),
                "subject": _s("Môn học"),
                "codeCount": _i("Số mã đề trộn"),
                "autoExecute": _b("Áp dụng patch ngay"),
                "note": _s("Ghi chú/lý do"),
                "questionData": _obj(
                    {
                        "question": _s("Câu hỏi mới"),
                        "questionType": _s("Loại", enum=["SINGLE_CHOICE", "MULTIPLE_RESPONSE", "TRUE_FALSE_GROUP", "GROUP_PASSAGE", "SHORT_ANSWER", "MATCHING", "ESSAY"]),
                        "options": _arr(_s("PA"), desc="Phương án"),
                        "correctAnswerId": _s("A-D"),
                        "explanation": _s("Giải thích"),
                        "textbookName": _s("Sách/môn"),
                        "bloomLevel": _s("Mức Bloom", enum=["Nhận biết", "Thông hiểu", "Vận dụng", "Phân tích"]),
                        "points": Schema(type=T.NUMBER, description="Điểm"),
                        "shortAnswer": _s("ĐA ngắn"),
                        "sampleAnswer": _s("ĐA mẫu"),
                        "status": _s("TT", enum=["approved", "pending", "rejected"]),
                    },
                    desc="Câu mới (create_question)",
                ),
                "patch": _obj(
                    {
                        "question": _s("Câu dẫn"),
                        "options": _arr(
                            _obj({"id": _s("A-D"), "label": _s("A-D"), "text": _s("Text")}),
                            desc="[] nếu đổi khỏi MCQ",
                        ),
                        "correctAnswerId": _s("A-D"),
                        "correctAnswerIds": _arr(_s("A-D"), desc="Multi"),
                        "explanation": _s("Giải thích"),
                        "questionType": _s("ESSAY: options=[], WRITTEN, sampleAnswer+Rubric", enum=["SINGLE_CHOICE", "MULTIPLE_RESPONSE", "TRUE_FALSE_GROUP", "GROUP_PASSAGE", "SHORT_ANSWER", "MATCHING", "ESSAY"]),
                        "answerMode": _s("Mode", enum=["MCQ_OMR", "OMR_2025", "WRITTEN"]),
                        "bloomLevel": _s("Bloom", enum=["Nhận biết", "Thông hiểu", "Vận dụng", "Phân tích"]),
                        "points": Schema(type=T.NUMBER, description="Điểm"),
                        "sectionTitle": _s("Phần thi"),
                        "shortAnswer": _s("ĐA ngắn"),
                        "sampleAnswer": _s("ĐA mẫu"),
                        "answerLines": _i("Dòng kẻ"),
                        "essayRubric": _arr(_obj({"step": _s("Bước"), "score": Schema(type=T.NUMBER, description="Điểm")}), desc="Rubric"),
                        "statements": _arr(_obj({"label": _s("a-d"), "text": _s("Ý"), "isCorrect": _b("Đúng?"), "explanation": _s("GT")}), desc="4 ý Đ/S"),
                        "matchingPairs": _arr(_obj({"leftText": _s("Trái"), "rightText": _s("Phải")}), desc="Cặp nối"),
                        "imageCaption": _s("Chú thích"),
                        "imageWidthPct": _i("Rộng %"),
                        "imagePositionPct": _i("Căn %"),
                    },
                    desc="Dữ liệu sửa (patch_question)",
                ),
            },
            required=["reviewAction"],
        ),
    },
    "exam.export": {
        "name": "exam.export",
        "readOnly": False,
        "domains": ["review_bank_export"],
        "description": "Xuất đề thi (DOCX/PDF/QTI/bundle/print/zip) từ Bước 4 hoặc phiên hiện tại, kèm metadata/đáp án/OMR.",
        "schema": _obj(
            {
                "examId": _s("ID đề (từ exam.list)"),
                "examTitle": _s("Tiêu đề đề"),
                "universityName": _s("Tên trường"),
                "facultyName": _s("Tên khoa"),
                "subject": _s("Môn học"),
                "duration": _i("Phút"),
                "codeCount": _i("Số mã đề (mặc định 4)"),
                "exam_code": _s("Mã đề cụ thể"),
                "includeAnswerKey": _b("Kèm đáp án"),
                "includeExplanation": _b("Kèm lời giải"),
                "includeOmrSheet": _b("Kèm phiếu OMR"),
                "examStandard": _s("Chuẩn đề", enum=["UNIVERSITY_ABCD", "THPT_2025", "GENERAL_PAPER"]),
                "partScope": _s("Phạm vi phần", enum=["all", "separate_sheets", "omr", "written"]),
                "format": _s("Định dạng (`save`=lưu Kho Đề trả `examId`)", enum=["docx", "pdf", "qti", "bundle", "print", "zip", "save"]),
                "bankAction": _s("`save`=lưu Kho Đề", enum=["save"]),
                "useWorkspace": _b("Xuất bộ đang mở Bước 3/4"),
                "viaUi": _b("Bấm xuất qua UI Bước 4"),
            }
        ),
    },
    "qgroup.findContacts": {
        "name": "qgroup.findContacts",
        "readOnly": True,
        "domains": ["qgroup"],
        "description": "Tìm bạn bè, box cũ (`formerFriends`), nhóm Q-Group (`qg-*`). `lecturers` phải đúng email; `preview` đúng mã. Không dùng `sgrp-*` (`studyGroup.list`). Chỉ tìm -> chỉ gọi `qgroup.findContacts`, cấm `qgroup.friend`.",
        "schema": _obj(
            {
                "query": _s("Tên/email/từ khóa Q-Group"),
                "keyword": _s("Alias query"),
                "kind": _s("all ưu tiên khi tìm; preview xem mã mời", enum=["all", "friends", "channels", "requests", "lecturers", "preview"]),
                "code_or_id": _s("Mã mời/ID nhóm (preview)"),
                "limit": _i("Tối đa"),
            }
        ),
    },
    "qgroup.sendMessage": {
        "name": "qgroup.sendMessage",
        "readOnly": False,
        "domains": ["qgroup"],
        "description": (
            "Gửi tin/file vào 1-1, nhóm Q-Group (`qg-*`, `dm-*`) hoặc broadcast. KHÔNG giả lập gọi/Huddle (dùng `ui.openView`: `qgroup-conversation-item` -> `qgroup-header-huddle-btn`). "
            "KHÔNG dùng cho lớp SV (`sgrp-*` -> `studyGroup.manage`). Nói chung 'nhóm X': tra `qgroup.findContacts` + `studyGroup.list` trước."
        ),
        "schema": _obj(
            {
                "targetId": _s("ID người/nhóm Q-Group"),
                "targetEmail": _s("Email 1-1"),
                "targetName": _s("Tên người/nhóm"),
                "message": _s("Nội dung tin"),
                "examId": _s("Chỉ truyền khi đính kèm file đề"),
                "examTitle": _s("Chỉ truyền khi đính kèm file đề"),
                "documentId": _s("ID giáo trình đính kèm"),
                "attachment": _ATTACHMENT_SCHEMA,
                "format": _s("File đề", enum=["docx", "pdf"]),
                "scope": _s("Mặc định single", enum=["single", "all", "all_friends", "all_groups"]),
            }
        ),
    },
    "qgroup.chatManage": {
        "name": "qgroup.chatManage",
        "readOnly": False,
        "domains": ["qgroup"],
        "description": (
            "Quản lý hội thoại/tin Q-Group (`qg-*`, `dm-*`): mute/pin/hide/clear/mark_read/thao tác tin. "
            "KHÔNG dùng cho lớp SV (`sgrp-*` -> `studyGroup.manage`). Nói chung 'nhóm X': tra `qgroup.findContacts` + `studyGroup.list` trước."
        ),
        "schema": _obj(
            {
                "action": _s(
                    "Thao tác hội thoại/tin",
                    enum=[
                        "mute", "pin", "clear_messages", "mark_read", "pin_message",
                        "recall_message", "delete_message", "edit_message", "react_message", "hide_chat",
                    ],
                ),
                "targetId": _s("ID bạn/nhóm Q-Group"),
                "targetName": _s("Tên bạn/nhóm"),
                "targetEmail": _s("Email 1-1"),
                "muted": _b("true=tắt TB (mute)"),
                "pinned": _b("true=ghim (pin/pin_message)"),
                "hidden": _b("true=ẩn (hide_chat)"),
                "messageId": _s("ID tin nhắn"),
                "content": _s("Nội dung mới (edit_message)"),
                "emoji": _s("Emoji (react_message)"),
            },
            required=["action"],
        ),
    },
    "qgroup.group": {
        "name": "qgroup.group",
        "readOnly": False,
        "domains": ["qgroup"],
        "description": (
            "Quản lý nhóm Q-Group (`qg-*`, `dm-*`): tạo/tham gia (đúng mã `joinCode`)/mời/thêm/duyệt/rời/giải tán/sửa/kick/nhượng quyền. "
            "Không dùng `sgrp-*` (`studyGroup.manage`). Chung 'nhóm X': tra `qgroup.findContacts`+`studyGroup.list`."
        ),
        "schema": _obj(
            {
                "action": _s(
                    "Thao tác nhóm Q-Group",
                    enum=[
                        "create", "join", "invite_member", "add_member", "leave", "disband", "update",
                        "respond_join", "kick_member", "transfer_owner", "respond_invitation",
                    ],
                ),
                "groupId": _s("ID `qg-*` (không `sgrp-*`)"),
                "groupName": _s("Tên nhóm"),
                "description": _s("Mô tả"),
                "department": _s("Khoa/bộ môn"),
                "joinPolicy": _s("Chính sách vào (update)", enum=["open", "approval_required", "invite_only"]),
                "type": _s("Loại nhóm", enum=["group", "study_channel"]),
                "joinCode": _s("Mã tham gia"),
                "targetEmail": _s("Email thành viên"),
                "targetEmails": _arr(_s("Email"), desc="Thêm/mời hàng loạt"),
                "targetName": _s("Tên thành viên/nhóm"),
                "requestId": _s("ID yêu cầu (respond_join)"),
                "invitationId": _s("ID lời mời (respond_invitation)"),
                "decision": _s("Quyết định", enum=["approve", "accept", "reject"]),
            },
            required=["action"],
        ),
    },
    "qgroup.friend": {
        "name": "qgroup.friend",
        "readOnly": False,
        "domains": ["qgroup"],
        "description": "Kết bạn Q-Group: `send_request` (đúng email nếu chưa chat; tên chỉ cho `formerFriends`), `respond_request`, `cancel_request`, `unfriend`. Chỉ tìm -> `qgroup.findContacts`.",
        "schema": _obj(
            {
                "action": _s("Thao tác bạn bè", enum=["send_request", "respond_request", "cancel_request", "unfriend"]),
                "targetId": _s("ID phòng/tài khoản"),
                "targetEmail": _s("Email GV"),
                "targetEmails": _arr(_s("Email"), desc="Gửi hàng loạt"),
                "targetName": _s("Tên GV"),
                "requestId": _s("ID lời mời"),
                "decision": _s("Cho respond_request", enum=["accept", "reject"]),
                "message": _s("Lời nhắn kèm"),
            },
            required=["action"],
        ),
    },
    "forum.listPosts": {
        "name": "forum.listPosts",
        "readOnly": True,
        "domains": ["forum"],
        "description": "Tìm/liệt kê bài Diễn đàn (kèm bình luận gần đây).",
        "schema": _obj(
            {
                "query": _s("Từ khóa"),
                "limit": _i("Mặc định 10"),
            }
        ),
    },
    "forum.managePost": {
        "name": "forum.managePost",
        "readOnly": False,
        "domains": ["forum"],
        "description": "Thao tác Diễn đàn. Xóa bình luận BẮT BUỘC `operation='delete_comment'` (bind `postId` + `content` hoặc `commentId`). Soạn nháp/khoan đăng -> `draftOnly=true`.",
        "schema": _obj(
            {
                "operation": _s(
                    "Thao tác diễn đàn",
                    enum=["create", "edit", "delete", "delete_comment", "edit_comment", "like", "comment", "share", "bookmark"],
                ),
                "postId": _s("ID bài viết"),
                "commentId": _s("ID bình luận"),
                "title": _s("Tiêu đề"),
                "content": _s("Nội dung bài/bình luận"),
                "draftOnly": _b("true=chỉ soạn nháp, khoan đăng"),
                "mode": _s("Chế độ edit", enum=["append", "replace"]),
                "targetId": _s("ID đích share"),
                "targetName": _s("Tên đích share"),
                "documentId": _s("ID giáo trình đính kèm"),
                "attachment": _ATTACHMENT_SCHEMA,
            },
            required=["operation"],
        ),
    },
    "studyGroup.list": {
        "name": "studyGroup.list",
        "readOnly": True,
        "domains": ["study_groups"],
        "description": "Tra lớp SV (`sgrp-*`); `public`/`preview` cần đúng `joinCode`. Không dùng `qg-*` (`qgroup.findContacts`). Chung 'nhóm X': gọi cả 2.",
        "schema": _obj(
            {
                "scope": _s(
                    "Phạm vi tra cứu",
                    enum=["lecturer", "my", "public", "preview", "members", "announcements", "assignments", "alerts", "analytics", "messages", "live_monitor", "attempt_review"],
                ),
                "groupId": _s("ID `sgrp-*`"),
                "groupName": _s("Tên lớp"),
                "joinCode": _s("Mã mời (preview)"),
                "assignmentId": _s("ID bài giao"),
                "attemptId": _s("ID bài làm"),
                "search": _s("Từ khóa lớp/môn"),
                "archived": _b("true=đã lưu trữ"),
                "sort": _s("Sắp xếp", enum=["pinned_updated", "updated", "name"]),
                "limit": _i("Tối đa"),
            },
            required=["scope"],
        ),
    },
    "studyGroup.manage": {
        "name": "studyGroup.manage",
        "readOnly": False,
        "domains": ["study_groups"],
        "description": (
            "Quản lý lớp học tập SV (`sgrp-*`): CRUD/lưu trữ/ghim, duyệt SV, `invite_lecturer` (chỉ GV, KHÔNG SV), thông báo/chat/bài giao/giám sát/chấm thi; hỗ trợ `scope='all_groups'`. "
            "KHÔNG dùng cho Q-Group (`qg-*` -> `qgroup.sendMessage`, `qgroup.chatManage`, `qgroup.group`). Nói chung 'nhóm X': tra `studyGroup.list` + `qgroup.findContacts` trước."
        ),
        "schema": _obj(
            {
                "action": _s(
                    "Thao tác",
                    enum=[
                        "create_group", "update_group", "delete_group", "join_group", "join_as_lecturer", "leave_group",
                        "invite_lecturer", "member_action", "approve_all", "post_announcement", "assign_exam",
                        "toggle_close_assignment", "delete_assignment", "send_message", "archive", "unarchive",
                        "pin", "unpin", "regenerate_code", "lock_attempt", "grade_manual", "pin_message",
                        "delete_message", "edit_message", "react_message",
                    ],
                ),
                "groupId": _s("ID sgrp-*"),
                "scope": _s("Phạm vi", enum=["single", "all_groups"]),
                "groupName": _s("Tên lớp"),
                "assignmentId": _s("ID bài"),
                "attemptId": _s("ID lượt làm"),
                "memberId": _s("ID SV"),
                "studentEmail": _s("Email SV"),
                "studentName": _s("Tên SV"),
                "messageId": _s("ID tin"),
                "name": _s("Tên mới"),
                "subject": _s("Môn"),
                "semester": _s("Học kỳ"),
                "description": _s("Mô tả"),
                "joinCode": _s("Mã lớp"),
                "joinPolicy": _s("Chính sách", enum=["auto", "approval", "closed"]),
                "isPublic": _b("Công khai"),
                "isPinned": _b("Ghim"),
                "isArchived": _b("Lưu trữ"),
                "regenerateCode": _b("Đổi mã"),
                "lecturerEmail": _s("Email GV"),
                "lecturerName": _s("Tên GV"),
                "targetEmail": _s("Email alias"),
                "memberAction": _s("Duyệt SV", enum=["approve", "reject", "remove"]),
                "toggleAction": _s("Đóng/mở", enum=["close", "reopen"]),
                "title": _s("Tiêu đề"),
                "content": _s("Nội dung"),
                "examId": _s("ID đề"),
                "examTitle": _s("Tên đề"),
                "openAt": _s("Mở ISO UTC"),
                "closeAt": _s("Đóng ISO UTC"),
                "durationMinutes": _i("Phút"),
                "maxAttempts": _i("Lượt (0=∞)"),
                "shuffleQuestions": _b("Trộn câu"),
                "shuffleOptions": _b("Trộn ĐA"),
                "resultPolicy": _s("Công bố", enum=["after_submit", "after_close", "score_only", "hidden"]),
                "essayGradingMode": _s("Chấm TL", enum=["ai", "manual"]),
                "allowAiHint": _b("AI gợi ý"),
                "mode": _s("Kiểu", enum=["practice", "exam", "mock_exam"]),
                "questionId": _s("ID câu"),
                "score": Schema(type=T.NUMBER, description="Điểm"),
                "comment": _s("Nhận xét"),
                "gradeItems": _arr(
                    _obj(
                        {
                            "questionId": _s("ID câu"),
                            "score": Schema(type=T.NUMBER, description="Điểm"),
                            "maxScore": Schema(type=T.NUMBER, description="Max"),
                            "comment": _s("Nhận xét"),
                        },
                        required=["questionId", "score"],
                    ),
                    desc="Chấm nhiều câu",
                ),
                "emoji": _s("Emoji"),
                "pinned": _b("Ghim tin"),
                "reason": _s("Lý do"),
            },
            required=["action"],
        ),
    },
    "billing.read": {
        "name": "billing.read",
        "readOnly": True,
        "domains": ["billing_support", "general"],
        "description": "Chỉ đọc hồ sơ, tùy chọn, bảng giá, gói cước, đơn hàng, quota, phiếu hỗ trợ, FAQ. Hỏi/tra đơn -> dùng `billing.read` hoặc `payment.manage(action='auto_detect')`, KHÔNG `create_order`.",
        "schema": _obj(
            {
                "action": _s(
                    "Mục cần đọc",
                    enum=["get_profile", "list_prefs", "list_plans", "my_subscription", "order_history", "order_status", "quota", "list_tickets", "ticket_detail", "support_unread", "faq"],
                ),
                "plan_code": _s("Mã gói"),
                "order_id": _s("Mã đơn"),
                "ticket_id": _s("ID ticket"),
                "category_id": _s("ID danh mục FAQ"),
                "article_slug": _s("Slug/ID FAQ"),
                "query": _s("Từ khóa FAQ"),
                "status": _s("Lọc trạng thái"),
                "limit": _i("Tối đa"),
            },
            required=["action"],
        ),
    },
    "support.prepareTicket": {
        "name": "support.prepareTicket",
        "readOnly": False,
        "domains": ["billing_support"],
        "description": "Phiếu hỗ trợ (soạn thẻ, phản hồi, đổi trạng thái, CSAT, vote FAQ, gợi ý).",
        "schema": _obj(
            {
                "mode": _s(
                    "Chế độ xử lý",
                    enum=["prepare", "reply", "update_status", "feedback", "faq_vote", "auto_suggest"],
                ),
                "title": _s("Tiêu đề"),
                "description": _s("Mô tả lỗi (>=15 ký tự)"),
                "category": _s("Loại phiếu", enum=["technical", "billing", "account", "feature", "academic"]),
                "priority": _s("Ưu tiên", enum=["low", "normal", "high", "urgent"]),
                "autoSubmit": _b("true chỉ khi đòi gửi ngay"),
                "ticket_id": _s("ID/mã phiếu"),
                "message": _s("Nội dung phản hồi"),
                "status": _s("Trạng thái mới", enum=["OPEN", "IN_PROGRESS", "WAITING_USER", "RESOLVED", "CLOSED", "CANCELLED"]),
                "rating": _i("Sao CSAT 1-5"),
                "comment": _s("Nhận xét CSAT/ghi chú"),
                "article_id": _s("ID bài FAQ"),
                "helpful": _b("Hữu ích?"),
            }
        ),
    },
    "account.manage": {
        "name": "account.manage",
        "readOnly": False,
        "domains": ["billing_support", "general"],
        "description": (
            "Sửa hồ sơ, tùy chọn, hạt nền, `open_change_password`, `revoke_sessions` (thiết bị khác). "
            "Đăng xuất hiện tại -> `ui.openView(click, sidebar-logout-btn)`. "
            "Đọc -> `billing.read`."
        ),
        "schema": _obj(
            {
                "action": _s(
                    "revoke_sessions: thiết bị khác; open_change_password: mở đổi MK",
                    enum=["update_profile", "set_prefs", "toggle_particles", "revoke_sessions", "open_change_password"],
                ),
                "full_name": _s("Họ tên"),
                "email": _s("Email"),
                "academic_title": _s("Học vị"),
                "academic_position": _s("Chức vụ"),
                "staff_id": _s("Mã GV"),
                "university": _s("Trường"),
                "faculty": _s("Khoa"),
                "department": _s("Bộ môn"),
                "office_room": _s("Phòng"),
                "phone_number": _s("SĐT"),
                "bio": _s("Giới thiệu"),
                "primary_subjects": _arr(_s("Môn"), desc="Môn chính"),
                "research_interests": _arr(_s("Hướng NC"), desc="Nghiên cứu"),
                "avatar_url": _s("URL ảnh thật (cấm '$IMAGE_0$')"),
                "enabled": _b("Bật/tắt hạt nền"),
                "preferences": _obj(
                    {
                        "showParticles": _b("Hạt nền"),
                        "theme": _s("Theme"),
                        "activeThemeId": _s("ID theme"),
                        "language": _s("Ngôn ngữ", enum=["vi", "en"]),
                        "notificationsEnabled": _b("Thông báo"),
                    },
                    desc="Tùy chọn (set_prefs)",
                ),
                "refresh_token": _s("Refresh token giữ lại"),
            },
            required=["action"],
        ),
    },
    "payment.manage": {
        "name": "payment.manage",
        "readOnly": False,
        "domains": ["billing_support"],
        "description": "Voucher, tạo đơn VietQR (`create_order`), đối soát (`auto_detect`). CHỈ `create_order` khi user đòi mua/nâng cấp; hỏi/tra đơn -> `billing.read` hoặc `auto_detect`.",
        "schema": _obj(
            {
                "action": _s("Thao tác thanh toán", enum=["validate_voucher", "create_order", "auto_detect"]),
                "plan_id": _s("ID gói"),
                "plan_code": _s("PRO_MONTH/PRO_YEAR/ENTERPRISE"),
                "order_id": _s("Mã đơn (auto_detect)"),
                "code": _s("Mã voucher (validate)"),
                "voucher_code": _s("Mã voucher (order)"),
                "payment_method": _s("Mặc định VIETQR", enum=["VIETQR"]),
            },
            required=["action"],
        ),
    },
    "ui.openView": {
        "name": "ui.openView",
        "readOnly": False,
        "domains": list(DOMAINS),
        "description": (
            "Điều hướng/thao tác UI thuần FE theo `UI_CANDIDATES`. "
            "Huddle: `select_item(qgroup-conversation-item)` -> `click(qgroup-header-huddle-btn)`. "
            "Đăng xuất máy này: `click(sidebar-logout-btn)`. Chỉ click nút màn khác sau khi `navigate`."
        ),
        "schema": _obj(
            {
                "actionType": _s(
                    "Loại thao tác UI",
                    enum=["navigate", "click", "type", "set_value", "select_item", "open_profile", "open_pricing", "open_billing", "open_support_tab", "wait_for"],
                ),
                "targetScreen": _s(
                    "Đích navigate/wait_for",
                    enum=["dashboard", "upload", "generate", "review", "bank", "qgroup", "forum", "study_groups", "support", "admin_portal", "student_portal"],
                ),
                "targetName": _s("ID từ UI_CANDIDATES"),
                "itemId": _s("ID/email/tên động (select_item)"),
                "kind": _s("qgroup|group|doc|exam|post|question"),
                "text": _s("Chuỗi nhập (type)"),
                "value": _s("Giá trị (set_value)"),
                "checked": _b("Checkbox (set_value)"),
                "mode": _s("Mặc định replace", enum=["replace", "append"]),
                "intentSummary": _s("Mô tả ngắn"),
                "selector": _s("CSS selector (wait_for)"),
                "timeoutMs": _i("Chờ ms"),
                "tab": _s("Tab con (my/library/qgroup; profile/security/academic; faq/my_tickets/create_ticket)"),
            },
            required=["actionType"],
        ),
    },
    "web.search": {
        "name": "web.search",
        "readOnly": True,
        "domains": ["general"],
        "description": "Tra cứu web ngoài hệ thống.",
        "schema": _obj(
            {
                "query": _s("Từ khóa"),
                "max_results": _i("Mặc định 5"),
            },
            required=["query"],
        ),
    },
}


ALWAYS_CORE_TOOLS: Set[str] = {
    "ui.openView",
    "doc.list",
    "exam.list",
    "qgroup.findContacts",
    "forum.listPosts",
    "studyGroup.list",
    "billing.read",
    "web.search",
}

_PLANNER_DOMAIN_TOOL_MAP: Dict[str, Set[str]] = {
    "docs_generate": {"doc.list", "doc.readPages", "doc.searchRag", "doc.manage", "exam.generate", "exam.export"},
    "review_bank_export": {"doc.list", "exam.list", "exam.reviewAction", "exam.export"},
    "qgroup": {"qgroup.findContacts", "qgroup.sendMessage", "qgroup.chatManage", "qgroup.group", "qgroup.friend", "studyGroup.list", "studyGroup.manage", "exam.list"},
    "forum": {"forum.listPosts", "forum.managePost"},
    "study_groups": {"studyGroup.list", "studyGroup.manage", "qgroup.findContacts", "qgroup.sendMessage", "exam.list"},
    "billing_support": {"billing.read", "support.prepareTicket", "account.manage", "payment.manage", "doc.searchRag"},
    "general": {"doc.searchRag", "doc.list", "billing.read", "account.manage", "web.search", "ui.openView"},
    # 5->7 compatibility aliases & screen shortcuts
    "qgroup_forum": {"qgroup.findContacts", "qgroup.sendMessage", "qgroup.chatManage", "qgroup.group", "qgroup.friend", "forum.listPosts", "forum.managePost"},
    "general_admin": {"doc.searchRag", "doc.list", "billing.read", "account.manage", "web.search", "ui.openView"},
    "student_groups": {"studyGroup.list", "studyGroup.manage", "qgroup.findContacts", "qgroup.sendMessage", "exam.list"},
    "exam": {"exam.list", "exam.generate", "exam.reviewAction", "exam.export"},
    "bank": {"exam.list", "exam.reviewAction", "exam.export"},
    "review": {"exam.list", "exam.reviewAction", "exam.export"},
    "generate": {"doc.list", "doc.readPages", "doc.searchRag", "exam.generate"},
    "doc": {"doc.list", "doc.readPages", "doc.searchRag", "doc.manage"},
    "upload": {"doc.list", "doc.readPages", "doc.searchRag", "doc.manage"},
    "textbook": {"doc.readPages", "doc.searchRag", "doc.manage"},
    "support": {"billing.read", "support.prepareTicket"},
    "account": {"billing.read", "account.manage"},
    "profile": {"billing.read", "account.manage"},
    "payment": {"billing.read", "payment.manage"},
    "pricing": {"billing.read", "payment.manage"},
    "billing": {"billing.read", "payment.manage", "support.prepareTicket"},
}

_SCREEN_TO_PLANNER_DOMAIN: Dict[str, str] = {
    "upload": "upload",
    "generate": "generate",
    "review": "review",
    "bank": "bank",
    "qgroup": "qgroup",
    "forum": "forum",
    "study_groups": "study_groups",
    "student_groups": "study_groups",
    "support": "support",
    "pricing": "pricing",
    "profile": "profile",
    "dashboard": "general",
    "admin": "general",
    "analytics": "general",
}


def _expand_compat_domains(domains: Optional[Iterable[str]]) -> List[str]:
    out: List[str] = []
    for raw in domains or ():
        d = str(raw).strip().lower()
        if not d:
            continue
        for mapped in _DOMAIN_COMPAT_MAP.get(d, (d,)):
            if mapped not in out:
                out.append(mapped)
    return out


_LECTURER_ONLY_TOOLS: Set[str] = {
    "doc.manage",
    "exam.generate",
    "exam.reviewAction",
    "exam.export",
    "exam.list",
    "forum.listPosts",
    "forum.managePost",
}


def _apply_role_tool_filter(tools_map: Dict[str, Dict[str, Any]], user_role: Optional[str]) -> Dict[str, Dict[str, Any]]:
    if (user_role or "").strip().lower() == "student":
        return {k: v for k, v in tools_map.items() if k not in _LECTURER_ONLY_TOOLS}
    return tools_map


def select_planner_tools(
    domains: Optional[Iterable[str]] = None,
    current_screen: Optional[str] = None,
    message: str = "",
    route_mode: Optional[str] = None,
    predicted_tools: Optional[Iterable[str]] = None,
    user_role: Optional[str] = None,
    route_info: Optional[Dict[str, Any]] = None,
    has_attachments: bool = False,
) -> Dict[str, Dict[str, Any]]:
    """
    Chọn tập con `V3_TOOLS` cho Phase 1 Planner theo 7 miền + màn hình + Thang mở khóa 4 tầng ONNX.
    Tương thích ngược 100% khi caller không truyền `route_info` hoặc xác suất.
    """
    if isinstance(route_info, dict) and (
        route_info.get("domain_probs")
        or route_info.get("domainProbs")
        or route_info.get("mode_probs")
        or route_info.get("modeProbs")
        or route_info.get("tool_probs")
        or route_info.get("toolProbs")
        or str(route_info.get("route_mode") or "").strip().lower() == "fallback_all"
    ):
        try:
            from .router_escalation import resolve_router_escalation_tier
        except ImportError:
            from src.quanta_v3.router_escalation import resolve_router_escalation_tier
        picked, tier, _diag = resolve_router_escalation_tier(
            route_info,
            current_screen=current_screen,
            message=message,
            user_role=user_role,
            has_attachments=has_attachments,
            v3_tools=V3_TOOLS,
            domain_tool_map=_PLANNER_DOMAIN_TOOL_MAP,
            screen_to_domain=_SCREEN_TO_PLANNER_DOMAIN,
            write_tool_names=WRITE_TOOL_NAMES,
            normalize_tool_fn=_normalize_legacy_name,
            role_filter_fn=_apply_role_tool_filter,
            predicted_tools=predicted_tools,
        )
        route_info["escalationTier"] = tier
        route_info["selectedToolCount"] = len(picked)
        return picked

    if route_mode == "fallback_all":
        return _apply_role_tool_filter(dict(V3_TOOLS), user_role)

    msg = (message or "").strip()
    if "[QUANTA_INCIDENT_RECOVERY]" in msg:
        return _apply_role_tool_filter(dict(V3_TOOLS), user_role)

    dom_list = _expand_compat_domains(domains)
    if not dom_list or len(dom_list) >= 4:
        return _apply_role_tool_filter(dict(V3_TOOLS), user_role)
    if any(d not in _PLANNER_DOMAIN_TOOL_MAP for d in dom_list):
        return _apply_role_tool_filter(dict(V3_TOOLS), user_role)

    screen_key = str(current_screen or "").strip().lower()
    valid_pred_tools = {
        norm_t
        for raw_t in (predicted_tools or [])
        if (norm_t := _normalize_legacy_name(str(raw_t).strip())) in V3_TOOLS
    }
    if route_mode == "onnx_router_int8" and valid_pred_tools:
        selected: Set[str] = {"ui.openView", "doc.searchRag"}
        selected.update(valid_pred_tools)
        for d in dom_list:
            selected.update(_PLANNER_DOMAIN_TOOL_MAP[d])
        if screen_key:
            inferred = _SCREEN_TO_PLANNER_DOMAIN.get(screen_key)
            if not inferred and screen_key in _PLANNER_DOMAIN_TOOL_MAP:
                inferred = screen_key
            if inferred and inferred != "general":
                selected.update(_PLANNER_DOMAIN_TOOL_MAP.get(inferred, set()))
        return _apply_role_tool_filter({name: V3_TOOLS[name] for name in V3_TOOLS if name in selected}, user_role)

    selected = set(ALWAYS_CORE_TOOLS)
    for d in dom_list:
        selected.update(_PLANNER_DOMAIN_TOOL_MAP[d])

    if screen_key:
        inferred_dom = _SCREEN_TO_PLANNER_DOMAIN.get(screen_key)
        if not inferred_dom and screen_key in _PLANNER_DOMAIN_TOOL_MAP:
            inferred_dom = screen_key
        if inferred_dom:
            selected.update(_PLANNER_DOMAIN_TOOL_MAP.get(inferred_dom, set()))

    return _apply_role_tool_filter({name: V3_TOOLS[name] for name in V3_TOOLS if name in selected}, user_role)


READONLY_ACTION_ALLOWLIST: Dict[str, Set[str]] = {}


def filter_v3_tool_names(
    domains: Optional[Iterable[str]] = None,
    read_only: bool = False,
    allowed_tools: Optional[Iterable[str]] = None,
    include_readonly_actions: bool = False,
    predicted_tools: Optional[Iterable[str]] = None,
) -> List[str]:
    """Lọc danh sách tên tool v3 theo 7 miền (tương thích 5->7) hoặc chế độ chỉ đọc thuần túy."""
    if allowed_tools is not None:
        allow_set = {_normalize_legacy_name(str(t)) for t in allowed_tools}
        names = [n for n in V3_TOOLS if n in allow_set]
    elif domains is not None:
        dom_set = set(_expand_compat_domains(domains))
        picked: Set[str] = set()
        for dom in dom_set:
            picked.update(V3_DOMAIN_TOOLS.get(dom, set()))
        if predicted_tools:
            picked.update(nt for t in predicted_tools if (nt := _normalize_legacy_name(str(t))) in V3_TOOLS)
        names = [n for n in V3_TOOLS if n in picked] if picked else list(V3_TOOLS.keys())
    else:
        names = list(V3_TOOLS.keys())

    if read_only:
        allowed_ro = set(READ_TOOL_NAMES)
        if include_readonly_actions and READONLY_ACTION_ALLOWLIST:
            allowed_ro.update(READONLY_ACTION_ALLOWLIST.keys())
        names = [n for n in names if n in allowed_ro]
    return names


def extract_ui_visibility_and_disabled(source: Dict[str, Any]) -> tuple[List[str], Dict[str, str]]:
    """Trích `visibleTestIds` và map `disabledTestIds -> reason` từ snapshot hoặc uiSnapshot."""
    if not isinstance(source, dict):
        return [], {}
    ui_snap = source.get("uiSnapshot") if isinstance(source.get("uiSnapshot"), dict) else {}
    snap_glob = ui_snap.get("global") if isinstance(ui_snap.get("global"), dict) else {}
    raw_vis = source.get("visibleTestIds") or ui_snap.get("visibleTestIds") or snap_glob.get("visibleTestIds") or []
    visible: List[str] = []
    if isinstance(raw_vis, list):
        for item in raw_vis:
            tid = str(item or "").strip()
            if tid and tid not in visible:
                visible.append(tid)

    raw_dis = source.get("disabledTestIds") or ui_snap.get("disabledTestIds") or snap_glob.get("disabledTestIds")
    disabled_map: Dict[str, str] = {}
    if isinstance(raw_dis, dict):
        for k, v in raw_dis.items():
            tid = str(k or "").strip()
            if tid:
                disabled_map[tid] = str(v or "").strip()
    elif isinstance(raw_dis, list):
        for item in raw_dis:
            if isinstance(item, dict):
                tid = str(item.get("id") or item.get("testId") or "").strip()
                if tid:
                    disabled_map[tid] = str(item.get("reason") or "").strip()
            elif (tid := str(item or "").strip()):
                disabled_map[tid] = ""
    return visible, disabled_map


def build_planner_tool_rules(
    selected_names: Set[str],
    openapi_tools: List[Dict[str, Any]],
    user_message: str,
) -> List[str]:
    """Sinh danh sách quy tắc Phase 1 Planner đồng bộ 23 tools / 7 domains."""
    rules_lines = [
        "- Ưu tiên Atomic Tool cho đọc/ghi; `ui.openView` + `UI_CANDIDATES` chỉ cho điều hướng/UI thuần (cấm bấm `[DISABLED]`, cấm `web.search` thay nút UI).",
        "- Thiếu nội dung ghi -> trả `{\"mode\":\"clarify\",\"question\":\"...\"}`, cấm tự bịa.",
        "- Lệnh nối tiếp ngắn ('đăng đi','gửi đi'): lấy ngữ cảnh `t-1` nếu duy nhất; nếu xung đột giữa `t-1` khớp `currentScreen` với tác vụ khác miền `t-2` -> BẮT BUỘC `mode:\"clarify\"` kèm 2 lựa chọn.",
        "- Ngày/âm lịch/Tết: lấy từ `timeContext` (GMT+7); gọi `web.search` tin hôm nay kèm ngày từ `timeContext`.",
    ]
    if "qgroup.chatManage" in selected_names:
        rules_lines.append("- `qgroup.chatManage`: BẮT BUỘC `action` + `targetId` (và `muted: true|false` khi `mute`, `pinned: true|false` khi `pin`); nếu thiếu `targetId`, lookup bằng `qgroup.findContacts` + `$s1.items[0].id`.")
    if "qgroup.friend" in selected_names:
        rules_lines.append("- Nếu người dùng chỉ yêu cầu tìm/tra cứu giảng viên (không yêu cầu kết bạn/gửi lời mời/đồng ý/hủy kết bạn): CHỈ gọi `qgroup.findContacts` và trả lời kết quả, TUYỆT ĐỐI CẤM gọi `qgroup.friend`. Thu hồi/hủy lời mời kết bạn -> `qgroup.friend(action=\"cancel_request\")` (nếu `qgroup.findContacts(kind=\"requests\")` không thấy lời mời kết bạn đang chờ thì báo rõ cho Thầy/Cô hoặc hỏi rõ, KHÔNG gọi nhầm `studyGroup.manage`).")
    if "qgroup.group" in selected_names or "studyGroup.manage" in selected_names:
        rules_lines.append(
            "- Phân biệt rõ **Nhóm chuyên môn Q-Group (`qgroup.group`, tiền tố `qg-`)** với **Lớp học tập sinh viên (`studyGroup.manage`, tiền tố `sgrp-`)**: KHÔNG dùng lẫn ID/tool giữa hai loại. "
            "Khi người dùng muốn gửi thông báo/tin nhắn \"vào nhóm\" mà chưa nêu rõ tên nhóm hoặc loại nhóm, gọi công cụ đọc trước (tra cứu CẢ `qgroup.findContacts` và `studyGroup.list`); CHỈ sau khi nhận kết quả đọc mà có >= 2 nhóm ứng viên chưa phân định được mới gọi `__planner_clarify__` / `mode:\"clarify\"` kèm danh sách lựa chọn từ dữ liệu thật vừa đọc (CẤM gọi gộp `__planner_clarify__` khi chưa đọc xong và CẤM tự chọn ID đầu tiên như `sg-1`). "
            "Trong `studyGroup.manage`, `invite_lecturer` CHỈ dành cho đồng giảng viên (CẤM dùng để thêm sinh viên); nếu user đòi thêm trực tiếp sinh viên chưa có trong danh sách chờ vào lớp -> trả `mode:\"clarify\"` hoặc hướng dẫn gửi mã tham gia `joinCode` để SV tự tham gia rồi mới duyệt qua `member_action`. "
            "Nếu user nói chung chung \"tạo 1 nhóm mới\" mà chưa rõ nhóm Q-Group hay lớp học tập SV -> trả `mode:\"clarify\"` với 2 lựa chọn."
        )
    if "billing.read" in selected_names:
        rules_lines.append("- Đọc hồ sơ/tùy chọn, bảng giá, gói cước, token quota, lịch sử đơn hoặc phiếu hỗ trợ -> dùng `billing.read` (`get_profile|list_prefs|list_plans|my_subscription|order_history|quota|list_tickets|ticket_detail`).")
    if "account.manage" in selected_names:
        rules_lines.append(
            "- Cập nhật hồ sơ (`update_profile` — nếu có ảnh đính kèm để đổi avatar thì để hệ thống tự gắn URL thật, CẤM tự bịa `$IMAGE_0$`), lưu tùy chọn (`set_prefs`), bật/tắt hiệu ứng hạt (`toggle_particles` với `enabled: true|false` tường minh), "
            "hoặc thu hồi CHỈ CÁC THIẾT BỊ KHÁC (`revoke_sessions`). Nếu người dùng yêu cầu **đăng xuất tài khoản / phiên hiện tại** trên trình duyệt này -> dùng `ui.openView(actionType:\"click\", targetName:\"sidebar-logout-btn\")`, TUYỆT ĐỐI KHÔNG gọi `account.manage(action:\"revoke_sessions\")`; nếu mơ hồ giữa máy này vs các máy khác -> `mode:\"clarify\"`. Chỉ mở giao diện Hồ sơ -> `ui.openView(actionType:\"open_profile\")`."
        )
    if "payment.manage" in selected_names:
        rules_lines.append("- Kiểm tra voucher/tạo đơn nâng cấp VietQR: `payment.manage` (`validate_voucher|create_order`), khi `create_order` truyền rõ `plan_code` (`PRO_MONTH|PRO_YEAR|ENTERPRISE`) hoặc `plan_id`.")
    if "support.prepareTicket" in selected_names:
        rules_lines.append("- `support.prepareTicket`: `autoSubmit: false`; CHỈ gọi khi user yêu cầu tạo/gửi phiếu hỗ trợ/báo lỗi HOẶC sau khi đã kiểm tra công cụ/API xác nhận chắc chắn có lỗi hệ thống thật (4xx/5xx/hỏng tài nguyên).")
    if "ui.openView" in selected_names:
        rules_lines.append("- Nếu user nghi ngờ hệ thống lỗi (\"hình như lỗi\", \"không mở được\"...): kiểm tra tài nguyên/API liên quan trước; CHỈ mở `open_support_tab` hoặc chuẩn bị ticket khi đã xác minh chắc chắn có lỗi thật và nêu đúng mã/nguyên nhân lỗi đã kiểm chứng.")
    if "doc.manage" in selected_names or "doc.readPages" in selected_names or "doc.searchRag" in selected_names:
        rules_lines.append("- Hỏi/tìm nội dung chi tiết bên trong sách -> `doc.searchRag(scope=\"textbook\")` (hoặc `react_readonly`), KHÔNG dùng `doc.readPages` đọc trang đầu; chỉ dùng `doc.readPages` khi hỏi mục lục/chương/số trang cụ thể; xem trước/sửa/chia sẻ/xóa giáo trình -> `doc.manage`; CẤM gọi `exam.generate`.")
    if "doc.list" in selected_names:
        rules_lines.append(
            "- Khi Thầy/Cô muốn xem/chọn sách khác từ thư viện (\"chọn sách khác\", \"sách khác nữa\", \"không muốn các giáo trình tiêu biểu\", \"liệt kê giáo trình\"): dùng `mode:\"react_readonly\"` gọi `doc.list(keyword=\"\", limit=25, offset=...)` để liệt kê NHIỀU tên giáo trình đa dạng (bỏ qua 5 cuốn đầu hoặc tăng `offset` nếu user nói \"khác nữa\"); CẤM trả `mode:\"clarify\"` chỉ lặp lại 4–5 lựa chọn đầu tiên."
        )
    if "exam.generate" in selected_names or "exam.export" in selected_names:
        rules_lines.append(
            "- Sinh đề `mode:\"plan\"`: Mọi yêu cầu tạo/sinh câu hỏi hoặc đề thi theo môn/chủ đề BẮT BUỘC dùng `mode:\"plan\"` (KHÔNG `react_readonly`, KHÔNG dừng chỉ với `doc.list`). CHỈ dùng `activeBookId` khi user không nêu môn/chủ đề khác `activeBookName`; nếu khác hoặc trống -> `doc.list(keyword=\"<chủ đề>\", include_shared=true, disambiguate=true)` (kèm `doc.searchRag` nếu tên file chưa rõ) -> `exam.generate(bookId=\"$s1.items[0].id\", bookName=\"$s1.items[0].name\", topicQuery=\"<chủ đề ngắn gọn>\", ...)`. Khi điền `topicQuery` chỉ giữ tên môn/nội dung thuần, KHÔNG gộp ngày giờ giao bài hay số lượng. Mặc định `mode:\"ui_workflow\"` (CHỈ `blueprint` khi user nói rõ chỉ xem ma trận). Chỉ sinh câu hỏi -> dừng Bước 3; CHỈ ghép `exam.export(viaUi:true, useWorkspace:true)` khi user yêu cầu rõ xuất/tải/lưu file (PDF/DOCX/QTI/bundle) hoặc \"4 bước\". Hỏi chẩn đoán (\"tại sao chỉ có X câu...\") -> `react_readonly`/`exam.list`, CẤM gọi `exam.generate`. Nếu câu gộp cả **sinh đề mới** và **giao bài có lịch cho sinh viên** (`studyGroup.manage`) mà thiếu tên Lớp học tập cụ thể (hoặc cần chờ sinh & lưu đề xong ở Bước 4 mới có `examId` để giao) -> trả `mode:\"clarify\"` hỏi rõ Lớp học tập và xác nhận sinh đề trước hay chọn đề có sẵn. Xuất đề ưu tiên `exam.export`/`exam.list`, CẤM tự bịa `examId`/`examTitle`."
        )
    if openapi_tools or "exam.export" in selected_names or "qgroup.group" in selected_names or "ui.openView" in selected_names:
        rules_lines.append(
            "- KHÔNG ép gọi OpenAPI lẻ khi yêu cầu không đúng tính năng thật: hệ thống chưa có thư mục \"Nhóm câu hỏi riêng\" trong Ngân hàng Đề, chỉ có **Lưu thành Đề thi**, **Nhóm chuyên môn Q-Group** (`qgroup.group`), hoặc **Lớp học tập sinh viên** (`studyGroup.manage`). Nếu user nhắn chung chung \"Tạo/Lưu nhóm câu hỏi riêng\", trả `mode:\"clarify\"`, CẤM tự gọi `exam.generate`."
        )
    if "[QUANTA_INCIDENT_RECOVERY]" in (user_message or ""):
        rules_lines.append(
            "- CHẨN ĐOÁN SỰ CỐ (`[QUANTA_INCIDENT_RECOVERY]`): Đọc kỹ `Lý do lỗi` / `Lý do trên DOM` và số liệu `SNAPSHOT` (`step3QuestionsCount`, `step4QuestionsCount`, `examsCount`). Khi chỉ cần tra dữ liệu giải thích nguyên nhân, chọn `mode:\"react_readonly\"` (hoặc gọi `exam.list`/`doc.list` KHÔNG bật `disambiguate:true`). CẤM quy kết nút bị khóa (`disabled`) là do gói FREE khi chưa có câu hỏi/đề thi hoặc DOM đã nêu rõ lý do khác, và không nhắc mã màn hình tiếng Anh."
        )
    return rules_lines


def route_v3_tools_for_query(
    message: str,
    current_screen: str = "dashboard",
    history: Optional[List[Dict[str, Any]]] = None,
    read_only: bool = False,
) -> Dict[str, Any]:
    """Kết hợp `copilot_router.route_intent` để chọn tập con tool v3 phù hợp nhất."""
    route_info = route_intent(message, current_screen=current_screen, history=history)
    domains = route_info.get("domains") or list(DOMAINS)
    if route_info.get("route_mode") == "fallback_all":
        tool_names = filter_v3_tool_names(domains=None, read_only=read_only)
    else:
        tool_names = filter_v3_tool_names(domains=domains, read_only=read_only)
    return {
        "routeInfo": route_info,
        "toolNames": tool_names,
    }


def get_v3_tool_declarations(
    allowed_tools: Optional[Iterable[str]] = None,
    domains: Optional[Iterable[str]] = None,
    read_only: bool = False,
    include_readonly_actions: bool = False,
    predicted_tools: Optional[Iterable[str]] = None,
) -> Optional[types.Tool]:
    """Chuyển đổi tập tool v3 thành `google.genai.types.Tool` cho Gemini Function Calling."""
    names = filter_v3_tool_names(
        domains=domains,
        read_only=read_only,
        allowed_tools=allowed_tools,
        include_readonly_actions=include_readonly_actions,
        predicted_tools=predicted_tools,
    )
    if not names:
        return None
    decls = [
        FuncDecl(
            name=spec["name"],
            description=spec["description"],
            parameters=spec["schema"],
        )
        for name in names
        for spec in [V3_TOOLS[name]]
    ]
    return types.Tool(function_declarations=decls)


get_v3_genai_tool = get_v3_tool_declarations


def _norm_result(
    ok: bool,
    *,
    item_id: Optional[str] = None,
    items: Optional[List[Any]] = None,
    url: Optional[str] = None,
    error: Optional[str] = None,
    action: Optional[Dict[str, Any]] = None,
    actions: Optional[List[Dict[str, Any]]] = None,
    rag_sources: Optional[List[Dict[str, Any]]] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "ok": bool(ok),
        "id": item_id or "",
        "items": items if isinstance(items, list) else [],
        "url": url or "",
        "error": error or "",
    }
    if action is not None:
        out["action"] = action
    if actions is not None:
        out["actions"] = actions
    if rag_sources:
        out["rag_sources"] = rag_sources
    if extra:
        out.update(extra)
    return out


def _normalize_legacy_name(name: str) -> str:
    clean = (name or "").strip()
    alias_map = {
        "doc_list": "doc.list",
        "doc_readPages": "doc.readPages",
        "doc_searchRag": "doc.searchRag",
        "doc_manage": "doc.manage",
        "exam_list": "exam.list",
        "exam_inspect": "exam.inspect",
        "exam_generate": "exam.generate",
        "exam_reviewAction": "exam.reviewAction",
        "exam_export": "exam.export",
        "qgroup_findContacts": "qgroup.findContacts",
        "qgroup_sendMessage": "qgroup.sendMessage",
        "qgroup_chatManage": "qgroup.chatManage",
        "qgroup.setMute": "qgroup.chatManage",
        "qgroup_setMute": "qgroup.chatManage",
        "qgroup.setPreference": "qgroup.chatManage",
        "qgroup_setPreference": "qgroup.chatManage",
        "qgroup.setPin": "qgroup.chatManage",
        "qgroup_setPin": "qgroup.chatManage",
        "qgroup_group": "qgroup.group",
        "qgroup_friend": "qgroup.friend",
        "forum_listPosts": "forum.listPosts",
        "forum_managePost": "forum.managePost",
        "studyGroup_list": "studyGroup.list",
        "studyGroup_manage": "studyGroup.manage",
        "billing_read": "billing.read",
        "support_prepareTicket": "support.prepareTicket",
        "account_manage": "account.manage",
        "payment_manage": "payment.manage",
        "ui_openView": "ui.openView",
        "web_search": "web.search",
    }
    return alias_map.get(clean, clean)


async def execute_v3_tool(
    name: str,
    raw_args: Optional[Dict[str, Any]],
    context: Optional[Dict[str, Any]],
    user_message: str,
    generator: Any = None,
) -> Dict[str, Any]:
    """
    Thực thi 1 Atomic Command v3 và chuẩn hóa đầu ra `{ok, id, items, url, error, ...}`.
    Ủy quyền trực tiếp tới `quanta_v3.executors` (độc lập 100% với `copilot_tool_executor.py`).
    """
    clean_in = (name or "").strip()
    tool_name = _normalize_legacy_name(clean_in)
    args = dict(raw_args or {})
    if clean_in in ("qgroup.setMute", "qgroup_setMute", "qgroup.setPreference", "qgroup_setPreference", "qgroup.setPin", "qgroup_setPin") and not (args.get("action") or args.get("operation") or args.get("op")):
        args["action"] = "pin" if ("pinned" in args or "pin" in clean_in.lower()) else "mute"
    ctx = dict(context or {})
    try:
        from .turn_truth_guard import check_call_intent_blocks_send_message
    except ImportError:
        from src.quanta_v3.turn_truth_guard import check_call_intent_blocks_send_message
    call_blk = check_call_intent_blocks_send_message(tool_name, args, user_message)
    if call_blk is not None:
        return call_blk
    return await execute_domain_tool(tool_name, args, ctx, user_message, generator=generator)
