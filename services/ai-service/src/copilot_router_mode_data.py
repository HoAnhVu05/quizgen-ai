# -*- coding: utf-8 -*-
"""Execution-mode prototypes, regex guards, and router text/math utilities."""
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


_ROUTER_HISTORY_MAX_GAP_SECONDS = 1800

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
