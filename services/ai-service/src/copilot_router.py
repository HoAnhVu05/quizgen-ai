# -*- coding: utf-8 -*-
"""
Balanced Semantic Intent Router (`copilot_router.py`) — Mức B Architecture Upgrade:
- Thay vì vote từ 1.508 nhãn nút lệch tầng, Router dùng 5 cụm nguyên mẫu CÂN BẰNG (~16 câu mẫu/miền)
  tính Cosine Similarity qua session ONNX `multilingual-e5-small` duy nhất của `rag-service (/embed)`.
- Kết hợp tín hiệu từ khóa (Lexical Guardrail), ngữ cảnh màn hình (`currentScreen`) và 2 lượt lịch sử gần nhất.
- Khi ngoại tuyến hoặc truy vấn mơ hồ (spread thấp), tự động kích hoạt chế độ Safe Fallback (giữ đủ 30 tools).
"""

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

_CACHE_LOCK = threading.Lock()
_CENTROID_CACHE: Dict[str, Any] = {
    "centroids": None,
    "model": "",
    "last_fail_ts": 0.0,
}
_MODE_CENTROID_CACHE: Dict[str, Any] = {
    "centroids": None,
    "last_fail_ts": 0.0,
}
_ONNX_ROUTER_CACHE: Dict[str, Any] = {
    "last_fail_ts": 0.0,
    "entries": {},  # key -> (ts, payload)
    "inflight": {},  # base_key -> threading.Event
}
_LOCAL_EMBED_FN: Optional[Callable[[List[str], str], List[List[float]]]] = None
_LOCAL_ONNX_ROUTER_FN: Optional[Callable[[str, str, Optional[List[Dict[str, Any]]], bool], Dict[str, Any]]] = None


def set_local_embed_fn(fn: Optional[Callable[[List[str], str], List[List[float]]]]) -> None:
    """Tiêm hàm embed cục bộ (dùng cho test/benchmark không cần HTTP server) và xóa cache centroid."""
    global _LOCAL_EMBED_FN
    with _CACHE_LOCK:
        _LOCAL_EMBED_FN = fn
        _CENTROID_CACHE["centroids"] = None
        _CENTROID_CACHE["model"] = ""
        _CENTROID_CACHE["last_fail_ts"] = 0.0
        _MODE_CENTROID_CACHE["centroids"] = None
        _MODE_CENTROID_CACHE["last_fail_ts"] = 0.0
        _ONNX_ROUTER_CACHE["last_fail_ts"] = 0.0
        _ONNX_ROUTER_CACHE["entries"].clear()
        _ONNX_ROUTER_CACHE["inflight"].clear()


def set_local_onnx_router_fn(
    fn: Optional[Callable[[str, str, Optional[List[Dict[str, Any]]], bool], Dict[str, Any]]],
) -> None:
    """Tiêm hàm predict ONNX Router cục bộ (dùng cho release gate/test offline không cần HTTP server)."""
    global _LOCAL_ONNX_ROUTER_FN
    with _CACHE_LOCK:
        _LOCAL_ONNX_ROUTER_FN = fn
        _ONNX_ROUTER_CACHE["last_fail_ts"] = 0.0
        _ONNX_ROUTER_CACHE["entries"].clear()
        _ONNX_ROUTER_CACHE["inflight"].clear()


_CASUAL_PROTOTYPE_UTTERANCES: List[str] = [
    "Xin chào Quanta hôm nay bạn khỏe không",
    "Chào buổi sáng thầy cô chúc một ngày tốt lành",
    "Cảm ơn Quanta nhiều nhé bạn giúp ích rất tốt",
    "Bạn là ai tên gì và có thể trò chuyện với tôi không",
    "Làm giúp tôi một bài thơ ngắn vui vẻ chào ngày mới",
    "Kể giúp tôi một câu chuyện truyền cảm hứng giảng dạy",
    "Tạm biệt hẹn gặp lại bạn vào buổi làm việc sau nhé",
    "Trời hôm nay đẹp quá mình chỉ muốn tâm sự chút thôi",
    "Chúc mừng ngày Nhà giáo Việt Nam thật nhiều niềm vui",
    "Ồ hay quá cảm ơn sự nhiệt tình của em nhé",
    "Hello hi Quanta nice to meet you",
    "Chúc bạn buổi tối vui vẻ và ngủ ngon nhé",
]

_READONLY_PROTOTYPE_UTTERANCES: List[str] = [
    "Thống kê dashboard hiện có bao nhiêu giáo trình đề thi và nhóm học tập",
    "Liệt kê danh sách giáo trình và đọc nội dung trang 15 đến trang 20",
    "Xem mục lục các chương hoặc kiểm tra các đoạn chunks của giáo trình này",
    "Giải thích khái niệm này trong chương 1 và tóm tắt nội dung sách giúp tôi",
    "Liệt kê các đề thi đã lưu trong ngân hàng đề và xem chi tiết câu hỏi",
    "Kiểm tra danh sách câu hỏi chờ duyệt và các mã đề đã trộn",
    "Xem danh sách bạn bè nhóm Q-Group lời mời kết bạn và tin nhắn gần nhất",
    "Trên diễn đàn học thuật hôm nay có những bài viết nào mới",
    "Đọc bình luận và xem các bài viết đã lưu trên diễn đàn",
    "Xem danh sách phiếu hỗ trợ tôi đã gửi và câu hỏi thường gặp FAQ",
    "Xem thông tin hồ sơ cá nhân tài khoản và các tùy chọn đã lưu của tôi",
    "Tôi đang dùng gói cước nào còn bao nhiêu token và xem lịch sử đơn hàng",
    "Bảng giá gói Pro tháng Pro năm hiện tại là bao nhiêu tiền",
    "Tìm thông tư quy chế mới nhất của Bộ Giáo dục trên Internet",
    "Làm sao để xuất đề thi sang Word hoặc nút ghi âm nằm ở đâu",
    "Định nghĩa thang đo Bloom gồm những mức độ nào và giải thích đáp án câu 5",
]

_ACTION_PROTOTYPE_UTTERANCES: List[str] = [
    "Cập nhật đổi tên chia sẻ hoặc xóa một cuốn giáo trình khỏi thư viện",
    "Mở xem trước giáo trình hoặc tải lên tài liệu học mới",
    "Sinh 15 câu hỏi trắc nghiệm từ chương 2 và chạy quy trình 4 bước Exam Studio",
    "Duyệt tất cả câu hỏi ở Bước 3 sửa câu hỏi số 2 rồi chuyển sang Ngân hàng Đề",
    "Tạo biến thể trộn mã đề xóa đề cũ hoặc xuất file Word PDF QTI ở Bước 4",
    "Gửi tin nhắn tạo bình chọn poll hoặc gửi file đề thi cho bạn bè nhóm Q-Group",
    "Kết bạn chấp nhận lời mời tạo nhóm rời nhóm giải tán nhóm hoặc hủy kết bạn Q-Group",
    "Tắt hoặc bật thông báo hội thoại và ghim cuộc trò chuyện trên Q-Group",
    "Đăng bài viết mới sửa bài xóa bài thả tim bookmark bình luận hoặc chia sẻ trên diễn đàn",
    "Làm bài thơ rồi đăng lên diễn đàn học thuật giúp tôi",
    "Tạo và gửi phiếu hỗ trợ báo lỗi kỹ thuật hoặc thanh toán lên hệ thống",
    "Cập nhật họ tên học hàm trường khoa trong hồ sơ cá nhân và lưu tùy chọn",
    "Thu hồi đăng xuất các phiên đăng nhập trên tất cả thiết bị khác",
    "Mở bảng giá kiểm tra mã giảm giá voucher và tạo đơn hàng mua gói Pro",
    "Bật hoặc tắt hiệu ứng hạt tuyết nền trên giao diện và lưu cấu hình",
    "Mở màn hình Ngân hàng Đề Diễn đàn Q-Group hoặc Trung tâm Hỗ trợ",
    "Tìm tài liệu giáo trình có nội dung liên quan đến chủ đề này rồi sinh 20 câu hỏi trắc nghiệm",
    "Tìm kiếm bài viết hoặc đề thi cũ rồi xuất ra file Word PDF hoặc gửi cho đồng nghiệp",
]

_MODE_PROTOTYPE_UTTERANCES: Dict[str, List[str]] = {
    "casual": _CASUAL_PROTOTYPE_UTTERANCES,
    "readonly_qa": _READONLY_PROTOTYPE_UTTERANCES,
    "action_command": _ACTION_PROTOTYPE_UTTERANCES,
}

_CLEAR_READONLY_QA_RE = re.compile(
    r"(?:giải\s*thích|tóm\s*tắt|định\s*nghĩa|khái\s*niệm|so\s*sánh|liệt\s*kê|bao\s*nhiêu|"
    r"làm\s*sao\s*để|cách\s*(?:dùng|nào)|ở\s*đâu|nội\s*dung\s*(?:chương|trang)|"
    r"mục\s*lục|các\s*chương|"
    r"xem\s+(?:giúp\s+(?:tôi|thầy|cô|em)\s+)?(?:danh\s*sách|hồ\s*sơ|bảng\s*giá|lịch\s*sử)|tìm\s+nội\s*dung|"
    r"gói\s*(?:nào|cước)|hạn\s*mức|còn\s*bao\s*nhiêu\s*token|faq)",
    re.IGNORECASE,
)
_CLEAR_IMPERATIVE_ACTION_RE = re.compile(
    r"(?:^\s*(?:đăng|gửi|mở|chuyển|tắt|bật|sinh|tạo|duyệt|xuất|xóa|sửa|ghim|bỏ\s*ghim|nhắn|soạn|lập|"
    r"làm\s*4\s*bước|cập\s*nhật|đổi|thu\s*hồi|đăng\s*xuất|mua|nâng\s*cấp|áp\s*dụng|rời|giải\s*tán|hủy\s*kết\s*bạn)\b|"
    r"(?:đăng|gửi|mở|chuyển|tắt|bật|làm|chạy|tạo|sinh|duyệt|xuất|xóa|sửa|lưu)\s*(?:lên|sang|đi|ngay|giúp|hộ|giùm|lại)\b)",
    re.IGNORECASE,
)
_COMPOUND_ACTION_GUARD_RE = re.compile(
    r"(?:(?:rồi|để|xong)\s+(?:đăng|gửi|lưu|xuất|tạo|sinh|duyệt|nhắn|chia\s*sẻ|xóa|sửa)\b|"
    r"viết\s+.*\s+(?:đăng|gửi)\s+(?:lên|cho)|"
    r"\b(?:đủ\s*4\s*bước|4\s*bước)\b|"
    r"(?:hủy\s*kết\s*bạn|rời\s*nhóm|giải\s*tán\s*nhóm|thu\s*hồi\s*phiên))",
    re.IGNORECASE,
)
_CLEAR_CASUAL_SAFEGUARD_RE = re.compile(
    r"(?:chào|xin\s*chào|\bhi\b|\bhello\b|cảm\s*ơn|\bthank|tạm\s*biệt|\bbye\b|"
    r"bạn\s*là\s*ai|em\s*tên\s*gì|khỏe\s*không|ngủ\s*ngon|chúc\s*(?:mừng|ngủ|buổi)|"
    r"làm\s*(?:1\s*|một\s*)?bài\s*thơ|viết\s*thơ|kể\s*chuyện)",
    re.IGNORECASE,
)
_DOMAIN_OR_ACTION_GUARD_RE = re.compile(
    r"(?:giáo\s*trình|\bsách\b|\bchương\b|\btrang\b|câu\s*hỏi|đề\s*thi|sinh\s*đề|tạo\s*đề|làm\s*đề|"
    r"duyệt|ngân\s*hàng|\bword\b|\bdocx\b|\bpdf\b|\bqti\b|\bzip\b|bundle|bloom|4\s*bước|"
    r"q-?group|nhóm|kết\s*bạn|nhắn\s*tin|huddle|diễn\s*đàn|forum|bài\s*(?:viết|đăng)|"
    r"ticket|hỗ\s*trợ|support|\blỗi\b|thanh\s*toán|\bgói\b|quota|hạn\s*mức|thống\s*kê|"
    r"avatar|hồ\s*sơ|bảng\s*giá|hiệu\s*ứng|màn\s*hình|chuyển\s*sang|\bmở\s+|\bbấm\s+|"
    r"mật\s*khẩu|phiên\s*đăng\s*nhập|voucher|đơn\s*hàng|vietqr|omr|"
    r"xuất|export|gửi|xóa|sửa|đăng|rồi\s+đăng|lưu\s+vào|tạo\s+|cập\s*nhật)",
    re.IGNORECASE,
)


def _l2_normalize(vec: Sequence[float]) -> List[float]:
    norm = math.sqrt(sum(float(x) * float(x) for x in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [float(x) / norm for x in vec]


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(float(x) * float(y) for x, y in zip(a, b))


def _rag_base_url() -> str:
    env_url = (os.getenv("RAG_SERVICE_URL") or "").strip()
    if env_url:
        return env_url.rstrip("/")
    return "http://rag-service:8003" if os.path.exists("/.dockerenv") else "http://127.0.0.1:8003"


def _rag_internal_headers() -> Dict[str, str]:
    gw = (os.getenv("INTERNAL_GATEWAY_SECRET") or "").strip()
    return {"X-Internal-Gateway-Secret": gw} if gw else {}


_ROUTER_HISTORY_MAX_GAP_SECONDS = 20 * 60


def _parse_iso_ts(raw_val: Any) -> Optional[datetime]:
    txt = str(raw_val or "").strip()
    if not txt:
        return None
    try:
        dt = datetime.fromisoformat(txt.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except Exception:
        return None


def filter_fresh_router_history(
    history: Optional[Sequence[Dict[str, Any]]],
    max_gap_minutes: int = 20,
    now_utc: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """
    Chỉ giữ mạch hội thoại gần trong cùng phiên (ngắt khi có `createdAt` cách > max_gap_minutes).
    Tương thích ngược với history không đính timestamp (client/test cũ).
    """
    if not history:
        return []
    tail = [item for item in list(history)[-6:] if isinstance(item, dict)]
    if not tail:
        return []
    ref_dt = now_utc or datetime.now(timezone.utc).replace(tzinfo=None)
    if ref_dt.tzinfo is not None:
        ref_dt = ref_dt.astimezone(timezone.utc).replace(tzinfo=None)
    max_gap_sec = max(60, int(max_gap_minutes) * 60)

    kept_rev: List[Dict[str, Any]] = []
    anchor_dt = ref_dt
    for item in reversed(tail):
        ts = _parse_iso_ts(item.get("createdAt") or item.get("created_at") or item.get("timestamp"))
        if ts is not None:
            gap = abs((anchor_dt - ts).total_seconds())
            if gap > max_gap_sec:
                break
            anchor_dt = ts
        kept_rev.append(item)
    kept_rev.reverse()
    return kept_rev


def _make_router_cache_key(clean_msg: str) -> str:
    if len(clean_msg) <= 420:
        return clean_msg
    digest = hashlib.sha1(clean_msg.encode("utf-8"), usedforsecurity=False).hexdigest()[:16]
    return f"len{len(clean_msg)}:{digest}"


def _compact_onnx_router_query(clean_msg: str) -> str:
    """Giữ gọn query <= 1800 ký tự để không vượt giới hạn schema `/router/predict` (max 2000) mà vẫn đủ đầu/giữa/cuối."""
    if len(clean_msg) <= 1800:
        return clean_msg
    head = clean_msg[:380].strip()
    mid_c = len(clean_msg) // 2
    mid = clean_msg[max(0, mid_c - 190) : min(len(clean_msg), mid_c + 190)].strip()
    tail = clean_msg[-380:].strip()
    return f"{head}\n...\n{mid}\n...\n{tail}"


def _strip_router_internal_note(raw: Any) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\n?\(Ghi chú ngữ cảnh nội bộ[^)]*\)", "", str(raw or ""), flags=re.IGNORECASE)).strip()


def _clean_router_history(fresh_history: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    cleaned: List[Dict[str, Any]] = []
    for item in fresh_history:
        if not isinstance(item, dict):
            continue
        txt = _strip_router_internal_note(item.get("content"))
        if txt:
            cleaned.append({**item, "content": txt})
    return cleaned


def _predict_via_onnx_router(
    message: str,
    current_screen: Optional[str] = None,
    history: Optional[List[Dict[str, Any]]] = None,
    has_attachments: bool = False,
    wait_for_screened_caller: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Gọi `rag-service /router/predict` (Fine-tuned E5 INT8 + Residual Skip Head ONNX).
    Dùng chung kết quả tức thời nếu `route_intent` và `classify_execution_mode` gọi song song.
    Trả None ngay khi bị tắt, test mock centroid, hoặc `rag-service` ngoại tuyến để fallback an toàn.
    """
    if os.getenv("QUANTA_ONNX_ROUTER_ENABLED", "true").strip().lower() in ("0", "false", "no", "off"):
        return None
    if getattr(_call_rag_embed, "_mock_name", None) or getattr(_get_domain_centroids, "_mock_name", None):
        return None
    clean_msg = re.sub(r"\s+", " ", (message or "")).strip()
    if not clean_msg or "[QUANTA_INCIDENT_RECOVERY]" in clean_msg:
        return None

    fresh_history = _clean_router_history(filter_fresh_router_history(history, max_gap_minutes=20))
    prev_user = ""
    prev_asst = ""
    if fresh_history and len(clean_msg) <= 120:
        for item in reversed(fresh_history):
            r_role = str(item.get("role") or "").strip().lower()
            txt = str(item.get("content") or "").strip()
            if not txt or txt == clean_msg:
                continue
            if r_role == "user" and not prev_user:
                prev_user = txt[:140]
            elif r_role == "assistant" and not prev_asst:
                prev_asst = txt[:100]
            if prev_user and prev_asst:
                break

    msg_key = _make_router_cache_key(clean_msg)
    base_key = f"{msg_key}||{prev_user}||{prev_asst}||{int(bool(has_attachments))}"
    scr_norm = (current_screen or "").strip().lower()

    inflight_ev: Optional[threading.Event] = None
    own_ev: Optional[threading.Event] = None
    local_onnx_fn: Optional[Callable[[str, str, Optional[List[Dict[str, Any]]], bool], Dict[str, Any]]] = None
    now = time.time()

    with _CACHE_LOCK:
        local_onnx_fn = _LOCAL_ONNX_ROUTER_FN
        if local_onnx_fn is None and _LOCAL_EMBED_FN is not None:
            return None
        if local_onnx_fn is None and (now - _ONNX_ROUTER_CACHE["last_fail_ts"]) < 20.0:
            return None
        entries: Dict[str, Any] = _ONNX_ROUTER_CACHE["entries"]
        # Prune expired (>3s)
        for k_old in [k for k, (ts_old, _) in entries.items() if (now - ts_old) > 3.0]:
            del entries[k_old]

        exact_key = f"{base_key}||{scr_norm or 'dashboard'}"
        if exact_key in entries:
            return entries[exact_key][1]
        inflight_key = exact_key
        if wait_for_screened_caller and not scr_norm:
            for k, (_, val) in entries.items():
                if k.startswith(base_key + "||"):
                    return val
            for ik, ev in _ONNX_ROUTER_CACHE["inflight"].items():
                if ik.startswith(base_key + "||"):
                    inflight_ev = ev
                    break
        elif inflight_key in _ONNX_ROUTER_CACHE["inflight"]:
            inflight_ev = _ONNX_ROUTER_CACHE["inflight"][inflight_key]
        else:
            own_ev = threading.Event()
            _ONNX_ROUTER_CACHE["inflight"][inflight_key] = own_ev

    if inflight_ev is not None:
        inflight_ev.wait(timeout=0.9)
        with _CACHE_LOCK:
            if exact_key in _ONNX_ROUTER_CACHE["entries"]:
                return _ONNX_ROUTER_CACHE["entries"][exact_key][1]
            if not scr_norm:
                for k, (_, val) in _ONNX_ROUTER_CACHE["entries"].items():
                    if k.startswith(base_key + "||"):
                        return val

    try:
        query_for_router = _compact_onnx_router_query(clean_msg)
        if local_onnx_fn is not None:
            data = local_onnx_fn(
                query_for_router,
                scr_norm or "dashboard",
                fresh_history or None,
                bool(has_attachments),
            ) or {}
        else:
            import httpx

            url = f"{_rag_base_url()}/router/predict"
            payload = {
                "query": query_for_router,
                "currentScreen": scr_norm or "dashboard",
                "history": fresh_history or None,
                "hasAttachments": bool(has_attachments),
            }
            with httpx.Client(timeout=0.9, headers=_rag_internal_headers()) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json() or {}
        if data.get("status") != "success":
            return None

        with _CACHE_LOCK:
            entries = _ONNX_ROUTER_CACHE["entries"]
            if len(entries) >= 64:
                entries.clear()
            entries[f"{base_key}||{scr_norm or 'dashboard'}"] = (time.time(), data)
            _ONNX_ROUTER_CACHE["last_fail_ts"] = 0.0
        return data
    except Exception as exc:
        logger.debug("[CopilotRouter] ONNX /router/predict unavailable, using fallback: %s", exc)
        with _CACHE_LOCK:
            _ONNX_ROUTER_CACHE["last_fail_ts"] = time.time()
        return None
    finally:
        if own_ev is not None:
            with _CACHE_LOCK:
                if _ONNX_ROUTER_CACHE["inflight"].get(inflight_key) is own_ev:
                    del _ONNX_ROUTER_CACHE["inflight"][inflight_key]
            own_ev.set()


def _call_rag_embed(texts: List[str], mode: str = "query", timeout_sec: float = 1.2) -> List[List[float]]:
    with _CACHE_LOCK:
        local_fn = _LOCAL_EMBED_FN
    if local_fn is not None:
        return local_fn(texts, mode)

    import httpx

    rag_url = _rag_base_url()
    with httpx.Client(timeout=timeout_sec, headers=_rag_internal_headers()) as client:
        resp = client.post(f"{rag_url}/embed", json={"texts": texts, "mode": mode})
        resp.raise_for_status()
        data = resp.json() or {}
        embs = data.get("embeddings") or []
        if not isinstance(embs, list) or len(embs) != len(texts):
            raise ValueError("Invalid /embed response shape")
        return embs


def _get_domain_centroids() -> Optional[Dict[str, List[float]]]:
    with _CACHE_LOCK:
        if _CENTROID_CACHE["centroids"] is not None:
            return _CENTROID_CACHE["centroids"]
        # Tránh spam HTTP khi rag-service đang tắt (cooldown 20s trừ khi đã tiêm local embed fn)
        if _LOCAL_EMBED_FN is None and (time.time() - _CENTROID_CACHE["last_fail_ts"]) < 20.0:
            return None

    ordered_texts: List[str] = []
    slices: List[tuple[str, int, int]] = []
    idx = 0
    for dom in DOMAINS:
        utts = _DOMAIN_PROTOTYPE_UTTERANCES[dom]
        ordered_texts.extend(utts)
        slices.append((dom, idx, idx + len(utts)))
        idx += len(utts)

    try:
        vecs = _call_rag_embed(ordered_texts, mode="passage", timeout_sec=1.5)
        centroids: Dict[str, List[float]] = {}
        dim = len(vecs[0]) if vecs else 384
        for dom, start, end in slices:
            acc = [0.0] * dim
            for v in vecs[start:end]:
                for j, val in enumerate(v):
                    acc[j] += float(val)
            centroids[dom] = _l2_normalize(acc)

        with _CACHE_LOCK:
            _CENTROID_CACHE["centroids"] = centroids
            _CENTROID_CACHE["last_fail_ts"] = 0.0
        return centroids
    except Exception as exc:
        logger.debug("[CopilotRouter] Centroid warm-up skipped/offline: %s", exc)
        with _CACHE_LOCK:
            _CENTROID_CACHE["last_fail_ts"] = time.time()
        return None


def _build_router_query_text(message: str, history: Optional[List[Dict[str, Any]]] = None) -> str:
    clean_msg = re.sub(r"\s+", " ", (message or "")).strip()
    fresh_history = _clean_router_history(filter_fresh_router_history(history, max_gap_minutes=20))
    if not fresh_history or len(clean_msg) > 120:
        return clean_msg
    prev_user_msgs: List[str] = []
    for item in reversed(fresh_history):
        if isinstance(item, dict) and item.get("role") == "user":
            txt = str(item.get("content") or "").strip()
            if txt and txt != clean_msg:
                prev_user_msgs.append(txt[:140])
                if len(prev_user_msgs) >= 1:
                    break
    if prev_user_msgs:
        return f"{clean_msg} | Ngữ cảnh trước: {prev_user_msgs[0]}"
    return clean_msg


def _get_mode_centroids() -> Optional[Dict[str, List[float]]]:
    with _CACHE_LOCK:
        if _MODE_CENTROID_CACHE["centroids"] is not None:
            return _MODE_CENTROID_CACHE["centroids"]
        if _LOCAL_EMBED_FN is None and (time.time() - _MODE_CENTROID_CACHE["last_fail_ts"]) < 20.0:
            return None

    ordered: List[str] = []
    slices: List[tuple[str, int, int]] = []
    idx = 0
    for m_key in ("casual", "readonly_qa", "action_command"):
        utts = _MODE_PROTOTYPE_UTTERANCES[m_key]
        ordered.extend(utts)
        slices.append((m_key, idx, idx + len(utts)))
        idx += len(utts)

    try:
        vecs = _call_rag_embed(ordered, mode="passage", timeout_sec=1.5)
        centroids: Dict[str, List[float]] = {}
        dim = len(vecs[0]) if vecs else 384
        for m_key, start, end in slices:
            acc = [0.0] * dim
            for v in vecs[start:end]:
                for j, val in enumerate(v):
                    acc[j] += float(val)
            centroids[m_key] = _l2_normalize(acc)
        with _CACHE_LOCK:
            _MODE_CENTROID_CACHE["centroids"] = centroids
            _MODE_CENTROID_CACHE["last_fail_ts"] = 0.0
        return centroids
    except Exception as exc:
        logger.debug("[CopilotRouter] Mode centroid warm-up skipped/offline: %s", exc)
        with _CACHE_LOCK:
            _MODE_CENTROID_CACHE["last_fail_ts"] = time.time()
        return None


def classify_execution_mode(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    has_attachments: bool = False,
) -> Dict[str, Any]:
    """
    Phân loại ngữ nghĩa 3 lớp bằng ONNX E5 (`casual` | `readonly_qa` | `action_command`),
    áp dụng chốt chặn an toàn cho câu ghép hành động (vd: "làm bài thơ rồi đăng diễn đàn")
    và nguyên tắc Fail-Open: khi mơ hồ hoặc lệnh ngắn nối ngữ cảnh thì trả `action_command`.
    """
    clean_msg = re.sub(r"\s+", " ", (message or "")).strip()
    if not clean_msg or has_attachments:
        return {
            "mode": "action_command",
            "casualScore": 0.0,
            "qaScore": 0.0,
            "actionScore": 1.0,
            "margin": -1.0,
            "source": "fail_open",
        }

    is_howto_qa = bool(
        re.search(r"(?:^\s*(?:làm\s*sao|cách\s*(?:nào|để)?|hướng\s*dẫn)|(?:như\s*thế\s*nào|bằng\s*cách\s*nào)\s*\??\s*$)", clean_msg, re.IGNORECASE)
    )
    has_compound_or_imperative = not is_howto_qa and bool(
        _CLEAR_IMPERATIVE_ACTION_RE.search(clean_msg) or _COMPOUND_ACTION_GUARD_RE.search(clean_msg)
    )

    onnx_pred = _predict_via_onnx_router(
        clean_msg,
        current_screen=None,
        history=history,
        has_attachments=has_attachments,
        wait_for_screened_caller=True,
    )
    if onnx_pred and onnx_pred.get("mode") in ("casual", "readonly_qa", "action_command"):
        m_probs = onnx_pred.get("modeProbs") or {}
        casual_score = float(m_probs.get("casual", 0.0))
        qa_score = float(m_probs.get("readonly_qa", 0.0))
        action_score = float(m_probs.get("action_command", 0.0))
        # Pure model decision: do NOT override ONNX Router with regex crutches
        chosen_mode = str(onnx_pred["mode"])
        return {
            "mode": chosen_mode,
            "casualScore": casual_score,
            "qaScore": qa_score,
            "actionScore": action_score,
            "margin": round(qa_score - action_score, 5),
            "escalated": bool(onnx_pred.get("escalated")),
            "source": "onnx_router_int8",
        }

    mode_centroids = _get_mode_centroids()
    if mode_centroids is not None and all(k in mode_centroids for k in ("casual", "readonly_qa", "action_command")):
        try:
            q_txt = _build_router_query_text(clean_msg, history=history)
            q_vec = _l2_normalize(_call_rag_embed([q_txt], mode="query", timeout_sec=0.45)[0])
            casual_score = round(_cosine(q_vec, mode_centroids["casual"]), 5)
            qa_score = round(_cosine(q_vec, mode_centroids["readonly_qa"]), 5)
            action_score = round(_cosine(q_vec, mode_centroids["action_command"]), 5)
            margin_qa_act = round(qa_score - action_score, 5)
            margin_cas_other = round(casual_score - max(qa_score, action_score), 5)

            has_domain_or_action = bool(_DOMAIN_OR_ACTION_GUARD_RE.search(clean_msg))
            is_short_followup = (
                len(clean_msg) <= 22
                and "?" not in clean_msg
                and not _CLEAR_READONLY_QA_RE.search(clean_msg)
                and not (_CLEAR_CASUAL_SAFEGUARD_RE.search(clean_msg) and not has_domain_or_action)
            )

            # Câu ghép/mệnh lệnh tường minh luôn ưu tiên action_command (giữ nguyên điểm ONNX thực tế trong metadata)
            if has_compound_or_imperative:
                return {
                    "mode": "action_command",
                    "casualScore": casual_score,
                    "qaScore": qa_score,
                    "actionScore": action_score,
                    "margin": margin_qa_act,
                    "source": "onnx_e5" if action_score >= max(casual_score, qa_score) else "imperative_guard",
                }

            if not has_domain_or_action and not is_short_followup and (
                margin_cas_other >= 0.015 or (_CLEAR_CASUAL_SAFEGUARD_RE.search(clean_msg) and margin_cas_other >= -0.01)
            ):
                return {
                    "mode": "casual",
                    "casualScore": casual_score,
                    "qaScore": qa_score,
                    "actionScore": action_score,
                    "margin": margin_cas_other,
                    "source": "onnx_e5",
                }

            if (margin_qa_act >= 0.012 or (_CLEAR_READONLY_QA_RE.search(clean_msg) and margin_qa_act >= -0.015)) and not is_short_followup and qa_score >= casual_score:
                return {
                    "mode": "readonly_qa",
                    "casualScore": casual_score,
                    "qaScore": qa_score,
                    "actionScore": action_score,
                    "margin": margin_qa_act,
                    "source": "onnx_e5",
                }

            return {
                "mode": "action_command",
                "casualScore": casual_score,
                "qaScore": qa_score,
                "actionScore": action_score,
                "margin": margin_qa_act,
                "source": "onnx_e5",
            }
        except Exception as exc:
            logger.debug("[CopilotRouter] Mode classify fallback: %s", exc)

    if has_compound_or_imperative:
        return {
            "mode": "action_command",
            "casualScore": 0.0,
            "qaScore": 0.0,
            "actionScore": 1.0,
            "margin": -1.0,
            "source": "imperative_guard",
        }

    if _CLEAR_CASUAL_SAFEGUARD_RE.search(clean_msg) and not _DOMAIN_OR_ACTION_GUARD_RE.search(clean_msg):
        return {
            "mode": "casual",
            "casualScore": 0.75,
            "qaScore": 0.15,
            "actionScore": 0.10,
            "margin": 0.60,
            "source": "offline_casual",
        }
    if _CLEAR_READONLY_QA_RE.search(clean_msg) and not _CLEAR_IMPERATIVE_ACTION_RE.search(clean_msg):
        return {
            "mode": "readonly_qa",
            "casualScore": 0.10,
            "qaScore": 0.65,
            "actionScore": 0.25,
            "margin": 0.40,
            "source": "offline_qa",
        }
    return {
        "mode": "action_command",
        "casualScore": 0.10,
        "qaScore": 0.35,
        "actionScore": 0.55,
        "margin": -0.20,
        "source": "offline_fail_open",
    }


def route_intent(
    message: str,
    current_screen: str = "dashboard",
    history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Phân luồng ý định đa miền cân bằng:
    - Trả về `domains` (1..3 miền), `allowed_tools` (hoặc None nếu fallback toàn bộ),
      `allowed_screens` (để lọc Tầng 1 Zone Map), và `route_mode` (`semantic_e5`, `lexical_only`, `fallback_all`).
    """
    raw_msg = (message or "").strip()
    if not raw_msg:
        return {
            "domains": list(DOMAINS),
            "allowed_tools": None,
            "allowed_screens": None,
            "route_mode": "fallback_all",
            "confidence": 0.0,
            "scores": {},
        }

    # Incident recovery -> giữ đủ toàn bộ công cụ an toàn
    if "[QUANTA_INCIDENT_RECOVERY]" in raw_msg:
        return {
            "domains": list(DOMAINS),
            "allowed_tools": None,
            "allowed_screens": None,
            "route_mode": "fallback_all",
            "confidence": 1.0,
            "scores": {},
        }

    onnx_pred = _predict_via_onnx_router(
        raw_msg,
        current_screen=current_screen,
        history=history,
        has_attachments=False,
        wait_for_screened_caller=False,
    )
    if onnx_pred and isinstance(onnx_pred.get("domains"), list) and onnx_pred["domains"]:
        raw_doms = [str(d) for d in onnx_pred["domains"]]
        expanded_doms: List[str] = []
        for d in raw_doms:
            for mapped_d in _ONNX_DOMAIN_BRIDGE.get(d, (d,)):
                if mapped_d in DOMAINS and mapped_d not in expanded_doms:
                    expanded_doms.append(mapped_d)
        scr_low = (current_screen or "").strip().lower()
        is_legacy_v31 = str(onnx_pred.get("version") or "").startswith("v3.1")
        if (scr_low in ("study_groups", "student_groups") or (is_legacy_v31 and "qgroup_forum" in raw_doms)) and "study_groups" not in expanded_doms:
            expanded_doms.append("study_groups")
        chosen = expanded_doms or ["general"]
        d_probs = onnx_pred.get("domainProbs") or {}
        predicted_tools = [_ONNX_TOOL_BRIDGE.get(str(t), str(t)) for t in (onnx_pred.get("predictedTools") or [])]
        raw_tool_probs = onnx_pred.get("toolProbs") or {}
        tool_probs = {_ONNX_TOOL_BRIDGE.get(str(k), str(k)): v for k, v in raw_tool_probs.items()}
        allowed_tools: Set[str] = set(CORE_TOOLS)
        allowed_screens: Set[str] = set()
        if scr_low:
            allowed_screens.add(scr_low)
        for dom in chosen[:3]:
            allowed_tools.update(DOMAIN_TOOLS.get(dom, ()))
            allowed_screens.update(DOMAIN_SCREENS.get(dom, ()))
        if "general" in chosen[:3]:
            allowed_screens = set()
        def _compat_prob(dom_key: str) -> float:
            if dom_key in d_probs:
                return float(d_probs[dom_key])
            if dom_key in ("qgroup", "forum"):
                return float(d_probs.get("qgroup_forum", 0.0))
            if dom_key == "general":
                return float(d_probs.get("general_admin", 0.0))
            return 0.0
        domain_probs_map = {d: round(_compat_prob(d), 5) for d in DOMAINS}
        top_p = max((_compat_prob(d) for d in chosen), default=0.5)
        return {
            "domains": chosen,
            "allowed_tools": sorted(allowed_tools),
            "allowed_screens": sorted(allowed_screens) if allowed_screens else None,
            "predicted_tools": predicted_tools,
            "tool_probs": tool_probs,
            "domain_probs": domain_probs_map,
            "mode": str(onnx_pred.get("mode") or ""),
            "mode_probs": dict(onnx_pred.get("modeProbs") or {}),
            "router_version": str(onnx_pred.get("version") or ""),
            "route_mode": "onnx_router_int8",
            "confidence": round(top_p, 4),
            "scores": domain_probs_map,
            "latencyMs": onnx_pred.get("latencyMs"),
        }

    query_text = _build_router_query_text(raw_msg, history=history)
    lex_hits: Dict[str, int] = {
        dom: len(pat.findall(query_text))
        for dom, pat in _DOMAIN_LEXICAL_PATTERNS.items()
    }
    screen_domain = SCREEN_TO_DOMAIN.get((current_screen or "").strip().lower(), "")

    centroids = _get_domain_centroids()
    sem_scores: Dict[str, float] = {}
    used_semantic = False

    if centroids is not None:
        try:
            q_vec = _l2_normalize(_call_rag_embed([query_text], mode="query", timeout_sec=0.45)[0])
            for dom in DOMAINS:
                sem_scores[dom] = _cosine(q_vec, centroids[dom])
            used_semantic = True
        except Exception as exc:
            logger.debug("[CopilotRouter] Query embed fallback to lexical: %s", exc)
            used_semantic = False

    raw_scores: Dict[str, float] = {}
    for dom in DOMAINS:
        base = sem_scores.get(dom, 0.5)
        lex_bonus = min(0.09, 0.045 * lex_hits[dom])
        raw_scores[dom] = base + lex_bonus

    raw_ranked = sorted(DOMAINS, key=lambda d: raw_scores[d], reverse=True)
    raw_spread = raw_scores[raw_ranked[0]] - raw_scores[raw_ranked[2]]

    if used_semantic and raw_spread < 0.012 and len(raw_msg.split()) > 4 and max(lex_hits.values()) == 0:
        return {
            "domains": list(DOMAINS),
            "allowed_tools": None,
            "allowed_screens": None,
            "route_mode": "fallback_all",
            "confidence": round(raw_spread, 4),
            "scores": {d: round(raw_scores[d], 5) for d in DOMAINS},
        }

    is_short_or_ambiguous = (len(raw_msg.split()) <= 4 and max(lex_hits.values()) == 0) or (raw_spread < 0.025)

    # Chỉ dùng màn hình hiện tại làm tie-breaker khi câu ngắn/mơ hồ; câu rõ ý để nội dung tự quyết định ~100%
    combined_scores: Dict[str, float] = {}
    for dom in DOMAINS:
        scr_bonus = 0.025 if (dom == screen_domain and is_short_or_ambiguous) else 0.0
        combined_scores[dom] = round(raw_scores[dom] + scr_bonus, 5)

    ranked = sorted(DOMAINS, key=lambda d: combined_scores[d], reverse=True)
    s1 = combined_scores[ranked[0]]
    s2 = combined_scores[ranked[1]]
    s_med = combined_scores[ranked[2]]
    spread = s1 - s_med

    if used_semantic:
        # Nếu E5 thấy cả 5 miền gần như ngang nhau -> trả đủ 30 tools để tránh cắt nhầm
        if spread < 0.015 and max(lex_hits.values()) == 0:
            return {
                "domains": list(DOMAINS),
                "allowed_tools": None,
                "allowed_screens": None,
                "route_mode": "fallback_all",
                "confidence": round(spread, 4),
                "scores": combined_scores,
            }
        chosen: List[str] = [ranked[0]]
        if (s1 - s2) <= max(0.022, 0.38 * spread):
            chosen.append(ranked[1])
        # Bổ sung miền nếu có tín hiệu từ khóa rõ ràng (ví dụ: lấy đề bước 4 + gửi sang Q-Group)
        for dom in ranked:
            if lex_hits[dom] > 0 and dom not in chosen and len(chosen) < 3:
                chosen.append(dom)
        route_mode = "semantic_e5"
    else:
        # Offline fallback: chỉ lọc khi từ khóa khớp đúng 1–2 miền; nếu 0 hoặc >=3 miền -> fallback đủ 30 tools
        active_lex = [dom for dom in ranked if lex_hits[dom] > 0]
        if not active_lex or len(active_lex) >= 3:
            return {
                "domains": list(DOMAINS),
                "allowed_tools": None,
                "allowed_screens": None,
                "route_mode": "fallback_all",
                "confidence": 0.0,
                "scores": combined_scores,
            }
        chosen = active_lex[:2]
        route_mode = "lexical_fallback"

    allowed_tools: Set[str] = set(CORE_TOOLS)
    allowed_screens: Set[str] = set()
    if current_screen:
        allowed_screens.add(str(current_screen).strip().lower())

    for dom in chosen:
        allowed_tools.update(DOMAIN_TOOLS.get(dom, ()))
        allowed_screens.update(DOMAIN_SCREENS.get(dom, ()))

    if "general" in chosen:
        allowed_screens = set()  # Empty set -> None => show full Tier 1 zone map when general/navigation active

    return {
        "domains": chosen,
        "allowed_tools": sorted(allowed_tools),
        "allowed_screens": sorted(allowed_screens) if allowed_screens else None,
        "route_mode": route_mode,
        "confidence": round(spread, 4),
        "scores": combined_scores,
    }
