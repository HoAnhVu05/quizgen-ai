# -*- coding: utf-8 -*-
"""Đợt 6 — Dữ liệu câu hỏi mẫu đa định dạng cô lập (7 dạng câu hỏi chuẩn + SVG nội tuyến)."""

from __future__ import annotations

from typing import Any, Dict, List

from quanta_dot5b_seed import PREFIX

DOC_READY_ID = "doc-cap-pw-ready"

Q_MCQ_ID = "q-cap-pw-mcq"
Q_ESSAY_ID = "q-cap-pw-essay"
Q_TF_ID = "q-cap-pw-tf"
Q_SA_ID = "q-cap-pw-sa"
Q_MATCH_ID = "q-cap-pw-match"
Q_MULTI_ID = "q-cap-pw-multi"
Q_PASSAGE_ID = "q-cap-pw-pass"

# Tiny inline SVG data URI (0 external network dependency) for testing image zoom/size/pos/caption/remove controls
TINY_SVG_DATA_URI = (
    "data:image/svg+xml;base64,"
    "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxNjAiIGhlaWdodD0iOTAiPg"
    "o8cmVjdCB3aWR0aD0iMTYwIiBoZWlnaHQ9IjkwIiBmaWxsPSIjZTBmMmYxIi8+Cjx0ZXh0IHg9IjE0IiB5PSI1MCIg"
    "ZmlsbD0iIzAwODY4OSIgZm9udC1zaXplPSIxNCI+Q0FQIFBXIERpYWdyYW08L3RleHQ+Cjwvc3ZnPg=="
)


def get_seed_questions(doc_id: str = DOC_READY_ID, doc_name: str = f"{PREFIX}GiaoTrinh_Ready.pdf", tag: str = "pw") -> List[Dict[str, Any]]:
    t = str(tag or "pw").strip().lower()
    pfx = f"__CAP_{t.upper()}_"
    def _q(suffix: str) -> str:
        return f"q-cap-{t}-{suffix}"
    def _c(suffix: str) -> str:
        return f"chk-cap-{t}-{suffix}"
    return [
        {
            "id": _q("mcq"),
            "documentId": doc_id,
            "sourceChunkId": _c("1"),
            "textbookName": doc_name,
            "chapter": "Chương 1: Tổng quan",
            "bloomLevel": "Thông hiểu",
            "questionType": "SINGLE_CHOICE",
            "answerMode": "MCQ_OMR",
            "points": 0.5,
            "sectionTitle": "Phần I. Trắc nghiệm nhiều lựa chọn",
            "question": f"{pfx} Khi cung tăng và cầu không đổi thì giá cân bằng thay đổi thế nào?",
            "options": [
                {"id": "A", "label": "A", "text": "Giảm xuống"},
                {"id": "B", "label": "B", "text": "Tăng lên"},
                {"id": "C", "label": "C", "text": "Không thay đổi"},
                {"id": "D", "label": "D", "text": "Bằng không"},
            ],
            "correctAnswerId": "A",
            "explanation": "Đường cung dịch phải làm giảm giá cân bằng và tăng sản lượng.",
            "confidenceScore": 96,
            "status": "approved",
            "hasFormula": False,
            "imageUrl": TINY_SVG_DATA_URI,
            "imageCaption": "Sơ đồ cung cầu kiểm thử Đợt 6",
        },
        {
            "id": _q("essay"),
            "documentId": doc_id,
            "sourceChunkId": _c("2"),
            "textbookName": doc_name,
            "chapter": "Chương 2: Ứng dụng",
            "bloomLevel": "Vận dụng",
            "questionType": "ESSAY",
            "answerMode": "WRITTEN",
            "points": 3.0,
            "sectionTitle": "Phần II. Tự luận",
            "question": f"{pfx} Phân tích ba yếu tố chính làm dịch chuyển đường cầu thị trường.",
            "options": [],
            "correctAnswerId": "",
            "sampleAnswer": "Gồm thu nhập người tiêu dùng, giá hàng hóa liên quan và thị hiếu.",
            "essayRubric": [
                {"step": "Nêu đúng 3 yếu tố", "score": 1.5},
                {"step": "Phân tích ví dụ minh họa", "score": 1.5},
            ],
            "answerLines": 8,
            "explanation": "Câu hỏi tự luận đánh giá khả năng vận dụng lý thuyết.",
            "confidenceScore": 94,
            "status": "pending",
            "hasFormula": False,
        },
        {
            "id": _q("tf"),
            "documentId": doc_id,
            "sourceChunkId": _c("1"),
            "textbookName": doc_name,
            "chapter": "Chương 1: Tổng quan",
            "bloomLevel": "Nhận biết",
            "questionType": "TRUE_FALSE_GROUP",
            "answerMode": "OMR_2025",
            "points": 1.0,
            "sectionTitle": "Phần III. Đúng / Sai",
            "question": f"{pfx} Xét tính đúng sai của các mệnh đề sau về độ co giãn của cầu:",
            "options": [],
            "correctAnswerId": "",
            "statements": [
                {"id": "st-1", "label": "a", "text": "Cầu hoàn toàn không co giãn có |Ed| = 0.", "isCorrect": True, "explanation": "Đúng theo định nghĩa."},
                {"id": "st-2", "label": "b", "text": "Hàng thiết yếu thường co giãn mạnh.", "isCorrect": False, "explanation": "Sai, thường kém co giãn."},
            ],
            "explanation": "Phân biệt rõ cầu co giãn và không co giãn.",
            "confidenceScore": 93,
            "status": "approved",
            "hasFormula": True,
        },
        {
            "id": _q("sa"),
            "documentId": doc_id,
            "sourceChunkId": _c("2"),
            "textbookName": doc_name,
            "chapter": "Chương 2: Ứng dụng",
            "bloomLevel": "Vận dụng",
            "questionType": "SHORT_ANSWER",
            "answerMode": "OMR_2025",
            "points": 1.0,
            "sectionTitle": "Phần IV. Trả lời ngắn",
            "question": f"{pfx} Nếu P = 10 và Q = 50 thì tổng doanh thu TR bằng bao nhiêu?",
            "options": [],
            "correctAnswerId": "",
            "shortAnswer": "500",
            "explanation": "TR = P * Q = 10 * 50 = 500.",
            "confidenceScore": 98,
            "status": "approved",
            "hasFormula": True,
        },
        {
            "id": _q("match"),
            "documentId": doc_id,
            "sourceChunkId": _c("3"),
            "textbookName": doc_name,
            "chapter": "Chương 2: Ứng dụng",
            "bloomLevel": "Phân tích",
            "questionType": "MATCHING",
            "answerMode": "MCQ_OMR",
            "points": 1.5,
            "sectionTitle": "Phần V. Nối cột",
            "question": f"{pfx} Ghép khái niệm kinh tế ở cột A với định nghĩa tương ứng ở cột B:",
            "options": [],
            "correctAnswerId": "",
            "matchingPairs": [
                {"id": "mp-1", "leftText": "Chi phí cố định", "rightText": "Không đổi theo sản lượng"},
                {"id": "mp-2", "leftText": "Chi phí biến đổi", "rightText": "Thay đổi theo sản lượng"},
            ],
            "explanation": "Phân loại chi phí ngắn hạn.",
            "confidenceScore": 92,
            "status": "pending",
            "hasFormula": False,
        },
        {
            "id": _q("multi"),
            "documentId": doc_id,
            "sourceChunkId": _c("1"),
            "textbookName": doc_name,
            "chapter": "Chương 1: Tổng quan",
            "bloomLevel": "Thông hiểu",
            "questionType": "MULTIPLE_RESPONSE",
            "answerMode": "MCQ_OMR",
            "points": 1.0,
            "sectionTitle": "Phần VI. Chọn nhiều đáp án",
            "question": f"{pfx} Chọn TẤT CẢ các yếu tố làm dịch chuyển đường cung:",
            "options": [
                {"id": "A", "label": "A", "text": "Công nghệ sản xuất"},
                {"id": "B", "label": "B", "text": "Thị hiếu người mua"},
                {"id": "C", "label": "C", "text": "Giá yếu tố đầu vào"},
            ],
            "correctAnswerId": "A",
            "correctAnswerIds": ["A", "C"],
            "explanation": "Công nghệ và giá đầu vào tác động trực tiếp lên cung.",
            "confidenceScore": 95,
            "status": "pending",
            "hasFormula": False,
        },
        {
            "id": _q("pass"),
            "documentId": doc_id,
            "sourceChunkId": _c("2"),
            "textbookName": doc_name,
            "chapter": "Chương 2: Ứng dụng",
            "bloomLevel": "Phân tích",
            "questionType": "GROUP_PASSAGE",
            "answerMode": "MCQ_OMR",
            "points": 1.0,
            "sectionTitle": "Phần VII. Đọc hiểu theo đoạn văn",
            "question": f"{pfx} Theo đoạn trích, chính sách nào ổn định giá ngắn hạn?",
            "passageData": {
                "id": f"psg-cap-{t}-1",
                "title": "Tình huống thị trường nông sản",
                "content": f"{pfx} Khi được mùa, giá nông sản giảm mạnh khiến doanh thu người trồng sụt giảm.",
            },
            "options": [
                {"id": "A", "label": "A", "text": "Thu mua dự trữ"},
                {"id": "B", "label": "B", "text": "Tăng thuế xuất khẩu"},
            ],
            "correctAnswerId": "A",
            "explanation": "Thu mua dự trữ giúp nâng cầu và ổn định giá.",
            "confidenceScore": 91,
            "status": "approved",
            "hasFormula": False,
        },
    ]
