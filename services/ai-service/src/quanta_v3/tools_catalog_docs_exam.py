# -*- coding: utf-8 -*-
"""Schema helpers and doc.*/exam.* atomic tool definitions."""
from __future__ import annotations
from typing import Any, Dict, List, Optional
from google.genai import types
try:
    from .error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
except (ImportError, ValueError):
    from src.quanta_v3.error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS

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


DOCS_EXAM_TOOLS: Dict[str, Dict[str, Any]] = {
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
                        "retry", "reprocess", "analyze_metadata", "set_default_version", "resolve_similar",
                        "report", "appeal", "approve_hod", "upload_from_chat",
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
                "applyScope": _s("Đời/Bản", enum=["lineage", "version"]),
                "is_shared": _b("Share?"),
                "recipientEmails": _arr(_s("Email"), desc="DS email"),
                "shareWith": _s("Email"),
                "message": _s("Nhắn"),
                "attachFile": _b("Đính?"),
                "versionId": _s("ID bản"),
                "deleteScope": _s("Xóa", enum=["version", "lineage"]),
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
            "Sinh đề Bước 2 (`ui_workflow`/`blueprint`). "
            "Chia Bloom: truyền đủ `know`,`understand`,`apply`,`analyze` (tổng=100), không chỉ ghi `pedagogicalPrompt`. "
            "Xem đề: `exam.list`/`ui.openView`."
        ),
        "schema": _obj(
            {
                "bookId": _s("ID giáo trình"),
                "bookName": _s("Tên giáo trình"),
                "topicQuery": _s("Môn/chủ đề thuần"),
                "chapterTitle": _s("Tên chương/phạm vi"),
                "questionCount": _i("Số câu"),
                "bloomRatio": _s("'40/30/20/10'"),
                "know": _i("%Biết"),
                "understand": _i("%Hiểu"),
                "apply": _i("%VD"),
                "analyze": _i("%PT"),
                "pedagogicalPrompt": _s("Ghi chú"),
                "mode": _s("ui_workflow", enum=["ui_workflow", "blueprint"]),
                "mcqCount": _i("MCQ"),
                "essayCount": _i("TL"),
                "trueFalseCount": _i("Đ/S"),
                "shortAnswerCount": _i("TLN"),
                "matchingCount": _i("Ghép"),
                "sections": _arr(
                    _obj(
                        {
                            "title": _s("Tên"),
                            "questionType": _s("Loại", enum=["SINGLE_CHOICE", "MULTIPLE_RESPONSE", "TRUE_FALSE_GROUP", "SHORT_ANSWER", "MATCHING", "ESSAY"]),
                            "answerMode": _s("Chế độ", enum=["MCQ_OMR", "OMR_2025", "WRITTEN"]),
                            "totalQuestions": _i("Số câu"),
                            "scorePerQuestion": Schema(type=T.NUMBER, description="Điểm"),
                            "instruction": _s("HD"),
                            "bloomDistribution": _obj({"know": Schema(type=T.INTEGER), "understand": Schema(type=T.INTEGER), "apply": Schema(type=T.INTEGER), "analyze": Schema(type=T.INTEGER)}),
                        },
                        required=["questionType", "totalQuestions"],
                    ),
                    desc="Đa phần",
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
            "Duyệt/sửa Bước 3-4 (xuất file: `exam.export`). "
            "`patch_question` đổi `bloomLevel`: viết lại nội dung khớp mức mới trừ khi user chỉ đòi đổi nhãn."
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
        "description": "Xuất đề thi (DOCX/PDF/OMR/QTI/bundle/print/zip).",
        "schema": _obj(
            {
                "examId": _s("ID đề"),
                "examTitle": _s("Tiêu đề"),
                "universityName": _s("Trường"),
                "facultyName": _s("Khoa"),
                "subject": _s("Môn"),
                "duration": _i("Phút"),
                "codeCount": _i("Số mã đề"),
                "exam_code": _s("Mã đề"),
                "includeAnswerKey": _b("Đáp án"),
                "includeExplanation": _b("Lời giải"),
                "includeOmrSheet": _b("Kèm OMR"),
                "omrMode": _s("Chế độ OMR", enum=["single_shared", "per_variant"]),
                "examStandard": _s("Chuẩn đề", enum=["UNIVERSITY_ABCD", "THPT_2025", "GENERAL_PAPER"]),
                "partScope": _s("Phần", enum=["all", "separate_sheets", "omr", "written"]),
                "format": _s("Định dạng (`omr`=phiếu tô, `save`=lưu)", enum=list(SUPPORTED_EXAM_EXPORT_FORMATS)),
                "bankAction": _s("`save`=lưu", enum=["save"]),
                "useWorkspace": _b("Bộ đang mở"),
                "viaUi": _b("Qua UI"),
            }
        ),
    },
}
