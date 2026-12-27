# -*- coding: utf-8 -*-
"""Constants, regexes, and time/path helpers for Quanta Observatory."""
from __future__ import annotations

import json
import os
import re
import threading
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import desc, text
from sqlalchemy.orm import Session

try:
    from .database import Base, engine as default_engine
    from .models import CopilotChatMessageDB, QuantaEpisodicMemoryDB, QuantaEvolutionReleaseDB, QuantaTurnTraceDB
    from .copilot_router import DOMAINS, SCREEN_TO_DOMAIN, _DOMAIN_LEXICAL_PATTERNS
    from .quanta_trace_auditor import audit_turn_advanced_signals, is_implicit_frustration_or_correction
except ImportError:
    from src.database import Base, engine as default_engine
    from src.models import CopilotChatMessageDB, QuantaEpisodicMemoryDB, QuantaEvolutionReleaseDB, QuantaTurnTraceDB
    from src.copilot_router import DOMAINS, SCREEN_TO_DOMAIN, _DOMAIN_LEXICAL_PATTERNS
    from src.quanta_trace_auditor import audit_turn_advanced_signals, is_implicit_frustration_or_correction


_FILE_PARENTS = Path(__file__).resolve().parents
REPO_ROOT = _FILE_PARENTS[3] if len(_FILE_PARENTS) > 3 else _FILE_PARENTS[-1]
_EVO_CANDIDATES = [
    REPO_ROOT / "docs" / "quanta_evolution",
    Path(__file__).resolve().parents[1] / "docs" / "quanta_evolution",
]

_SCHEMA_READY = False
_BACKFILL_LOCK = threading.Lock()

_HIST_QUOTA_429_RE = re.compile(
    r"(?:429|RESOURCE_EXHAUSTED|hệ\s*thống\s*AI\s*đang\s*quá\s*tải|vượt\s*quá\s*giới\s*hạn\s*gọi\s*AI|"
    r"chạm\s*ngưỡng\s*quota\s*gemini|tạm\s*quá\s*tải\s*\(429\))",
    re.IGNORECASE,
)
_HIST_INCIDENT_RE = re.compile(
    r"(?:Lỗi\s*kết\s*nối\s*\(\d{3}\)|Service\s*Unavailable|Temporary\s*failure\s*in\s*name\s*resolution|"
    r"Quanta\s*thấy\s*có\s*sự\s*cố)",
    re.IGNORECASE,
)
_HIST_UI_MISS_RE = re.compile(
    r"(?:UI_ELEMENT_NOT_FOUND|INVALID_UI_TARGET|không\s*tìm\s*thấy\s*nút|không\s*xác\s*định\s*được\s*nút|"
    r"không\s*tìm\s*thấy\s*phần\s*tử\s*tương\s*tác)",
    re.IGNORECASE,
)
_HIST_TOOL_ERR_RE = re.compile(
    r"(?:500\s*Internal\s*Server\s*Error|404\s*Not\s*Found|Traceback\s*\(most\s*recent|"
    r"trả\s*về\s*mã\s*(?:400|404|500|502|503)|Không\s*thể\s*kết\s*nối\s*tới\s*dịch\s*vụ|"
    r"Chưa\s*truy\s*xuất\s*được\s*dữ\s*liệu)",
    re.IGNORECASE,
)
_HIST_RAW_LEAK_RE = re.compile(
    r"(?:data-testid=|```json\s*\{\s*\"actions\"|execute_virtual_hands|tool_code)",
    re.IGNORECASE,
)

_IMPLICIT_NEGATIVE_RE = re.compile(
    r"(?:vẫn\s*(?:bị\s*)?lỗi|còn\s*lỗi|nhầm\s*rồi|sai\s*rồi|không\s*phải\s*(?:cái\s*này|ý\s*này|nút\s*này)|"
    r"đâu\s*(?:có\s*)?thấy|chẳng\s*thấy|làm\s*lại\s*đi|chưa\s*được|chưa\s*xong|kỳ\s*vậy|lỗi\s*nữa\s*rồi|"
    r"bực\s*(?:nha|mình|quá|thật|ghê)|tào\s*lao|nói\s*(?:nhảm|gì\s*kỳ|linh\s*tinh)|"
    r"không\s*đúng\s*ý|trả\s*lời\s*(?:sai|bậy|nhầm)|bó\s*tay|chán\s*(?:thật|quá|ghê)|^thua\b)",
    re.IGNORECASE,
)
_IMPLICIT_POSITIVE_RE = re.compile(
    r"(?:(?:^(?:cảm\s*ơn|thanks?|ok|chuẩn\s*rồi|tốt\s*quá|được\s*rồi|ngon\s*rồi)\b)|tuyệt\s*vời)",
    re.IGNORECASE,
)
_FACTUAL_OR_ACTION_RE = re.compile(
    r"(?:bao\s*nhiêu|mấy\s*(?:cuốn|quyển|câu|bài|lời\s*mời)|liệt\s*kê|kiểm\s*tra|tìm|mở\s+|chuyển\s*(?:sang|tới)|"
    r"tạo\s*(?:đề|nhóm|phiếu)|sinh\s*(?:\d+\s*)?câu|xuất\s*(?:đề|word|pdf|qti)|gửi\s*(?:tin|đề|file)|xóa|sửa\s*bài)",
    re.IGNORECASE,
)
_HARD_TOOL_ERROR_RE = re.compile(
    r"(?:^HTTP_[45]\d\d\b|SERVICE_UNAVAILABLE|OPENAPI_TOOL_NOT_FOUND|MISSING_PATH_PARAM|VARIABLE_BINDING_ERROR|TOOL_EXECUTION_FAILED)",
    re.IGNORECASE,
)
_PURE_CALENDAR_TIME_RE = re.compile(
    r"(?:hôm\s*nay|ngày\s*mai|ngày\s*kia|bây\s*giờ|mấy\s*giờ|ngày\s*bao\s*nhiêu|thứ\s*mấy|âm\s*lịch|tết)",
    re.IGNORECASE,
)
_SYSTEM_ENTITY_RE = re.compile(
    r"(?:đề\s*thi|câu\s*hỏi|giáo\s*trình|sách|tài\s*liệu|nhóm|bạn\s*bè|diễn\s*đàn|gói|quota|token|phiếu|ticket|lịch\s*thi|giao\s*đề)",
    re.IGNORECASE,
)

FAIL_CATEGORY_LABELS: Dict[str, str] = {
    "routing_miss": "Router chọn sai miền / lặp tool",
    "ui_lookup_miss": "Tìm sai nút / ID giao diện (UI Map)",
    "frontend_incident": "Bàn tay ảo bấm hụt trên Web (Incident Recovery)",
    "tool_error": "Lỗi công cụ / Dữ liệu DB không khớp",
    "quota_429": "Chạm giới hạn Quota Gemini (429)",
    "verifier_sanitized": "Verifier phải chặn rò mã / link bịa",
    "user_rejected": "Người dùng đánh giá Sai / Phản đối",
    "empty_tool_miss": "Quanta bỏ qua Read Tool cần thiết",
}

DOMAIN_LABELS: Dict[str, str] = {
    "docs_generate": "Giáo trình & Sinh đề (B1–B2)",
    "review_bank_export": "Review & Ngân hàng Đề (B3–B4)",
    "qgroup": "Hội nhóm Q-Group",
    "forum": "Diễn đàn Học thuật",
    "study_groups": "Lớp học tập & Giao bài SV",
    "qgroup_forum": "Hội nhóm Q-Group & Diễn đàn (v3.1)",
    "billing_support": "Gói cước, Hồ sơ & Hỗ trợ",
    "general": "Chung, Điều hướng & Tra cứu",
    "general_admin": "Chung, Điều hướng & Admin (v3.1)",
}


def _resolve_evo_dir() -> Optional[Path]:
    for cand in _EVO_CANDIDATES:
        if cand.is_dir():
            return cand
    return None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


_DOWN_NOTE_RE = re.compile(r"\s*\|\s*User bấm 👎[^|]*", re.IGNORECASE)
