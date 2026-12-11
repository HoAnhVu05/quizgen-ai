# -*- coding: utf-8 -*-
"""
Balanced Semantic Intent Router (`copilot_router.py`) — Mức B Architecture Upgrade:
- Thay vì vote từ 1.508 nhãn nút lệch tầng, Router dùng 5 cụm nguyên mẫu CÂN BẰNG (~16 câu mẫu/miền)
  tính Cosine Similarity qua session ONNX `multilingual-e5-small` duy nhất của `rag-service (/embed)`.
- Kết hợp tín hiệu từ khóa (Lexical Guardrail), ngữ cảnh màn hình (`currentScreen`) và 2 lượt lịch sử gần nhất.
- Khi ngoại tuyến hoặc truy vấn mơ hồ (spread thấp), tự động kích hoạt chế độ Safe Fallback (giữ đủ 30 tools).
"""

from __future__ import annotations

import logging
import math
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Set

logger = logging.getLogger("quizgen.ai.router")

DOMAINS: tuple[str, ...] = (
    "docs_generate",
    "review_bank_export",
    "qgroup_forum",
    "billing_support",
    "general_admin",
)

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
    "qgroup_forum": {
        "get_qgroup_and_forum_summary",
        "lookup_qgroup_contacts",
        "search_system_lecturers",
        "list_friend_requests",
        "get_qgroup_messages",
        "list_forum_posts",
        "list_saved_exams",
    },
    "billing_support": {
        "get_user_plan_and_quota",
        "get_my_support_tickets",
        "prepare_support_ticket",
    },
    "general_admin": {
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
    "qgroup_forum": {"qgroup", "forum"},
    "billing_support": {"support", "login", "register"},
    "general_admin": {"dashboard", "admin"},
}

SCREEN_TO_DOMAIN: Dict[str, str] = {
    "upload": "docs_generate",
    "generate": "docs_generate",
    "review": "review_bank_export",
    "bank": "review_bank_export",
    "qgroup": "qgroup_forum",
    "forum": "qgroup_forum",
    "support": "billing_support",
    "dashboard": "general_admin",
    "admin": "general_admin",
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
    "qgroup_forum": [
        "Mở hội nhóm chuyên môn Q-Group để nhắn tin với đồng nghiệp",
        "Gửi tin nhắn vào phòng chat cho người bạn bè gần nhất",
        "Nhắn tin thông báo tới tất cả bạn bè và mọi nhóm trong Q-Group",
        "Gửi file đề thi Word hoặc PDF mới nhất sang Q-Group cho đồng nghiệp",
        "Gọi thoại Huddle trong nhóm Q-Group hoặc gọi 1-1 cho bạn bè",
        "Bật nút micro ghi âm tin nhắn thoại voice trong khung chat Q-Group",
        "Tìm bạn bè trong danh bạ hoặc tìm giảng viên toàn hệ thống để kết bạn",
        "Kiểm tra danh sách lời mời kết bạn và lời mời vào nhóm đang chờ",
        "Chấp nhận hoặc từ chối lời mời kết bạn vừa nhận được",
        "Tạo nhóm học thuật Q-Group mới cho bộ môn hoặc rời khỏi nhóm cũ",
        "Đọc lại các tin nhắn gần nhất trong cuộc trò chuyện Q-Group",
        "Mở diễn đàn học thuật và liệt kê các bài viết mới nhất",
        "Tìm bài đăng của tôi trên diễn đàn học thuật",
        "Đăng bài viết mới hoặc bài thơ lên diễn đàn",
        "Chỉnh sửa thêm nội dung vào bài viết diễn đàn vừa đăng",
        "Thả tim bình luận và chia sẻ bài viết diễn đàn cho đồng nghiệp",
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
        "Hướng dẫn lấy lại mật khẩu qua mã OTP email khi quên mật khẩu",
        "Hotline Zalo và email liên hệ đội ngũ hỗ trợ kỹ thuật QuizGen AI",
        "Kiểm tra quyền xuất QTI theo từng hạng gói tài khoản",
        "Tại sao hệ thống báo vượt hạn mức token hoặc lỗi thanh toán",
        "Mở tab tạo phiếu hỗ trợ và chọn mức độ ưu tiên khẩn cấp",
    ],
    "general_admin": [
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
    "qgroup_forum": re.compile(
        r"(?:q-?group|hội\s*nhóm|kết\s*bạn|\bkb\b|lời\s*mời|bạn\s*bè|gần\s*nhất|nhắn\s*tin|tin\s*nhắn|"
        r"gửi\s*(?:file\s*)?đề\s*cho|huddle|gọi\s*thoại|ghi\s*âm|thu\s*âm|\bvoice\b|\bmic\b|"
        r"diễn\s*đàn|forum|bài\s*(?:viết|đăng)|đăng\s*(?:bài|thơ)|sửa\s*bài|thả\s*tim|bình\s*luận|chia\s*sẻ\s*bài)",
        re.IGNORECASE,
    ),
    "billing_support": re.compile(
        r"(?:gói\s*cước|bảng\s*giá|pricing|nâng\s*cấp|\bpro\b|enterprise|vietqr|voucher|thanh\s*toán|"
        r"hạn\s*mức|\bquota\b|\btoken\b|hoàn\s*tiền|hỗ\s*trợ|\bsupport\b|ticket|phiếu|\bfaq\b|"
        r"mật\s*khẩu|quên\s*mật|avatar|ảnh\s*đại\s*diện|hồ\s*sơ|bảo\s*mật|zalo|hotline)",
        re.IGNORECASE,
    ),
    "general_admin": re.compile(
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
_LOCAL_EMBED_FN: Optional[Callable[[List[str], str], List[List[float]]]] = None


def set_local_embed_fn(fn: Optional[Callable[[List[str], str], List[List[float]]]]) -> None:
    """Tiêm hàm embed cục bộ (dùng cho test/benchmark không cần HTTP server) và xóa cache centroid."""
    global _LOCAL_EMBED_FN
    with _CACHE_LOCK:
        _LOCAL_EMBED_FN = fn
        _CENTROID_CACHE["centroids"] = None
        _CENTROID_CACHE["model"] = ""
        _CENTROID_CACHE["last_fail_ts"] = 0.0


def _l2_normalize(vec: Sequence[float]) -> List[float]:
    norm = math.sqrt(sum(float(x) * float(x) for x in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [float(x) / norm for x in vec]


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(float(x) * float(y) for x, y in zip(a, b))


def _call_rag_embed(texts: List[str], mode: str = "query", timeout_sec: float = 1.2) -> List[List[float]]:
    with _CACHE_LOCK:
        local_fn = _LOCAL_EMBED_FN
    if local_fn is not None:
        return local_fn(texts, mode)

    import httpx

    rag_url = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
    with httpx.Client(timeout=timeout_sec) as client:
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
    if len(clean_msg) >= 65 or not history:
        return clean_msg
    prev_user_msgs: List[str] = []
    for item in reversed(history[-6:]):
        if isinstance(item, dict) and item.get("role") == "user":
            txt = re.sub(r"\s+", " ", str(item.get("content") or "")).strip()
            if txt and txt != clean_msg:
                prev_user_msgs.append(txt[:140])
                if len(prev_user_msgs) >= 1:
                    break
    if prev_user_msgs:
        return f"{clean_msg} | Ngữ cảnh trước: {prev_user_msgs[0]}"
    return clean_msg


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

    # Lệnh dài đa bước phức tạp hoặc incident recovery -> giữ đủ toàn bộ công cụ an toàn
    if "[QUANTA_INCIDENT_RECOVERY]" in raw_msg or len(raw_msg) > 420:
        return {
            "domains": list(DOMAINS),
            "allowed_tools": None,
            "allowed_screens": None,
            "route_mode": "fallback_all",
            "confidence": 1.0,
            "scores": {},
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

    combined_scores: Dict[str, float] = {}
    for dom in DOMAINS:
        base = sem_scores.get(dom, 0.5)
        lex_bonus = min(0.09, 0.045 * lex_hits[dom])
        scr_bonus = 0.025 if dom == screen_domain else 0.0
        combined_scores[dom] = round(base + lex_bonus + scr_bonus, 5)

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

    if "general_admin" in chosen:
        allowed_screens = set()  # Empty set -> None => show full Tier 1 zone map when general/navigation active

    return {
        "domains": chosen,
        "allowed_tools": sorted(allowed_tools),
        "allowed_screens": sorted(allowed_screens) if allowed_screens else None,
        "route_mode": route_mode,
        "confidence": round(spread, 4),
        "scores": combined_scores,
    }
