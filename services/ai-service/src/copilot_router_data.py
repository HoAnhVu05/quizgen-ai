# -*- coding: utf-8 -*-
"""Domains, tool mappings, screen maps, and prototype utterances."""
from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Set

logger = logging.getLogger("quizgen.ai.router")


DOMAINS: tuple[str, ...] = (
    "docs_generate",
    "review_bank_export",
    "qgroup",
    "forum",
    "study_groups",
    "billing_support",
    "general",
)

_ONNX_DOMAIN_BRIDGE: Dict[str, tuple[str, ...]] = {
    "qgroup_forum": ("qgroup", "forum"),
    "general_admin": ("general",),
}

_ONNX_TOOL_BRIDGE: Dict[str, str] = {
    "qgroup.setMute": "qgroup.chatManage",
}

CORE_TOOLS: Set[str] = {
    "lookup_ui_addresses",
    "search_system_knowledge",
    "search_chat_history",
    "execute_virtual_hands",
}

DOMAIN_TOOLS: Dict[str, Set[str]] = {
    "docs_generate": {
        "list_documents",
        "get_document_chapters",
        "get_document_status",
        "read_document_pages",
        "search_textbook_rag",
        "generate_questions_from_doc",
        "propose_exam_blueprint",
        "prepare_exam_import",
        "save_user_memory",
        "forget_user_memory",
    },
    "review_bank_export": {
        "search_question_bank",
        "list_saved_exams",
        "inspect_saved_exam",
        "patch_question",
        "export_questions_docx",
        "prepare_exam_import",
        "list_documents",
        "save_user_memory",
    },
    "qgroup": {
        "get_qgroup_and_forum_summary",
        "lookup_qgroup_contacts",
        "search_system_lecturers",
        "list_friend_requests",
        "get_qgroup_messages",
        "list_saved_exams",
    },
    "forum": {
        "get_qgroup_and_forum_summary",
        "list_forum_posts",
        "list_documents",
    },
    "study_groups": {
        "list_saved_exams",
    },
    "billing_support": {
        "get_user_plan_and_quota",
        "get_my_support_tickets",
        "prepare_support_ticket",
    },
    "general": {
        "get_platform_metrics",
        "search_web",
        "save_user_memory",
        "forget_user_memory",
        "list_documents",
        "list_saved_exams",
        "get_user_plan_and_quota",
    },
}

DOMAIN_SCREENS: Dict[str, Set[str]] = {
    "docs_generate": {"upload", "generate"},
    "review_bank_export": {"review", "bank"},
    "qgroup": {"qgroup"},
    "forum": {"forum"},
    "study_groups": {"study_groups", "student_groups", "student"},
    "billing_support": {"support", "login", "register", "pricing", "profile"},
    "general": {"dashboard", "admin", "analytics"},
}

SCREEN_TO_DOMAIN: Dict[str, str] = {
    "upload": "docs_generate",
    "generate": "docs_generate",
    "review": "review_bank_export",
    "bank": "review_bank_export",
    "qgroup": "qgroup",
    "forum": "forum",
    "study_groups": "study_groups",
    "student_groups": "study_groups",
    "student": "study_groups",
    "support": "billing_support",
    "pricing": "billing_support",
    "profile": "billing_support",
    "dashboard": "general",
    "admin": "general",
    "analytics": "general",
}

# Cân bằng đúng 16 câu mẫu tự nhiên / miền để không bị lệch phân bố (skew)
_DOMAIN_PROTOTYPE_UTTERANCES: Dict[str, List[str]] = {
    "docs_generate": [
        "Liệt kê danh sách giáo trình hiện có trong thư viện tài liệu",
        "Xem mục lục các chương của cuốn giáo trình này",
        "Kiểm tra tiến độ bóc tách RAG và trạng thái sửa lỗi font của sách PDF",
        "Đọc nội dung trang 15 đến trang 20 trong giáo trình",
        "Tìm đoạn văn bản giải thích khái niệm độ co giãn trong tài liệu",
        "Tải lên giáo trình mới định dạng PDF hoặc Word để lập chỉ mục",
        "Sinh 15 câu hỏi trắc nghiệm từ chương 2 của giáo trình",
        "Tạo đề thi theo tỉ lệ Bloom nhận biết thông hiểu vận dụng",
        "Thiết kế ma trận đề thi 4 bước cho môn Kinh tế học",
        "Điều khiển Bàn tay ảo chọn sách và bấm bắt đầu sinh câu hỏi ở Bước 2",
        "Chèn thêm chỉ dẫn sư phạm vào ô gợi ý sinh đề cho AI",
        "Tóm tắt nội dung chính chương 1 của tài liệu vừa mở",
        "Kiểm tra xem sách nào bị lỗi font chữ hay cần quét OCR lại",
        "Mở xem trước giáo trình bản gốc trong thư viện bước 1",
        "Nhập bộ câu hỏi trắc nghiệm mới vào không gian làm việc",
        "Ghi nhớ môn giảng dạy và tỉ lệ Bloom ưa thích của tôi",
    ],
    "review_bank_export": [
        "Duyệt tất cả câu hỏi đang chờ ở màn hình Review Bước 3",
        "Từ chối hoặc chỉnh sửa nội dung câu hỏi số 3 và đáp án đúng",
        "Chuyển toàn bộ câu hỏi đã duyệt sang Ngân hàng Đề Bước 4",
        "Tìm câu hỏi mức độ Vận dụng cao trong ngân hàng câu hỏi",
        "Liệt kê các đề thi đã lưu gần đây trong kho đề",
        "Xem chi tiết từng câu hỏi và đáp án của đề thi đã lưu",
        "Xuất đề thi hiện tại ra file Microsoft Word docx kèm đáp án",
        "Tải xuống đề thi định dạng PDF có phiếu tô trắc nghiệm OMR 50 câu",
        "Trộn đề thi thành 4 mã đề hoán vị 101 102 103 104",
        "Xuất gói khảo thí LMS QTI 2.1 hoặc SCORM dạng file zip",
        "Mở công cụ cắt hình Snipper để đính kèm hình ảnh vào câu hỏi",
        "Lọc danh sách đề thi theo từ khóa môn học ở Bước 4",
        "Tải riêng tờ đề trắc nghiệm và tờ đề tự luận khi phát giấy thi",
        "Sửa lời giải thích chi tiết và mức độ Bloom cho câu hỏi này",
        "Kiểm tra xem đề thi gần nhất có tổng bao nhiêu điểm và mấy mã đề",
        "Xóa bớt một đề thi cũ khỏi Ngân hàng Đề",
    ],
    "qgroup": [
        "Mở hội nhóm chuyên môn Q-Group để nhắn tin với đồng nghiệp",
        "Gửi tin nhắn vào phòng chat cho người bạn bè gần nhất",
        "Nhắn tin thông báo tới tất cả bạn bè và mọi nhóm trong Q-Group",
        "Gửi file đề thi Word hoặc PDF mới nhất sang Q-Group cho đồng nghiệp",
        "Gọi thoại Huddle trong nhóm Q-Group hoặc gọi 1-1 cho bạn bè",
        "Bật nút micro ghi âm tin nhắn thoại voice trong khung chat Q-Group",
        "Tìm bạn bè trong danh bạ hoặc tìm giảng viên toàn hệ thống để kết bạn",
        "Kiểm tra danh sách lời mời kết bạn và lời mời vào nhóm đang chờ",
        "Chấp nhận hoặc từ chối lời mời kết bạn vừa nhận được",
        "Tạo nhóm chuyên môn Q-Group mới cho bộ môn hoặc rời khỏi nhóm cũ",
        "Mời đồng nghiệp tham gia nhóm Q-Group hoặc giải tán nhóm chuyên môn",
        "Tắt hoặc bật thông báo hội thoại với đồng nghiệp trên Q-Group",
        "Ghim hoặc bỏ ghim cuộc trò chuyện hay tin nhắn quan trọng trong Q-Group",
        "Xóa toàn bộ lịch sử tin nhắn trong cuộc trò chuyện Q-Group",
        "Đọc lại các tin nhắn gần nhất trong cuộc trò chuyện Q-Group",
        "Hủy kết bạn hoặc thu hồi lời mời kết bạn đã gửi trên Q-Group",
    ],
    "forum": [
        "Mở diễn đàn học thuật và liệt kê các bài viết mới nhất",
        "Tìm bài đăng của tôi hoặc đồng nghiệp trên diễn đàn học thuật",
        "Đăng bài viết mới hoặc bài thơ lên diễn đàn giảng viên",
        "Chỉnh sửa tiêu đề hoặc bổ sung nội dung bài viết diễn đàn vừa đăng",
        "Xóa bài viết cũ của tôi khỏi diễn đàn học thuật",
        "Xóa một bình luận cụ thể trên bài viết diễn đàn",
        "Thả tim hoặc bỏ thích bài viết trên diễn đàn học thuật",
        "Bình luận góp ý vào bài viết của đồng nghiệp trên diễn đàn",
        "Chia sẻ bài viết diễn đàn sang nhóm đồng nghiệp Q-Group",
        "Lưu hoặc bookmark bài viết diễn đàn vào mục đánh dấu cá nhân",
        "Lọc các bài viết trên diễn đàn theo tag môn học hoặc khoa",
        "Đọc bình luận gần đây trong bài thảo luận trên diễn đàn",
        "Đăng bài kèm tài liệu giáo trình hoặc hình ảnh lên diễn đàn",
        "Tìm các bài viết thảo luận về đề thi trên diễn đàn",
        "Cập nhật quyền riêng tư hoặc tag của bài viết diễn đàn",
        "Xem bài viết được ghim nổi bật trên diễn đàn học thuật",
    ],
    "study_groups": [
        "Mở danh sách Kênh học tập và lớp học tập sinh viên của tôi",
        "Tạo một Kênh học tập hoặc lớp học phần mới cho sinh viên",
        "Giao bài thi hoặc bài luyện tập từ ngân hàng đề cho lớp sinh viên",
        "Giao đề thi thử bấm giờ cho kênh học tập sinh viên",
        "Duyệt danh sách sinh viên đang chờ tham gia kênh học tập",
        "Chấp nhận tất cả sinh viên xin vào lớp học tập",
        "Đăng thông báo mới cho sinh viên trong kênh học tập",
        "Xem danh sách bài tập đã giao và thống kê điểm của lớp sinh viên",
        "Đóng hoặc mở lại bài tập đang giao trong kênh học tập",
        "Xóa một bài tập đã giao hoặc xóa lớp học tập sinh viên cũ",
        "Mời đồng giảng viên cùng quản lý kênh học tập sinh viên",
        "Tham gia kênh học tập bằng mã tham gia joinCode",
        "Xem cảnh báo hạn nộp bài và tiến độ làm bài của sinh viên",
        "Cập nhật tên môn học hoặc chính sách duyệt thành viên lớp học tập",
        "Rời khỏi kênh học tập hoặc xóa thành viên khỏi lớp sinh viên",
        "Tra cứu các kênh học tập công khai đang mở trên hệ thống",
    ],
    "billing_support": [
        "Kiểm tra gói cước hiện tại Pro Free Enterprise và hạn mức token quota",
        "Tôi còn lại bao nhiêu lượt sinh câu hỏi và token trong tháng này",
        "Mở bảng giá để nâng cấp lên gói Pro tháng hoặc Pro năm",
        "Xem lịch sử thanh toán giao dịch và quét mã VietQR nạp gói",
        "Áp dụng mã giảm giá voucher khi mua gói cước",
        "Chính sách hoàn tiền và hủy gói dịch vụ như thế nào",
        "Mở trung tâm hỗ trợ để xem câu hỏi thường gặp FAQ",
        "Xem danh sách các phiếu hỗ trợ support ticket tôi đã gửi",
        "Tạo và gửi phiếu báo lỗi kỹ thuật khi hệ thống gặp sự cố",
        "Đổi mật khẩu tài khoản và xem lại các phiên đăng nhập bảo mật",
        "Thay đổi ảnh đại diện avatar hoặc cập nhật học hàm trong hồ sơ",
        "Cập nhật thông tin hồ sơ cá nhân giảng viên như họ tên, mã số giảng viên, số điện thoại, phòng làm việc, chức vụ, bộ môn",
        "Hướng dẫn lấy lại mật khẩu qua mã OTP email khi quên mật khẩu",
        "Hotline Zalo và email liên hệ đội ngũ hỗ trợ kỹ thuật QuizGen AI",
        "Kiểm tra quyền xuất QTI theo từng hạng gói tài khoản",
        "Tại sao hệ thống báo vượt hạn mức token hoặc lỗi thanh toán",
        "Mở tab tạo phiếu hỗ trợ và chọn mức độ ưu tiên khẩn cấp",
    ],
    "general": [
        "Xin chào Quanta hôm nay hệ thống có những tính năng gì nổi bật",
        "Thống kê toàn hệ thống hiện có bao nhiêu giáo trình giảng viên và đề thi",
        "Chuyển màn hình giao diện sang trang Tổng quan Học thuật Dashboard",
        "Tắt hoặc bật hiệu ứng hạt tuyết lá rơi trên nền giao diện",
        "Nút ghi âm thu âm hoặc đổi ảnh đại diện nằm ở đâu trên màn hình",
        "Hệ thống QuizGen AI có hỗ trợ chức năng gọi nhóm hay xuất QTI không",
        "Tra cứu lịch sử trò chuyện cũ với Quanta từ những buổi trước",
        "Quên hoặc xóa một ghi chú cũ trong trí nhớ dài hạn của tôi",
        "Tìm kiếm thông tin quy chế thông tư mới của Bộ Giáo dục trên Internet",
        "Hôm nay là ngày mấy âm lịch và còn bao nhiêu ngày nữa tới Tết",
        "Viết giúp tôi một đoạn thơ ngắn chào mừng ngày Nhà giáo Việt Nam",
        "Giải thích lại quy trình 4 bước tạo đề chuẩn trên QuizGen AI",
        "Kiểm tra chỉ số sức khỏe vận hành của các dịch vụ Admin Portal",
        "Hướng dẫn tôi cách sử dụng Bàn tay ảo Quanta tự động bấm nút",
        "Chính sách bảo mật dữ liệu và tuân thủ Luật 91 của nền tảng",
        "Tại sao không thể truy cập trang hoặc mở modal cấu hình này",
    ],
}

_DOMAIN_LEXICAL_PATTERNS: Dict[str, re.Pattern[str]] = {
    "docs_generate": re.compile(
        r"(?:giáo\s*trình|tài\s*liệu|mục\s*lục|chương\s*\d+|đọc\s*trang|lỗi\s*font|\bocr\b|\brag\b|"
        r"sinh\s*(?:\d+\s*)?(?:câu\s*hỏi|đề)|tạo\s*đề|ma\s*trận|bloom|bước\s*[12]\b|ngữ\s*cảnh|chỉ\s*dẫn\s*sư\s*phạm)",
        re.IGNORECASE,
    ),
    "review_bank_export": re.compile(
        r"(?:duyệt\s*(?:câu|đề|tất\s*cả)|bước\s*[34]\b|review|ngân\s*hàng\s*đề|kho\s*đề|đề\s*đã\s*lưu|"
        r"xuất\s*(?:đề|file|word|docx|pdf|qti|bundle|lms)|trộn\s*mã|mã\s*đề|\bomr\b|snipper|cắt\s*hình|"
        r"trắc\s*nghiệm\s*và\s*tự\s*luận|patch_question)",
        re.IGNORECASE,
    ),
    "qgroup": re.compile(
        r"(?:q-?group|hội\s*nhóm|kết\s*bạn|\bkb\b|lời\s*mời|bạn\s*bè|gần\s*nhất|nhắn\s*tin|tin\s*nhắn|"
        r"gửi\s*(?:file\s*)?đề\s*cho|huddle|gọi\s*thoại|ghi\s*âm|thu\s*âm|\bvoice\b|\bmic\b|tắt\s*thông\s*báo|ghim\s*hội\s*thoại)",
        re.IGNORECASE,
    ),
    "forum": re.compile(
        r"(?:diễn\s*đàn|forum|bài\s*(?:viết|đăng)|đăng\s*(?:bài|thơ)|sửa\s*bài|xóa\s*bài|thả\s*tim|bình\s*luận|chia\s*sẻ\s*bài|bookmark)",
        re.IGNORECASE,
    ),
    "study_groups": re.compile(
        r"(?:kênh\s*học\s*tập|lớp\s*học\s*(?:tập|phần)|sinh\s*viên|giao\s*(?:bài|đề)|bài\s*tập|thi\s*thử|luyện\s*tập|study\s*group|join\s*code|đồng\s*giảng)",
        re.IGNORECASE,
    ),
    "billing_support": re.compile(
        r"(?:gói\s*cước|bảng\s*giá|pricing|nâng\s*cấp|\bpro\b|enterprise|vietqr|voucher|mã\s*giảm|thanh\s*toán|"
        r"đơn\s*hàng|mua\s*gói|gia\s*hạn|lịch\s*sử\s*(?:giao\s*dịch|đơn)|"
        r"hạn\s*mức|\bquota\b|\btoken\b|hoàn\s*tiền|hỗ\s*trợ|\bsupport\b|ticket|phiếu|\bfaq\b|"
        r"mật\s*khẩu|quên\s*mật|avatar|ảnh\s*đại\s*diện|hồ\s*sơ|phiên\s*đăng\s*nhập|thiết\s*bị\s*khác|bảo\s*mật|zalo|hotline)",
        re.IGNORECASE,
    ),
    "general": re.compile(
        r"(?:thống\s*kê|bao\s*nhiêu\s*(?:giáo\s*trình|sách|giảng\s*viên|đề\s*thi)|dashboard|tổng\s*quan|"
        r"hiệu\s*ứng\s*(?:hạt|tuyết|lá)|âm\s*lịch|tết|làm\s*thơ|internet|trên\s*mạng|bộ\s*giáo\s*dục|"
        r"nút\s*.*\s*ở\s*đâu|nằm\s*ở\s*đâu|có\s*hỗ\s*trợ\s*không|lịch\s*sử\s*chat|admin)",
        re.IGNORECASE,
    ),
}
