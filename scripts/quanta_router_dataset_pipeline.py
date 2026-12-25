#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Quanta Router Gold Dataset Pipeline (Versioned in `services/ai-service/datasets/quanta_router/`).
Subcommands:
  - init-contract       : Sinh `routing_contract.json` chuẩn v3.3 (7 Domains / 23 Tools) từ `tools_catalog.py` & `quantaUIAddressMap.json`.
  - extract-db          : Rút trích & làm sạch từ `ai.quanta_turn_traces` + `ai.copilot_messages` (`--pg-container`, `--db-url`, `--from-jsonl`), tái tạo `historySnippet` (<=20m) & che PII.
  - generate-blind-sim  : Sinh câu giả lập user thật (Blind User Simulator — 100% mù tên tool/code) qua Gemini API Key Pool.
  - prepare-relabel     : Backup v3.1 (`*.v31_backup.jsonl`) bất biến & cắt toàn bộ `train_gold` + `holdout_test` (+ optional unseen DB) vào slices với `origSplit` / `origId`.
  - pool-debate-triage  : Chạy tranh luận 3-agent song song (hỗ trợ `--fresh`).
  - roundtable-adjudicate: Chạy 2B audit + Roundtable judge song song (hỗ trợ `--fresh`).
  - post-audit          : Hậu kiểm câu cụt / sai domain.
  - validate-merge      : Kiểm định v3.3 schema/tool/domain/readOnly, ONNX >= 0.945 dedup & merge cycle mới.
  - commit-relabel      : Xác thực bảo toàn 100% zero-leakage train<->holdout, kiểm ONNX E5 (`--require-onnx`) & ghi nguyên tử `train_gold`/`holdout_test`/`disputed_review`.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
AI_SRC_DIR = ROOT_DIR / "services" / "ai-service"
DATASET_DIR = AI_SRC_DIR / "datasets" / "quanta_router"
REPORTS_DIR = DATASET_DIR / "cycle_reports"

CONTRACT_PATH = DATASET_DIR / "routing_contract.json"
TRAIN_GOLD_PATH = DATASET_DIR / "train_gold.jsonl"
HOLDOUT_TEST_PATH = DATASET_DIR / "holdout_test.jsonl"
DISPUTED_PATH = DATASET_DIR / "disputed_review.jsonl"
TRAIN_V31_BACKUP_PATH = DATASET_DIR / "train_gold.v31_backup.jsonl"
HOLDOUT_V31_BACKUP_PATH = DATASET_DIR / "holdout_test.v31_backup.jsonl"

sys.path.insert(0, str(AI_SRC_DIR))

from src.quanta_v3.tools_catalog import V3_TOOLS, ALWAYS_CORE_TOOLS  # noqa: E402
from src.copilot_router import DOMAINS  # noqa: E402

SYSTEM_NOISE_PATTERNS = [
    re.compile(r"^\[phản\s*hồi\s*chủ\s*động", re.IGNORECASE),
    re.compile(r"\[QUANTA_INCIDENT_RECOVERY\]", re.IGNORECASE),
    re.compile(r"^(?:🛠️?\s*)?\[Tự\s*động\s*thức\s*giấc", re.IGNORECASE),
    re.compile(r"^Mình\s+vừa\s+gặp\s+sự\s+cố\s+trên\s+màn\s+hình\b", re.IGNORECASE),
    re.compile(r"E2E\s+(?:Sweep|Kênh\s+Vét\s+Cạn)\b.*\d{8,}", re.IGNORECASE),
    re.compile(r"ABC_KHONG_TON_TAI", re.IGNORECASE),
    re.compile(r"^(?:hủy|huỷ|xác\s*nhận)\s*thao\s*tác\s*:", re.IGNORECASE),
    re.compile(r"(?:\((?:lần|lượt)\s*\d+\)|#\d+|\(\d{1,3}\))\s*$", re.IGNORECASE),
    re.compile(r"^__.*__$"),
]

CONTEXTLESS_ACK_RE = re.compile(
    r"^(?:có|ok|oke|okay|ừ|uh|vâng|dạ|không|ko|k|hủy|huỷ|xong|rồi|đồng\s*ý)$",
    re.IGNORECASE,
)

BLIND_PERSONAS: List[Dict[str, str]] = [
    {
        "id": "vội_teencode",
        "desc": "Giảng viên bận rộn, nhắn cực ngắn, hay viết tắt (dc, ko, k, kb, fb, ib, ok) hoặc gõ thiếu dấu tiếng Việt.",
        "focus": "Điều hướng nhanh, nhắn đồng nghiệp, xóa/sửa bài, sinh nhanh câu hỏi, tắt/bật hiệu ứng hoặc thông báo.",
    },
    {
        "id": "chỉn_chu_học_thuật",
        "desc": "Giảng viên lịch sự, gọi Thầy/Cô hoặc em/Quanta, câu đầy đủ ngữ cảnh môn học/chương/mục tiêu sư phạm.",
        "focus": "Tìm giáo trình theo tên gián tiếp hoặc chủ đề, đọc trang sách, tóm tắt chương, quản lý giáo trình, sinh câu hỏi Bloom, duyệt & xuất Word/PDF/QTI.",
    },
    {
        "id": "hỏi_cách_dùng_và_lý_thuyết",
        "desc": "Người mới dùng web hoặc đang thắc mắc nghiệp vụ, hay hỏi 'làm sao để...', 'nút ... nằm ở đâu', 'gói này có hỗ trợ ... không'.",
        "focus": "Câu hỏi chỉ đọc (readonly_qa) — bao gồm tra cứu hồ sơ, gói cước, quota, lịch sử đơn hàng, danh sách phiếu hỗ trợ và kênh học tập.",
    },
    {
        "id": "chuỗi_đa_bước_và_nối_ý",
        "desc": "Người hay gộp 2 việc trong 1 câu ('làm bài thơ rồi đăng lên diễn đàn', 'tìm tài liệu ... rồi sinh 20 câu', 'sinh xong duyệt rồi xuất PDF') hoặc nối ý từ tin nhắn trước ('ok đăng đi', 'gửi cho Tân đi').",
        "focus": "Câu ghép hành động (có kèm historySnippet nếu câu ngắn thiếu chủ ngữ) và phân biệt Bước 2 đơn lẻ vs quy trình 4 bước.",
    },
    {
        "id": "chéo_màn_hình_và_thiếu_nội_dung",
        "desc": "Đang đứng ở một màn hình nhưng bất ngờ kêu thao tác ở màn hình khác, hoặc ra lệnh cộc lốc thiếu nội dung ('bình luận đi', 'đăng bài giúp tôi', 'xóa bài này').",
        "focus": "Thử khả năng không bị màn hình hiện tại kéo nhầm và phân biệt Q-Group đồng nghiệp vs Kênh/Lớp học tập sinh viên.",
    },
    {
        "id": "hỗ_trợ_gói_cước_lớp_học_tập_và_tán_gẫu",
        "desc": "Giảng viên hỏi hoặc báo lỗi thanh toán VietQR, voucher, đổi mật khẩu, thu hồi đăng nhập, quản lý lớp học tập sinh viên (giao đề, duyệt SV, thông báo, SEB), tra cứu thông tư Internet hoặc chào hỏi/tâm sự tự nhiên.",
        "focus": "Tán gẫu (casual), tra cứu web, hồ sơ/bảo mật, báo lỗi ticket, nâng cấp gói cước và điều hành Lớp học tập sinh viên.",
    },
]

_WEB_SURFACE_DESC = (
    "QuizGen AI là website hỗ trợ giảng viên đại học làm đề thi & dạy học, gồm 10 khu vực trên màn hình:\n"
    "1. Tổng quan (Dashboard) & Lối tắt mở YouTube/Facebook/TikTok, đổi hiệu ứng hạt nền.\n"
    "2. Bước 1 - Kho Giáo trình: tải sách/PDF/Word cá nhân, xem Thư viện dùng chung của trường, xem trước sách, cập nhật tên/tác giả/môn, chia sẻ công khai/email, xóa tài liệu.\n"
    "3. Bước 2 - Sinh câu hỏi AI: chọn giáo trình, chọn chương, chỉnh tỉ lệ mức độ khó Bloom (Nhận biết/Thông hiểu/Vận dụng/Phân tích), ghi chú sư phạm, bấm tạo câu hỏi.\n"
    "4. Bước 3 - Duyệt & Biên tập đề: duyệt từng câu, từ chối, sửa câu hỏi/đáp án, duyệt tất cả, chuyển sang Bước 4.\n"
    "5. Bước 4 - Ngân hàng Đề thi: lọc câu hỏi, trộn mã đề, lưu đề, xem đề đã lưu, xóa đề, xuất file Word (.docx), PDF, QTI/ZIP hoặc gói khảo thí Bundle.\n"
    "6. Hội nhóm Q-Group (đồng nghiệp): tìm bạn bè/giảng viên, gửi/chấp nhận/hủy lời mời kết bạn, hủy kết bạn, tạo/tham gia/mời/rời/giải tán nhóm, nhắn tin 1-1/nhóm/hàng loạt, gửi đề thi, tắt thông báo, ghim hội thoại/tin nhắn, đánh dấu đã đọc, xóa lịch sử chat, gọi thoại Huddle, ghi âm.\n"
    "7. Diễn đàn Học thuật: xem bài viết, đăng bài mới, sửa bài, xóa bài, thả tim, bình luận, xóa bình luận, chia sẻ bài sang Q-Group.\n"
    "8. Hỗ trợ & Tài khoản & Gói cước: FAQ, xem/tạo phiếu hỗ trợ, xem hồ sơ cá nhân, gói Free/Pro/Enterprise, lượt/token còn lại, voucher, đơn VietQR, sửa hồ sơ/SĐT/avatar, thu hồi đăng nhập thiết bị khác.\n"
    "9. Tìm kiếm thêm thông tin thực tế ngoài Internet (thông tư Bộ GD&ĐT, ngày âm lịch...) hoặc hỏi lý thuyết/tính năng web.\n"
    "10. Kênh / Lớp học tập sinh viên (Study Groups): xem danh sách lớp học tập, tạo/cập nhật/xóa/tham gia/rời lớp, mời đồng giảng viên, duyệt hoặc chấp nhận tất cả sinh viên, đăng thông báo, giao đề thi/bài luyện tập/thi thử từ ngân hàng đề, đóng/mở/xóa bài giao, xem cảnh báo SEB và bảng điểm."
)

FORBIDDEN_TECH_LEAK_RE = re.compile(
    r"\b(?:doc\.list|doc\.readPages|doc\.searchRag|doc\.manage|doc\.preview|doc\.delete|"
    r"exam\.list|exam\.generate|exam\.reviewAction|exam\.export|"
    r"qgroup\.findContacts|qgroup\.sendMessage|qgroup\.chatManage|qgroup\.group|qgroup\.friend|"
    r"qgroup\.setMute|qgroup\.setPin|qgroup\.membership|"
    r"forum\.listPosts|forum\.managePost|"
    r"studyGroup\.list|studyGroup\.manage|billing\.read|"
    r"support\.prepareTicket|account\.manage|payment\.manage|ui\.openView|web\.search|"
    r"readonly_qa|action_command|data-testid|quantaUIAddressMap|"
    r"openView|reviewAction|chatManage|studyGroup|prepareTicket|managePost|"
    r"findContacts|sendMessage|readPages|searchRag|listPosts)\b",
    re.IGNORECASE,
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_VN_PHONE_RE = re.compile(r"(?<!\d)(?:\+84|0)(?:3|5|7|8|9)(?:\d{8}|\d{2}[\s.-]\d{3}[\s.-]\d{3})(?!\d)")
_TOKEN_LEAK_RE = re.compile(
    r"\b(?:Bearer\s+[A-Za-z0-9._-]{16,}|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|"
    r"AIza[0-9A-Za-z_-]{20,}|sk-[A-Za-z0-9_-]{16,})\b"
)
_SYNTHETIC_EMAIL_DOMAINS = {"edu.vn", "example.com", "example.edu.vn", "quizgen.local", "test.local"}


def _norm_q(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip()).lower()


def _qid(q: str, screen: str = "", hist: str = "") -> str:
    raw = f"{_norm_q(q)}||{screen.strip().lower()}||{_norm_q(hist)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _mask_pii(text: str, *, enabled: bool = True) -> Tuple[str, bool]:
    """Che PII (email cá nhân, SĐT VN, token/JWT) mà vẫn giữ nguyên tên người Việt tự nhiên."""
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if not cleaned or not enabled:
        return cleaned, False
    had_token_dump = False
    if _TOKEN_LEAK_RE.search(cleaned):
        masked_tok = _TOKEN_LEAK_RE.sub("<TOKEN>", cleaned).strip()
        non_tok_words = [w for w in masked_tok.replace("<TOKEN>", "").split() if len(w) > 1]
        if len(non_tok_words) < 2:
            had_token_dump = True
        cleaned = masked_tok
    cleaned = _VN_PHONE_RE.sub("0901234567", cleaned)

    def _repl_email(m: re.Match[str]) -> str:
        dom = (m.group(1) or "").strip().lower()
        return m.group(0) if dom in _SYNTHETIC_EMAIL_DOMAINS else "giangvien@edu.vn"

    cleaned = _EMAIL_RE.sub(_repl_email, cleaned)
    return cleaned, had_token_dump


def _parse_iso_ts(raw_val: Any) -> Optional[datetime]:
    if isinstance(raw_val, datetime):
        return raw_val.astimezone(timezone.utc).replace(tzinfo=None) if raw_val.tzinfo else raw_val
    txt = str(raw_val or "").strip()
    if not txt:
        return None
    try:
        dt = datetime.fromisoformat(txt.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        return None


def _parse_json_field(val: Any, default: Any) -> Any:
    if isinstance(val, type(default)):
        return val
    if isinstance(val, str) and val.strip():
        try:
            parsed = json.loads(val)
            if isinstance(parsed, type(default)):
                return parsed
        except Exception:
            pass
    return default


def _write_jsonl_atomic(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".jsonl.tmp")
    content = "\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + ("\n" if rows else "")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        return []
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                items.append(obj)
        except Exception:
            continue
    return items


def _load_gemini_keys() -> List[str]:
    keys: List[str] = []
    env_path = ROOT_DIR / ".env"
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            if k.strip() in ("GEMINI_API_KEYS", "GEMINI_API_KEY") and v.strip():
                for item in v.strip().strip('"').strip("'").split(","):
                    if item.strip() and item.strip() not in keys:
                        keys.append(item.strip())
    for k in (os.getenv("GEMINI_API_KEYS", ""), os.getenv("GEMINI_API_KEY", "")):
        for item in k.split(","):
            if item.strip() and item.strip() not in keys:
                keys.append(item.strip())
    if not keys:
        try:
            out = subprocess.check_output(
                ["docker", "exec", "quizgen-ai-service", "python", "-c",
                 "import os; print(os.getenv('GEMINI_API_KEYS') or os.getenv('GEMINI_API_KEY') or '')"],
                text=True,
                timeout=8,
            ).strip()
            for item in out.split(","):
                if item.strip() and item.strip() not in keys:
                    keys.append(item.strip())
        except Exception:
            pass
    return keys


def cmd_init_contract() -> None:
    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    ui_map_path = ROOT_DIR / "src" / "config" / "quantaUIAddressMap.json"
    ui_map = json.loads(ui_map_path.read_text(encoding="utf-8"))
    zones = ui_map.get("zones", {})
    lecturer_zones: Dict[str, Dict[str, Any]] = {}
    for z_id, z_val in sorted(zones.items()):
        if not isinstance(z_val, dict):
            continue
        if z_val.get("screen") in ("admin_portal", "student_portal", "login", "register") or z_id.startswith(("admin.", "student.")):
            continue
        lecturer_zones[z_id] = {
            "screen": z_val.get("screen", ""),
            "parentZone": z_val.get("parentZone"),
        }

    tools_spec: Dict[str, Dict[str, Any]] = {}
    for t_name, spec in V3_TOOLS.items():
        tools_spec[t_name] = {
            "readOnly": bool(spec.get("readOnly")),
            "domains": list(spec.get("domains") or []),
            "description": str(spec.get("description") or ""),
        }

    contract = {
        "version": "3.3.0",
        "scope": "QuizGen AI Lecturer Portal & Quanta v3.3 Router (7 Domains / 23 Tools)",
        "modes": {
            "casual": "Chào hỏi, cảm ơn, tạm biệt, tâm sự xã giao thuần túy hoặc hỏi sáng tác/giải trí KHÔNG liên quan chức năng web (luôn domains=['general'], tools=[]).",
            "readonly_qa": "Hỏi đáp kiến thức học thuật/sách, đọc mục lục/trang, thống kê/tra cứu chỉ đọc (gồm billing.read, studyGroup.list), hỏi cách dùng ('làm sao...', 'nút X ở đâu'), hoặc tra Internet (web.search). MỌI tool trong readonly_qa PHẢI có readOnly=true; mọi kế hoạch có lookup + write PHẢI mang mode='action_command'.",
            "action_command": "Ra lệnh thực thi hành động, điều hướng/mở giao diện (ui.openView), hoặc kế hoạch đa bước gồm lookup + write (kể cả câu thiếu tham số cần clarify ở Phase 1 hoặc thao tác nguy hiểm cần Confirm Gate ở Phase 2).",
        },
        "domains": list(DOMAINS),
        "tools": tools_spec,
        "coreToolsAlwaysAvailable": sorted(ALWAYS_CORE_TOOLS),
        "lecturerScreens": sorted({z["screen"] for z in lecturer_zones.values() if z.get("screen")}),
        "lecturerZones": lecturer_zones,
        "boundaryRules": [
            "R1_SPEC_OVER_BUG: Gán nhãn theo đúng hợp đồng v3.3 (7 miền, 23 tools), KHÔNG dùng tên miền cũ (`qgroup_forum`, `general_admin`) hay tool cũ (`qgroup.setMute`).",
            "R2_HOWTO_VS_ACTION: Câu hỏi 'làm sao để...', 'cách nào...', 'nút X ở đâu', 'hệ thống có hỗ trợ Y không' -> ALWAYS mode='readonly_qa' + `doc.searchRag` (kèm domain `'general'` để đảm bảo tool-domain closure), KHÔNG gán `action_command` hay `ui.openView`.",
            "R3_READ_BEFORE_WRITE: Lệnh sửa/xóa/nhắn/giao bài trên đối tượng nêu tên chưa có sẵn ID (sách, đề thi, bạn bè/nhóm Q-Group, bài diễn đàn, lớp học tập — KỂ CẢ khi `historySnippet` chỉ nhắc tên) PHẢI gồm lookup tool (`doc.list`, `exam.list`, `qgroup.findContacts`, `forum.listPosts`, `studyGroup.list`) đi cùng write tool và mang `mode='action_command'`.",
            "R4_STEP2_VS_4STEPS: Sinh N câu / tạo đề / chỉnh tỉ lệ Bloom ở Bước 2 -> `['doc.list', 'exam.generate']` (+ `'doc.searchRag'` nếu tìm theo chủ đề). Khi user yêu cầu đủ 4 bước / duyệt & xuất HOẶC sinh kèm xuất/tải/lưu file (PDF, DOCX, QTI, bundle) -> thêm `'exam.reviewAction'` + `'exam.export'` (kèm domain `'review_bank_export'`).",
            "R5_CLARIFY_STAYS_ACTION: Lệnh hành động nhưng thiếu tham số bắt buộc (vd 'bình luận đi', 'đăng bài giúp tôi', 'nhắn cho Tân', 'giao bài đi') -> vẫn gán `mode='action_command'` + tool đích để Phase 1 trả clarify.",
            "R6_CONTENT_DOMINATES_SCREEN: Nếu câu nêu rõ đích (vd đang ở 'upload' nhưng kêu 'mở diễn đàn đăng bài' hoặc 'tạo lớp học tập'), `domains`/`tools` phải phản ánh nội dung câu, KHÔNG bị `currentScreen` kéo lệch.",
            "R7_SHORT_FOLLOWUP_HISTORY: Câu ngắn nối ngữ cảnh ('đăng đi', 'gửi cho anh ấy', 'xuất file đi') phải bám sát `historySnippet` và đặt `needsHistory=true`.",
            "R8_V33_ATOMIC_VS_UI_ONLY: Quản lý giáo trình (`preview | update | share | share_email | delete`) dùng `doc.manage`; chat Q-Group (`mute | pin | clear_messages | mark_read | pin_message`) dùng `qgroup.chatManage`; nhóm Q-Group (`create | join | invite_member | leave | disband | update | respond_join`) dùng `qgroup.group`; kết bạn (`send_request | respond_request | cancel_request | unfriend`) dùng `qgroup.friend`; chia sẻ bài Diễn đàn sang Q-Group BẮT BUỘC `forum.managePost` (KHÔNG dùng `qgroup.sendMessage`). Upload sách, mở Snipper, gọi Huddle/ghi âm Q-Group, bookmark/report diễn đàn, trộn mã đề/lưu đề UI Bước 4 (không xuất file), hoặc điều hướng tab thuần vẫn dùng `ui.openView`.",
            "R9_BILLING_READ_VS_WRITE: Phân biệt rõ: câu hỏi cách dùng / FAQ UI ('nút X ở đâu', 'làm sao dùng Y', 'hệ thống có hỗ trợ Z không') -> `mode='readonly_qa'` + `['doc.searchRag']` (`scope='system'`). Còn mọi câu tra cứu dữ liệu tài khoản/gói cước sống (hồ sơ, tùy chọn, bảng giá, gói đang dùng, lịch sử đơn, quota/token/lượt sinh AI còn lại, danh sách/chi tiết phiếu hỗ trợ) -> `mode='readonly_qa'` + `['billing.read']` (`domains=['billing_support']`, KHÔNG gán `payment.manage` hay `support.prepareTicket`!). Chỉ dùng `support.prepareTicket` khi user yêu cầu tạo/gửi phiếu hỗ trợ; `payment.manage` khi kiểm tra voucher/tạo/xác nhận/hủy đơn; `account.manage` khi cập nhật hồ sơ/tùy chọn/particles/thu hồi phiên.",
            "R10_QGROUP_VS_STUDY_GROUP: Hội nhóm đồng nghiệp, kết bạn giảng viên, nhắn tin/gọi Huddle Q-Group -> domain `'qgroup'` (`qgroup.*`). Kênh/Lớp học tập sinh viên, giao bài tập/thi thử, duyệt sinh viên, đăng thông báo lớp, cảnh báo SEB, bảng điểm -> domain `'study_groups'` (`studyGroup.list`, `studyGroup.manage`, kèm `exam.list` khi giao đề theo tên).",
            "R11_NO_DOMAIN_SPRAWL: Chỉ gắn các domain thực sự cần thiết. KHÔNG gắn thừa `'general'` cho `['billing.read']` hoặc `['account.manage']` khi đã có `'billing_support'` (trừ khi thực sự gọi kèm `doc.searchRag`/`web.search`/`doc.list`/`exam.list`). Một bước `ui.openView` đơn lẻ không gắn `>= 4` domains cùng lúc.",
        ],
        "canonicalActionToToolMatrix": {
            "sinh_cau_hoi_bloom_buoc_2": ["doc.list", "doc.searchRag", "exam.generate"],
            "doc_muc_luc_hoac_trang_sach": ["doc.list", "doc.readPages"],
            "xem_sua_chia_se_xoa_giao_trinh": ["doc.list", "doc.manage"],
            "duyet_tu_choi_sua_chuyen_buoc_3": ["exam.reviewAction"],
            "xuat_file_hoac_de_da_luu_buoc_4": ["exam.list", "exam.export"],
            "thao_tac_ui_upload_snipper_tron_ma_de_huddle_ghi_am": ["ui.openView"],
            "tim_ban_be_nhom_qgroup_hoac_giang_vien": ["qgroup.findContacts"],
            "nhan_tin_poll_hoac_gui_file_de_qgroup": ["qgroup.findContacts", "qgroup.sendMessage"],
            "tat_mo_thong_bao_ghim_da_doc_xoa_tin_nhan_qgroup": ["qgroup.findContacts", "qgroup.chatManage"],
            "tao_tham_gia_moi_roi_giai_tan_nhom_qgroup": ["qgroup.findContacts", "qgroup.group"],
            "ket_ban_phan_hoi_thu_hoi_huy_ket_ban_qgroup": ["qgroup.findContacts", "qgroup.friend"],
            "tim_xem_bai_viet_binh_luan_dien_dan": ["forum.listPosts"],
            "dang_sua_xoa_thich_binh_luan_dien_dan": ["forum.listPosts", "forum.managePost"],
            "chia_se_bai_viet_dien_dan_sang_qgroup": ["forum.listPosts", "qgroup.findContacts", "forum.managePost"],
            "xem_lop_hoc_tap_thanh_vien_bai_giao_diem_seb": ["studyGroup.list"],
            "tao_cap_nhat_xoa_duyet_sv_thong_bao_lop_hoc_tap": ["studyGroup.list", "studyGroup.manage"],
            "giao_de_thi_cho_lop_hoc_tap": ["exam.list", "studyGroup.list", "studyGroup.manage"],
            "tra_cuu_ho_so_goi_cuoc_quota_don_hang_phieu_ho_tro": ["billing.read"],
            "cap_nhat_ho_so_mat_khau_hieu_ung_hat_phien": ["account.manage"],
            "kiem_tra_voucher_tao_xac_nhan_huy_don_hang_vietqr": ["payment.manage"],
            "tao_gui_phieu_ho_tro_bao_loi": ["support.prepareTicket"],
            "tra_cuu_thong_tu_tin_tuc_ngay_thang_internet": ["web.search"],
            "hoi_cach_dung_tinh_nang_closed_world": ["doc.searchRag"],
            "chao_hoi_tam_su_thuan_tuy": [],
        },
        "consensusPolicy": {
            "minAgentVotesToFinalize": 3,
            "totalVotingAgents": 4,
            "requireRoundtableReinspectBelowVotes": True,
        },
    }

    CONTRACT_PATH.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for p in (TRAIN_GOLD_PATH, HOLDOUT_TEST_PATH, DISPUTED_PATH):
        if not p.exists():
            p.write_text("", encoding="utf-8")

    print(f"Initialized v3.3 contract: {len(tools_spec)} tools, {len(DOMAINS)} domains, {len(lecturer_zones)} lecturer zones -> {CONTRACT_PATH}")


def _query_postgres_via_container(pg_container: str, sql: str) -> List[Dict[str, Any]]:
    raw = subprocess.check_output(
        ["docker", "exec", pg_container, "psql", "-U", "quizgen", "-d", "quizgen_db", "-t", "-A", "-c", sql],
        text=True,
        encoding="utf-8",
        timeout=30,
    ).strip()
    return json.loads(raw) if raw and raw != "null" else []


def _query_postgres_via_url(db_url: str, sql: str) -> List[Dict[str, Any]]:
    try:
        from sqlalchemy import create_engine, text
        eng = create_engine(db_url)
        with eng.connect() as conn:
            row = conn.execute(text(sql)).fetchone()
            val = row[0] if row else None
            if isinstance(val, str):
                return json.loads(val) if val else []
            return list(val) if isinstance(val, list) else []
    except ImportError:
        import psycopg2
        with psycopg2.connect(db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                row = cur.fetchone()
                val = row[0] if row else None
                return json.loads(val) if isinstance(val, str) and val else (val if isinstance(val, list) else [])


def _reconstruct_copilot_history(msg_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Sắp xếp theo (user_id, created_at ASC, id ASC) và gắn `historySnippet` khi khoảng cách <= 20 phút."""
    by_user: Dict[str, List[Dict[str, Any]]] = {}
    for r in msg_rows:
        if not isinstance(r, dict):
            continue
        uid = str(r.get("user_id") or r.get("userId") or "").strip() or "_anon"
        by_user.setdefault(uid, []).append(r)

    user_turns: List[Dict[str, Any]] = []
    for uid, msgs in by_user.items():
        msgs.sort(key=lambda m: (_parse_iso_ts(m.get("created_at") or m.get("createdAt")) or datetime.min, str(m.get("id") or "")))
        last_turn_ts: Optional[datetime] = None
        last_user_txt = ""
        last_asst_txt = ""
        for m in msgs:
            role = str(m.get("role") or "").strip().lower()
            txt = re.sub(r"\s+", " ", str(m.get("content") or "")).strip()
            ts = _parse_iso_ts(m.get("created_at") or m.get("createdAt"))
            if not txt or any(pat.search(txt) for pat in SYSTEM_NOISE_PATTERNS):
                continue
            if role == "user":
                hist = ""
                if ts is not None and last_turn_ts is not None and 0 <= (ts - last_turn_ts).total_seconds() <= 1200:
                    if last_user_txt and last_asst_txt:
                        hist = f"{last_user_txt[:70]} | Quanta: {last_asst_txt[:60]}"[:140]
                    elif last_asst_txt:
                        hist = f"Quanta: {last_asst_txt[:130]}"[:140]
                    elif last_user_txt:
                        hist = last_user_txt[:140]
                user_turns.append({
                    "id": str(m.get("id") or ""),
                    "user_id": uid,
                    "user_query": txt,
                    "screen": str(m.get("screen") or "").strip().lower(),
                    "trace_id": str(m.get("trace_id") or m.get("traceId") or "").strip(),
                    "historySnippet": hist,
                    "created_at": str(m.get("created_at") or m.get("createdAt") or ""),
                })
                last_turn_ts = ts
                last_user_txt = txt
                last_asst_txt = ""
            elif role == "assistant":
                last_turn_ts = ts
                last_asst_txt = txt
    return user_turns


def cmd_extract_db(
    limit_sample: int,
    *,
    pg_container: str = "quizgen-postgres",
    db_url: str = "",
    from_jsonl: str = "",
    include_copilot_messages: bool = True,
    mask_pii: bool = True,
) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    trace_sql = """
    SELECT COALESCE(json_agg(row_to_json(t)), '[]'::json) FROM (
      SELECT id, user_id, COALESCE(screen, 'dashboard') AS screen, user_query,
             COALESCE(route_mode, '') AS route_mode, domains::text AS domains_json,
             called_tools::text AS called_tools_json, action_types::text AS action_types_json,
             verdict, created_at
      FROM ai.quanta_turn_traces
      WHERE LENGTH(TRIM(user_query)) >= 2
      ORDER BY created_at ASC, id ASC
    ) t;
    """
    msg_sql = """
    SELECT COALESCE(json_agg(row_to_json(m)), '[]'::json) FROM (
      SELECT id, user_id, role, content, screen, trace_id, created_at
      FROM ai.copilot_messages
      WHERE LENGTH(TRIM(content)) >= 2
      ORDER BY user_id ASC, created_at ASC, id ASC
    ) m;
    """

    trace_rows: List[Dict[str, Any]] = []
    msg_rows: List[Dict[str, Any]] = []
    if from_jsonl:
        raw_items = _read_jsonl(Path(from_jsonl))
        for it in raw_items:
            if "role" in it and "content" in it:
                msg_rows.append(it)
            elif "user_query" in it or "query" in it:
                if "user_query" not in it and "query" in it:
                    it = {**it, "user_query": it["query"]}
                trace_rows.append(it)
    elif db_url:
        trace_rows = _query_postgres_via_url(db_url, trace_sql)
        if include_copilot_messages:
            msg_rows = _query_postgres_via_url(db_url, msg_sql)
    else:
        trace_rows = _query_postgres_via_container(pg_container, trace_sql)
        if include_copilot_messages:
            msg_rows = _query_postgres_via_container(pg_container, msg_sql)

    traces_by_id: Dict[str, Dict[str, Any]] = {
        str(t.get("id") or ""): t for t in trace_rows if isinstance(t, dict) and t.get("id")
    }
    consumed_trace_ids: set[str] = set()
    raw_candidates: List[Dict[str, Any]] = []

    if include_copilot_messages and msg_rows:
        for ut in _reconstruct_copilot_history(msg_rows):
            tid = ut["trace_id"]
            tr = traces_by_id.get(tid) if tid else None
            if tr and tid:
                consumed_trace_ids.add(tid)
            tr_scr = str((tr or {}).get("screen") or "").strip().lower()
            msg_scr = str(ut.get("screen") or "").strip().lower()
            eff_scr = tr_scr if (not msg_scr or (msg_scr == "dashboard" and tr_scr and tr_scr != "dashboard")) else msg_scr
            raw_candidates.append({
                "source": "db_copilot_msg" if not tr else "db_trace",
                "traceId": tid or ut["id"],
                "query": ut["user_query"],
                "screen": eff_scr or "dashboard",
                "historySnippet": ut["historySnippet"],
                "trace": tr or {},
            })

    for tr in trace_rows:
        tid = str(tr.get("id") or "")
        if tid and tid in consumed_trace_ids:
            continue
        raw_candidates.append({
            "source": "db_trace",
            "traceId": tid,
            "query": str(tr.get("user_query") or ""),
            "screen": str(tr.get("screen") or "dashboard").strip().lower() or "dashboard",
            "historySnippet": str(tr.get("historySnippet") or ""),
            "trace": tr,
        })

    dedup_map: Dict[str, Dict[str, Any]] = {}
    skipped_noise = 0
    for c in raw_candidates:
        q_clean, had_tok_dump = _mask_pii(c["query"], enabled=mask_pii)
        hist_clean, _ = _mask_pii(c["historySnippet"], enabled=mask_pii)
        if (
            had_tok_dump
            or len(q_clean) < 2
            or any(pat.search(q_clean) for pat in SYSTEM_NOISE_PATTERNS)
            or FORBIDDEN_TECH_LEAK_RE.search(q_clean)
            or (CONTEXTLESS_ACK_RE.match(q_clean) and not hist_clean)
        ):
            skipped_noise += 1
            continue

        scr = str(c["screen"] or "dashboard").strip().lower() or "dashboard"
        qid = _qid(q_clean, scr, hist_clean)
        tr = c.get("trace") or {}
        doms = _parse_json_field(tr.get("domains_json") if "domains_json" in tr else tr.get("domains"), [])
        raw_ct = _parse_json_field(tr.get("called_tools_json") if "called_tools_json" in tr else tr.get("called_tools"), [])
        ctools = [t.get("name") if isinstance(t, dict) else t for t in raw_ct]
        verdict = str(tr.get("verdict") or "")

        if qid in dedup_map:
            dedup_map[qid]["dbHint"]["occurrences"] += 1
            if not dedup_map[qid]["dbHint"]["verdict"] and verdict:
                dedup_map[qid]["dbHint"]["verdict"] = verdict
            continue

        dedup_map[qid] = {
            "id": qid,
            "source": c["source"],
            "traceId": c["traceId"],
            "query": q_clean,
            "currentScreen": scr,
            "historySnippet": hist_clean,
            "dbHint": {
                "verdict": verdict or "UNKNOWN",
                "routeMode": tr.get("route_mode") or "",
                "domains": doms,
                "calledTools": [str(t) for t in ctools if t],
                "occurrences": 1,
            },
        }

    cleaned = list(dedup_map.values())
    out_all = REPORTS_DIR / "db_unique_pool.jsonl"
    _write_jsonl_atomic(out_all, cleaned)

    hard_rows = [x for x in cleaned if x["dbHint"]["verdict"] in ("FAIL", "SUSPECT")]
    pass_rows = [x for x in cleaned if x not in hard_rows]
    pass_rows.sort(key=lambda x: (-min(5, x["dbHint"]["occurrences"]), -int(bool(x["historySnippet"])), len(x["query"])))

    picked: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    hard_cap = min(len(hard_rows), max(15, limit_sample // 3))
    for item in hard_rows[:hard_cap]:
        seen_ids.add(item["id"])
        picked.append(item)
    for item in pass_rows:
        if len(picked) >= limit_sample:
            break
        if item["id"] not in seen_ids:
            seen_ids.add(item["id"])
            picked.append(item)

    sample_path = REPORTS_DIR / "cycle1_db_sample.jsonl"
    _write_jsonl_atomic(sample_path, picked)
    print(f"DB extracted: {len(cleaned)} unique clean queries (skipped {skipped_noise} noise, traces={len(trace_rows)}, msgs={len(msg_rows)}). Sample: {len(picked)} -> {sample_path}")


def _read_jsonl_existing_norms() -> set[str]:
    norms = set()
    for p in (TRAIN_GOLD_PATH, HOLDOUT_TEST_PATH, DISPUTED_PATH):
        for row in _read_jsonl(p):
            norms.add(_norm_q(row.get("query") or ""))
    return norms


_NATURAL_SCENARIO_BY_TOOL: Dict[str, str] = {
    "doc.list": "liệt kê hoặc tìm giáo trình cá nhân và dùng chung theo tên sách hoặc môn học",
    "doc.readPages": "đọc tóm tắt trang cụ thể (trang 10-20) hoặc xem mục lục các chương trong một giáo trình",
    "doc.searchRag": "hỏi nội dung học thuật trong giáo trình hoặc hỏi cách dùng tính năng, nút bấm trên web (readonly_qa)",
    "doc.manage": "ưu tiên SỬA thông tin tài liệu (đổi tên, tác giả, môn học, khoa, trường), CHIA SẺ công khai hoặc GỬI EMAIL giáo trình cho đồng nghiệp, cùng xem trước hoặc xóa giáo trình",
    "exam.list": "tìm lại đề thi đã lưu theo tên môn/gần đây, hoặc xem câu hỏi/đáp án chi tiết của một đề cũ",
    "exam.generate": "chỉnh tỷ lệ Bloom (Nhận biết/Thông hiểu/Vận dụng/Phân tích) hoặc sinh N câu hỏi từ sách/chương cụ thể",
    "exam.reviewAction": "chỉnh sửa, duyệt, từ chối câu hỏi ở Bước 3 hoặc đẩy bộ câu hỏi sang Bước 4",
    "exam.export": "xuất đề thi ra Word (.docx), PDF, QTI/ZIP hoặc gói khảo thí Bundle",
    "qgroup.findContacts": "tìm bạn bè, nhóm chat Q-Group, lời mời kết bạn đang chờ hoặc giảng viên hệ thống",
    "qgroup.sendMessage": "nhắn tin cho đồng nghiệp, gửi thông báo tới cả nhóm/bạn bè, hoặc gửi file đề thi vào Q-Group",
    "qgroup.chatManage": "tắt/bật thông báo, ghim/bỏ ghim hội thoại hoặc tin nhắn, đánh dấu đã đọc, xóa lịch sử chat Q-Group",
    "qgroup.group": "ưu tiên RỜI nhóm, GIẢI TÁN nhóm, MỜI thành viên vào nhóm, VÀO nhóm bằng mã code, DUYỆT/TỪ CHỐI yêu cầu xin vào nhóm, SỬA tên hoặc mô tả nhóm Q-Group (hạn chế câu tạo nhóm mới đơn giản)",
    "qgroup.friend": "cân bằng đều 4 hành động: gửi lời mời kết bạn, ĐỒNG Ý/TỪ CHỐI lời mời kết bạn, THU HỒI/HỦY lời mời đã gửi, và HỦY KẾT BẠN trên Q-Group",
    "forum.listPosts": "tìm hoặc xem các bài viết, bình luận gần đây trên diễn đàn học thuật",
    "forum.managePost": "đăng bài mới, sửa bài, xóa bài, xóa bình luận, thả tim hoặc chia sẻ bài viết diễn đàn sang Q-Group",
    "studyGroup.list": "xem danh sách lớp/kênh học tập sinh viên, thành viên, thông báo, bài tập đã giao, cảnh báo SEB và bảng điểm",
    "studyGroup.manage": "tập trung giao đề thi vào lớp (kèm tìm đề), đóng/mở hạn nộp bài, xóa bài tập đã giao, sửa/xóa lớp học tập, rời lớp, duyệt tất cả sinh viên, xóa/duyệt 1 sinh viên, gửi tin nhắn hoặc đăng thông báo lớp",
    "billing.read": "hỏi chỉ đọc về hồ sơ cá nhân, tùy chọn, bảng giá gói Pro/Enterprise, gói đang dùng, quota/lượt/token còn lại, lịch sử đơn hoặc danh sách/chi tiết phiếu hỗ trợ",
    "support.prepareTicket": "tạo phiếu hỗ trợ báo lỗi kỹ thuật mới hoặc phản hồi bổ sung thêm vào phiếu hỗ trợ đã gửi",
    "account.manage": "cập nhật họ tên/học hàm/trường/SĐT trong hồ sơ, đổi mật khẩu, thu hồi đăng nhập thiết bị khác, bật/tắt hiệu ứng hạt nền",
    "payment.manage": "kiểm tra mã giảm giá voucher, tạo đơn VietQR, xác nhận hoặc hủy đơn hàng thanh toán (tương phản rõ với billing.read)",
    "ui.openView": "điều hướng mở màn hình/tab, mở Snipper cắt ảnh, gọi Huddle/ghi âm Q-Group, trộn mã đề/lưu đề trên giao diện Bước 4",
    "web.search": "hỏi thông tư/quy chế mới của Bộ GD&ĐT, tin tức thi cử, ngày âm lịch/lễ hoặc kiến thức thời sự ngoài Internet",
    "casual": "chào hỏi đầu buổi, cảm ơn Quanta, hỏi tên/tâm sự tự nhiên hoặc xin bài thơ giải trí (không kêu đăng bài)",
}


def _build_underrepresented_blind_hints() -> str:
    existing = _read_jsonl(TRAIN_GOLD_PATH) + _read_jsonl(HOLDOUT_TEST_PATH)
    if not existing:
        return ""
    t_cnt = Counter(t for r in existing for t in (r.get("tools") or []))
    m_cnt = Counter(r.get("mode") for r in existing)
    ranked_tools = sorted(V3_TOOLS.keys(), key=lambda t: t_cnt.get(t, 0))[:8]
    hints = [_NATURAL_SCENARIO_BY_TOOL[t] for t in ranked_tools if t in _NATURAL_SCENARIO_BY_TOOL]
    if m_cnt.get("casual", 0) < max(45, len(existing) // 8):
        hints.append(
            "TĂNG MẠNH các câu tán gẫu tự nhiên (casual ~25% số câu): chào buổi sáng/tối, cảm ơn Quanta, hỏi tên/khả năng của Quanta, "
            "tâm sự mệt mỏi chấm bài, hoặc xin bài thơ/câu chúc ngày Nhà giáo (tuyệt đối KHÔNG kêu đăng lên diễn đàn)"
        )
    return "CÁC TÌNH HUỐNG CẦN ƯU TIÊN ĐAN XEN NHIỀU HƠN ĐỢT NÀY:\n- " + "\n- ".join(hints)


def _build_compact_contract_text() -> str:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    lines = [
        f"=== HỢP ĐỒNG ĐỊNH TUYẾN RÚT GỌN (QUANTA v{contract.get('version', '3.3.0')}) ===",
        "MODES: " + " | ".join(f"{k}: {v}" for k, v in contract["modes"].items()),
        "DOMAINS: " + ", ".join(contract["domains"]),
        "TOOLS (name | domains | ro | mô tả ngắn):",
    ]
    for t_name, spec in contract["tools"].items():
        short_desc = str(spec["description"]).split(". ")[0][:135]
        lines.append(f"- {t_name} | dom={spec['domains']} | ro={spec['readOnly']} | {short_desc}")
    lines.append("RULES:")
    for r in contract["boundaryRules"]:
        lines.append(f"- {r}")
    lines.append("CANONICAL MATRIX: " + json.dumps(contract["canonicalActionToToolMatrix"], ensure_ascii=False))
    lines.append("SCREENS: " + ", ".join(contract["lecturerScreens"]))
    lines.append("ZONES: " + ", ".join(sorted(contract["lecturerZones"].keys())))
    compact = "\n".join(lines) + "\n"
    (DATASET_DIR / "routing_contract_compact.txt").write_text(compact, encoding="utf-8")
    return compact


def cmd_generate_blind_sim(count: int, seed: int, output_name: Optional[str] = None) -> List[Dict[str, Any]]:
    from google import genai
    from google.genai import types

    keys = _load_gemini_keys()
    if not keys:
        raise RuntimeError("Khong tim thay GEMINI_API_KEYS trong .env hoac container.")

    screens = ["dashboard", "upload", "generate", "review", "bank", "qgroup", "forum", "support", "study_groups"]
    generated: List[Dict[str, Any]] = []
    seen_q = _read_jsonl_existing_norms()
    key_idx = seed % len(keys)
    priority_hints = _build_underrepresented_blind_hints()
    per_persona = max(12, math.ceil(count / len(BLIND_PERSONAS)))
    sub_batch_size = 28

    for p_idx, persona in enumerate(BLIND_PERSONAS):
        if len(generated) >= count:
            break
        target_for_p = min(per_persona + 4, count - len(generated) + 6)
        rounds_for_p = max(1, math.ceil(target_for_p / sub_batch_size))
        for r_idx in range(rounds_for_p):
            if len(generated) >= count:
                break
            need_n = min(sub_batch_size, max(8, target_for_p - r_idx * sub_batch_size))
            sys_inst = (
                "Bạn là BỘ GIẢ LẬP NGƯỜI DÙNG THẬT (Blind User Simulator) — đóng vai giảng viên đại học Việt Nam đang chat với trợ lý Quanta.\n"
                "TUYỆT ĐỐI KHÔNG dùng ngôn ngữ kỹ thuật lập trình hay tên hàm/ID code.\n"
                f"Bối cảnh sản phẩm người dùng nhìn thấy:\n{_WEB_SURFACE_DESC}\n{priority_hints}\n"
                'Xuất JSON object dạng {"items": [{"query": "...", "currentScreen": "...", "historySnippet": "...", "persona": "..."}]}.\n'
                "- `currentScreen` chọn ngẫu nhiên hợp lý trong: " + ", ".join(screens) + " (bao gồm cả tình huống đứng ở màn hình này nhưng kêu việc màn hình khác!).\n"
                '- `historySnippet` để chuỗi rỗng "" cho câu độc lập; BẮT BUỘC điền tóm tắt tin nhắn ngay trước (1 câu ngắn) nếu `query` là câu cụt/nối tiếp.\n'
                "- Câu văn phải đa dạng tự nhiên 100% như người thật gõ chat, không trùng lặp khuôn mẫu."
            )
            user_prompt = (
                f"Persona [{persona['id']}]: {persona['desc']}\n"
                f"Trọng tâm tình huống: {persona['focus']}\n"
                f"Hãy sinh đúng {need_n} câu yêu cầu thực tế khác nhau hoàn toàn (batch seed={seed}-{p_idx}-{r_idx})."
            )
            parsed_items: List[Dict[str, Any]] = []
            for attempt in range(len(keys)):
                api_key = keys[(key_idx + attempt) % len(keys)]
                try:
                    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=30000))
                    resp = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=user_prompt,
                        config=types.GenerateContentConfig(system_instruction=sys_inst, response_mime_type="application/json", temperature=0.95),
                    )
                    key_idx = (key_idx + attempt + 1) % len(keys)
                    parsed_items = list((json.loads(resp.text or "{}")).get("items") or [])
                    break
                except Exception as exc:
                    time.sleep(1.2 if ("429" in str(exc) or "quota" in str(exc).lower()) else 0.5)

            for it in parsed_items:
                if not isinstance(it, dict):
                    continue
                q = re.sub(r"\s+", " ", str(it.get("query") or "")).strip()
                if not q or len(q) < 2 or FORBIDDEN_TECH_LEAK_RE.search(q):
                    continue
                scr = str(it.get("currentScreen") or "dashboard").strip().lower()
                if scr not in screens:
                    scr = "dashboard"
                hist = re.sub(r"\s+", " ", str(it.get("historySnippet") or "")).strip()
                if len(q.split()) <= 2 and not hist and CONTEXTLESS_ACK_RE.match(q):
                    continue
                nq = _norm_q(q)
                if nq in seen_q:
                    continue
                seen_q.add(nq)
                generated.append({
                    "id": _qid(q, scr, hist), "source": "blind_sim", "persona": persona["id"],
                    "query": q, "currentScreen": scr, "historySnippet": hist,
                })
                if len(generated) >= count:
                    break

    out_path = REPORTS_DIR / (output_name or f"cycle{seed}_blind_sim.jsonl")
    _write_jsonl_atomic(out_path, generated)
    print(f"Blind simulator generated {len(generated)} clean realistic queries -> {out_path}")
    return generated


def _embed_via_rag(texts: List[str]) -> Optional[List[List[float]]]:
    if not texts:
        return []
    payload = json.dumps({"texts": texts, "mode": "query"}, ensure_ascii=False)
    try:
        out = subprocess.check_output(
            ["docker", "exec", "-i", "quizgen-ai-service", "python", "-c",
             "import sys, httpx; data=sys.stdin.read(); r=httpx.post('http://rag-service:8003/embed', content=data, headers={'Content-Type':'application/json'}, timeout=20.0); print(r.text)"],
            input=payload, text=True, encoding="utf-8", timeout=30,
        ).strip()
        obj = json.loads(out)
        vecs = obj.get("embeddings") or obj.get("vectors")
        if isinstance(vecs, list) and len(vecs) == len(texts):
            return vecs
    except Exception:
        pass
    try:
        import urllib.request
        base = (os.getenv("RAG_SERVICE_URL") or "http://127.0.0.1:8003").rstrip("/")
        req = urllib.request.Request(
            f"{base}/embed",
            data=payload.encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            obj = json.loads(resp.read().decode("utf-8"))
        vecs = obj.get("embeddings") or obj.get("vectors")
        if isinstance(vecs, list) and len(vecs) == len(texts):
            return vecs
    except Exception as exc:
        print(f"[WARN] ONNX embed skipped: {exc}", file=sys.stderr)
    return None


def _cosine(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def _compute_sim_matrix(vecs_a: List[List[float]], vecs_b: List[List[float]]) -> Any:
    """Tính ma trận Cosine Similarity (len(a) x len(b)) siêu nhanh bằng NumPy, fallback thuần Python nếu thiếu numpy."""
    if not vecs_a or not vecs_b:
        return []
    try:
        import numpy as np
        ma = np.asarray(vecs_a, dtype=np.float32)
        mb = np.asarray(vecs_b, dtype=np.float32)
        na = np.linalg.norm(ma, axis=1, keepdims=True)
        nb = np.linalg.norm(mb, axis=1, keepdims=True)
        na[na == 0] = 1.0
        nb[nb == 0] = 1.0
        return (ma / na) @ (mb / nb).T
    except ImportError:
        return [[_cosine(va, vb) for vb in vecs_b] for va in vecs_a]


def _high_sim_indices(sim_row: Any, threshold: float = 0.94) -> List[int]:
    if hasattr(sim_row, "nonzero"):
        return [int(idx) for idx in (sim_row >= threshold).nonzero()[0]]
    return [idx for idx, val in enumerate(sim_row) if val >= threshold]


_EXTERNAL_SOCIAL_SHORTCUT_RE = re.compile(r"\b(?:youtube|ytb|facebook|fb|tiktok|zalo)\b", re.IGNORECASE)


def _validate_v33_record(
    row: Dict[str, Any],
    contract: Dict[str, Any],
    valid_tools: set[str],
    valid_domains: set[str],
    valid_modes: set[str],
    valid_zones: set[str],
) -> Tuple[Dict[str, Any], List[str]]:
    """Kiểm định chuẩn v3.3 dùng chung cho `validate-merge` và `commit-relabel`."""
    from src.quanta_v3.ui_whitelist import strip_accents as _strip_acc

    verdict = str(row.get("verdict") or "").upper()
    votes_count = int(row.get("consensusVotes") or (4 if verdict in ("AGREED", "FIXED_BY_DEBATE", "ROUNDTABLE_AGREED") else 0))
    q = re.sub(r"\s+", " ", str(row.get("query") or "")).strip()
    scr = str(row.get("currentScreen") or "dashboard").strip().lower() or "dashboard"
    hist = str(row.get("historySnippet") or "").strip()
    mode = str(row.get("mode") or "").strip()
    domains = sorted({str(d).strip() for d in (row.get("domains") or []) if str(d).strip()})
    tools = [str(t).strip() for t in (row.get("tools") or []) if str(t).strip()]
    zones = [str(z).strip() for z in (row.get("targetZones") or []) if str(z).strip() and str(z).strip() in valid_zones]

    errs: List[str] = []
    if not q:
        errs.append("empty_query")
    if verdict == "REJECT_UNREALISTIC":
        errs.append("rejected_unrealistic")
    if verdict == "DISPUTED":
        errs.append("verdict_disputed")
    if votes_count < 3:
        errs.append(f"consensus_below_3_of_4({votes_count}/4)")
    if mode not in valid_modes:
        errs.append(f"invalid_mode={mode}")
    if not domains or any(d not in valid_domains for d in domains):
        errs.append(f"invalid_domains={domains}")
    if any(t not in valid_tools for t in tools):
        errs.append(f"invalid_tools={[t for t in tools if t not in valid_tools]}")
    if mode == "casual":
        if tools:
            errs.append(f"casual_must_have_empty_tools={tools}")
        if domains != ["general"]:
            errs.append(f"casual_must_use_general_domain={domains}")
    if mode == "readonly_qa":
        if not tools:
            errs.append("readonly_qa_missing_tools")
        non_ro = [t for t in tools if t in contract["tools"] and not contract["tools"][t].get("readOnly")]
        if non_ro:
            errs.append(f"readonly_qa_forbids_write_tools={non_ro}")
    if mode == "action_command":
        if not tools:
            errs.append("action_command_missing_tools")
        elif all(bool(contract["tools"].get(t, {}).get("readOnly")) for t in tools):
            errs.append("action_command_all_readonly_tools")
    if bool(row.get("needsHistory", False)) and not hist:
        errs.append("needs_history_missing_snippet")
    if any(pat.search(q) for pat in SYSTEM_NOISE_PATTERNS) or FORBIDDEN_TECH_LEAK_RE.search(q) or (CONTEXTLESS_ACK_RE.match(q) and not hist):
        errs.append("noise_or_leak_query")

    q_norm = _norm_q(q)
    q_ascii = _strip_acc(q)
    if tools == ["doc.list"] and any(k in q_ascii for k in ("tai sach", "tai giao trinh", "upload sach", "up giao trinh")):
        errs.append("doc_upload_missing_ui_openview")
    if tools == ["ui.openView"] and len(domains) >= 4:
        errs.append("ui_openview_domain_sprawl")
    if (
        len(domains) >= 2
        and "general" in domains
        and "billing_support" in domains
        and set(tools).issubset({"billing.read", "account.manage"})
    ):
        errs.append("redundant_general_drift")
    if (
        tools == ["ui.openView"]
        and domains == ["general"]
        and not _EXTERNAL_SOCIAL_SHORTCUT_RE.search(q_ascii)
        and any(
            k in q_ascii for k in (
                "tron de", "ma de", "buoc 2", "buoc 3", "buoc 4", "ngan hang de", "kho de",
                "giao trinh", "tai sach", "ho so", "trang ca nhan", "goi pro", "bang gia",
                "ho tro", "ticket", "dien dan", "forum", "q-group", "qgroup", "nhom chat",
                "kenh hoc tap", "lop hoc tap", "lop hoc", "sinh vien", "giao bai", "thi thu", "study group",
            )
        )
    ):
        errs.append("domain_drift_general")
    if mode == "readonly_qa" and any(t in ("support.prepareTicket", "payment.manage", "account.manage") for t in tools) and any(
        k in q_ascii for k in ("luot", "han muc", "quota", "token con", "bao nhieu token", "goi dang dung", "ticket", "phieu ho tro")
    ):
        errs.append("billing_readonly_must_use_billing_read")
    if "chia se" in q_ascii and any(k in q_ascii for k in ("bai viet", "bai dang", "bai hay", "bai nay")) and "qgroup.sendMessage" in tools:
        errs.append("forum_share_must_use_forum_managePost")

    for t in tools:
        if t == "ui.openView" or t not in contract["tools"]:
            continue
        t_doms = set(contract["tools"][t]["domains"])
        if not t_doms.intersection(domains):
            errs.append(f"tool {t} requires one of {sorted(t_doms)}, got domains={domains}")

    rec = {
        "id": row.get("origId") or row.get("id") or _qid(q, scr, hist),
        "cycle": row.get("cycle") or "",
        "source": row.get("origSource") or row.get("source") or "unknown",
        "query": q,
        "currentScreen": scr,
        "historySnippet": hist,
        "mode": mode,
        "domains": domains,
        "tools": tools,
        "targetZones": zones,
        "needsHistory": bool(row.get("needsHistory", False)),
        "isHardNegative": bool(row.get("isHardNegative", False)),
        "consensusVotes": votes_count,
        "debateSummary": row.get("debateSummary") or row.get("rationale") or "",
        "verdict": verdict or "AGREED",
    }
    return rec, errs


def cmd_validate_merge(input_path: Path, cycle_name: str, holdout_ratio: float) -> None:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    valid_tools, valid_domains = set(contract["tools"].keys()), set(contract["domains"])
    valid_modes, valid_zones = set(contract["modes"].keys()), set(contract["lecturerZones"].keys())

    candidates = _read_jsonl(input_path)
    existing_train = _read_jsonl(TRAIN_GOLD_PATH)
    existing_holdout = _read_jsonl(HOLDOUT_TEST_PATH)
    existing_disputed = _read_jsonl(DISPUTED_PATH)
    existing_keys = {_qid(x["query"], x.get("currentScreen", ""), x.get("historySnippet", "")) for x in existing_train + existing_holdout}
    existing_norms = {_norm_q(x["query"]): x for x in existing_train + existing_holdout}

    approved: List[Dict[str, Any]] = []
    disputed: List[Dict[str, Any]] = []
    schema_errors: List[str] = []

    for row in candidates:
        q = re.sub(r"\s+", " ", str(row.get("query") or "")).strip()
        if not q or str(row.get("verdict") or "").upper() == "REJECT_UNREALISTIC":
            continue
        if CONTEXTLESS_ACK_RE.match(q) and not str(row.get("historySnippet") or "").strip():
            continue
        rec, errs = _validate_v33_record({**row, "cycle": cycle_name}, contract, valid_tools, valid_domains, valid_modes, valid_zones)
        if errs:
            rec["validationIssues"] = errs
            disputed.append(rec)
            schema_errors.append(f"{rec['id']} ({q[:45]}): {errs}")
            continue
        if rec["id"] in existing_keys:
            continue
        nq = _norm_q(q)
        if nq in existing_norms:
            prev = existing_norms[nq]
            if prev.get("mode") != rec["mode"] or set(prev.get("tools", [])) != set(rec["tools"]):
                rec["validationIssues"] = [f"label_conflict_with_existing:{prev['id']}"]
                disputed.append(rec)
            continue
        existing_keys.add(rec["id"])
        existing_norms[nq] = rec
        approved.append(rec)

    dedup_dropped = consistency_flagged = 0
    existing_all = existing_train + existing_holdout
    if approved:
        vecs_existing: List[List[float]] = []
        if existing_all:
            for start in range(0, len(existing_all), 64):
                chunk_v = _embed_via_rag([x["query"] for x in existing_all[start : start + 64]])
                if chunk_v is None:
                    vecs_existing = []
                    break
                vecs_existing.extend(chunk_v)
        vecs_new: List[List[float]] = []
        for start in range(0, len(approved), 64):
            chunk_v = _embed_via_rag([x["query"] for x in approved[start : start + 64]])
            if chunk_v is None:
                vecs_new = []
                break
            vecs_new.extend(chunk_v)
        if vecs_new and len(vecs_new) == len(approved):
            sim_exist = _compute_sim_matrix(vecs_new, vecs_existing) if (existing_all and len(vecs_existing) == len(existing_all)) else None
            sim_self = _compute_sim_matrix(vecs_new, vecs_new)
            accepted_idxs: List[int] = []
            net_new: List[Dict[str, Any]] = []
            for i, item in enumerate(approved):
                is_dup, conflict_msg = False, None
                item_has_hist = bool(item.get("historySnippet"))
                if sim_exist is not None:
                    for j in _high_sim_indices(sim_exist[i], 0.94):
                        k_item = existing_all[j]
                        if item_has_hist != bool(k_item.get("historySnippet")):
                            continue
                        sim = float(sim_exist[i][j])
                        if sim >= 0.945:
                            is_dup = True
                            dedup_dropped += 1
                            break
                        if set(item["domains"]) == set(k_item["domains"]) and item["mode"] == k_item["mode"] and set(item["tools"]) != set(k_item["tools"]):
                            conflict_msg = f"onnx_label_inconsistency(sim={sim:.3f} vs '{k_item['query']}')"
                            break
                if not is_dup and not conflict_msg and accepted_idxs:
                    accepted_set = set(accepted_idxs)
                    for j in _high_sim_indices(sim_self[i], 0.94):
                        if j not in accepted_set:
                            continue
                        k_item = approved[j]
                        if item_has_hist != bool(k_item.get("historySnippet")):
                            continue
                        sim = float(sim_self[i][j])
                        if sim >= 0.945:
                            is_dup = True
                            dedup_dropped += 1
                            break
                        if set(item["domains"]) == set(k_item["domains"]) and item["mode"] == k_item["mode"] and set(item["tools"]) != set(k_item["tools"]):
                            conflict_msg = f"onnx_label_inconsistency(sim={sim:.3f} vs '{k_item['query']}')"
                            break
                if is_dup:
                    continue
                if conflict_msg:
                    consistency_flagged += 1
                    item["validationIssues"] = [conflict_msg]
                    disputed.append(item)
                    continue
                accepted_idxs.append(i)
                net_new.append(item)
            approved = net_new

    new_train, new_holdout = [], []
    for item in approved:
        bucket = int(hashlib.md5(item["id"].encode("utf-8")).hexdigest()[:4], 16) % 100
        (new_holdout if bucket < int(round(holdout_ratio * 100)) else new_train).append(item)

    _write_jsonl_atomic(TRAIN_GOLD_PATH, existing_train + new_train)
    _write_jsonl_atomic(HOLDOUT_TEST_PATH, existing_holdout + new_holdout)
    _write_jsonl_atomic(DISPUTED_PATH, existing_disputed + disputed)

    mode_cnt, dom_cnt, tool_cnt = Counter(x["mode"] for x in approved), Counter(d for x in approved for d in x["domains"]), Counter(t for x in approved for t in x["tools"])
    stats = {
        "cycle": cycle_name, "candidatesRead": len(candidates), "approvedNet": len(approved),
        "addedTrain": len(new_train), "addedHoldout": len(new_holdout), "disputedOrRejected": len(disputed),
        "onnxNearDupDropped": dedup_dropped, "onnxConsistencyFlagged": consistency_flagged, "schemaErrorsCount": len(schema_errors),
        "totals": {"trainGold": len(existing_train) + len(new_train), "holdoutTest": len(existing_holdout) + len(new_holdout), "disputed": len(existing_disputed) + len(disputed)},
        "modeDistribution": dict(mode_cnt), "domainDistribution": dict(dom_cnt),
        "toolDistribution": dict(tool_cnt.most_common()), "missingToolsInCycle": sorted(valid_tools - set(tool_cnt.keys())),
    }
    (REPORTS_DIR / f"{cycle_name}_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


def cmd_prepare_relabel(cycle_name: str, include_unseen_db: bool, num_slices: int, fresh: bool) -> None:
    """Sao lưu bất biến v3.1 & cắt toàn bộ train_gold + holdout_test (+ unseen DB) giữ nguyên `origSplit`/`origId`."""
    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    if TRAIN_GOLD_PATH.exists() and not TRAIN_V31_BACKUP_PATH.exists():
        shutil.copy2(TRAIN_GOLD_PATH, TRAIN_V31_BACKUP_PATH)
    if HOLDOUT_TEST_PATH.exists() and not HOLDOUT_V31_BACKUP_PATH.exists():
        shutil.copy2(HOLDOUT_TEST_PATH, HOLDOUT_V31_BACKUP_PATH)

    train_rows = _read_jsonl(TRAIN_V31_BACKUP_PATH if TRAIN_V31_BACKUP_PATH.exists() else TRAIN_GOLD_PATH)
    holdout_rows = _read_jsonl(HOLDOUT_V31_BACKUP_PATH if HOLDOUT_V31_BACKUP_PATH.exists() else HOLDOUT_TEST_PATH)

    combined: List[Dict[str, Any]] = []
    seen_norms: set[str] = set()
    for split_name, rows in (("train", train_rows), ("holdout", holdout_rows)):
        for r in rows:
            q = re.sub(r"\s+", " ", str(r.get("query") or "")).strip()
            seen_norms.add(_norm_q(q))
            combined.append({
                "id": str(r.get("id") or _qid(q, r.get("currentScreen", ""), r.get("historySnippet", ""))),
                "origId": str(r.get("id") or ""),
                "origSplit": split_name,
                "origSource": str(r.get("source") or ""),
                "origCycle": str(r.get("cycle") or ""),
                "source": str(r.get("source") or "relabel"),
                "query": q,
                "currentScreen": str(r.get("currentScreen") or "dashboard").strip().lower() or "dashboard",
                "historySnippet": str(r.get("historySnippet") or "").strip(),
            })

    unseen_added = 0
    if include_unseen_db:
        for r in _read_jsonl(REPORTS_DIR / "db_unique_pool.jsonl"):
            q = re.sub(r"\s+", " ", str(r.get("query") or "")).strip()
            hist = str(r.get("historySnippet") or "").strip()
            if not q or _norm_q(q) in seen_norms or (len(q.split()) <= 2 and not hist):
                continue
            seen_norms.add(_norm_q(q))
            combined.append({
                "id": str(r.get("id") or _qid(q, r.get("currentScreen", ""), hist)),
                "origId": str(r.get("id") or ""),
                "origSplit": "",
                "origSource": str(r.get("source") or "db_trace"),
                "origCycle": cycle_name,
                "source": str(r.get("source") or "db_trace"),
                "query": q,
                "currentScreen": str(r.get("currentScreen") or "dashboard").strip().lower() or "dashboard",
                "historySnippet": hist,
            })
            unseen_added += 1

    if fresh:
        shutil.rmtree(REPORTS_DIR / f"{cycle_name}_triage", ignore_errors=True)
    sdir = REPORTS_DIR / f"{cycle_name}_slices"
    sdir.mkdir(parents=True, exist_ok=True)
    for old_f in sdir.glob("slice_*.json"):
        old_f.unlink(missing_ok=True)

    k_slices = max(1, num_slices)
    sz = max(1, (len(combined) + k_slices - 1) // k_slices)
    for k in range(k_slices):
        chunk = combined[k * sz : (k + 1) * sz]
        if chunk:
            (sdir / f"slice_{k:02d}.json").write_text(json.dumps(chunk, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {
        "cycle": cycle_name,
        "expectedTrainCount": len(train_rows),
        "expectedHoldoutCount": len(holdout_rows),
        "expectedUnseenCount": unseen_added,
        "expectedTotalCount": len(combined),
        "slices": k_slices,
        "trainBackup": str(TRAIN_V31_BACKUP_PATH),
        "holdoutBackup": str(HOLDOUT_V31_BACKUP_PATH),
    }
    (REPORTS_DIR / f"{cycle_name}_relabel_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


def cmd_commit_relabel(input_path: Path, cycle_name: str, require_onnx: bool, holdout_ratio: float) -> None:
    """Cam kết relabel v3.3 không rò rỉ train<->holdout, bảo toàn 100% số dòng và kiểm ONNX E5."""
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    valid_tools, valid_domains = set(contract["tools"].keys()), set(contract["domains"])
    valid_modes, valid_zones = set(contract["modes"].keys()), set(contract["lecturerZones"].keys())

    candidates = _read_jsonl(input_path)
    if not candidates:
        raise RuntimeError(f"Input adjudicated file rong: {input_path}")

    existing_disputed = _read_jsonl(DISPUTED_PATH)
    new_train: List[Dict[str, Any]] = []
    new_holdout: List[Dict[str, Any]] = []
    added_disputed: List[Dict[str, Any]] = []
    seen_train_ids: set[str] = set()
    seen_holdout_ids: set[str] = set()
    seen_holdout_norms: set[str] = set()
    seen_train_norms: set[str] = set()
    orig_split_map: Dict[str, str] = {}

    # Pass 1: giữ ưu tiên holdout để đảm bảo không bao giờ mất/rò rỉ holdout sang train
    ordered = sorted(candidates, key=lambda r: 0 if str(r.get("origSplit") or "").lower() == "holdout" else (1 if str(r.get("origSplit") or "").lower() == "train" else 2))
    for row in ordered:
        orig_split = str(row.get("origSplit") or "").strip().lower()
        rec, errs = _validate_v33_record({**row, "cycle": row.get("origCycle") or cycle_name}, contract, valid_tools, valid_domains, valid_modes, valid_zones)
        orig_split_map[rec["id"]] = orig_split
        if orig_split not in ("train", "holdout", ""):
            errs.append(f"invalid_origSplit={orig_split}")
        if errs:
            added_disputed.append({**rec, "origSplit": orig_split, "validationIssues": errs})
            continue

        nq = _norm_q(rec["query"])
        target_split = orig_split
        if not target_split:
            bucket = int(hashlib.md5(rec["id"].encode("utf-8")).hexdigest()[:4], 16) % 100
            target_split = "holdout" if bucket < int(round(holdout_ratio * 100)) else "train"

        if target_split == "holdout":
            if rec["id"] in seen_train_ids or nq in seen_train_norms:
                added_disputed.append({**rec, "origSplit": orig_split, "verdict": "DISPUTED", "validationIssues": ["cross_split_collision_unseen"]})
                continue
            if rec["id"] in seen_holdout_ids or nq in seen_holdout_norms:
                added_disputed.append({**rec, "origSplit": orig_split, "verdict": "DISPUTED", "validationIssues": ["duplicate_within_holdout"]})
                continue
            seen_holdout_ids.add(rec["id"])
            seen_holdout_norms.add(nq)
            new_holdout.append(rec)
        else:
            if rec["id"] in seen_holdout_ids or nq in seen_holdout_norms:
                added_disputed.append({**rec, "origSplit": orig_split, "verdict": "DISPUTED", "validationIssues": ["cross_split_norm_leakage_into_holdout"]})
                continue
            if rec["id"] in seen_train_ids or nq in seen_train_norms:
                added_disputed.append({**rec, "origSplit": orig_split, "verdict": "DISPUTED", "validationIssues": ["duplicate_within_train"]})
                continue
            seen_train_ids.add(rec["id"])
            seen_train_norms.add(nq)
            new_train.append(rec)

    cross_onnx_moved = 0
    onnx_consistency_flagged = 0
    all_committed = new_holdout + new_train
    vecs_all: List[List[float]] = []
    if all_committed:
        for start in range(0, len(all_committed), 64):
            chunk = _embed_via_rag([x["query"] for x in all_committed[start : start + 64]])
            if chunk is None:
                if require_onnx:
                    raise RuntimeError("ONNX embed service khong kha dung trong khi --require-onnx duoc bat.")
                vecs_all = []
                break
            vecs_all.extend(chunk)

    if vecs_all and len(vecs_all) == len(all_committed):
        h_count = len(new_holdout)
        h_vecs = vecs_all[:h_count]
        t_vecs = vecs_all[h_count:]
        sim_th = _compute_sim_matrix(t_vecs, h_vecs) if (t_vecs and h_vecs) else None
        sim_tt = _compute_sim_matrix(t_vecs, t_vecs) if t_vecs else None
        filtered_train: List[Dict[str, Any]] = []
        accepted_t_idxs: List[int] = []
        accepted_t_set: set[int] = set()
        for idx, t_item in enumerate(new_train):
            leak_reason = None
            inconsistency_reason = None
            t_has_hist = bool(t_item.get("historySnippet"))
            if sim_th is not None:
                for hj in _high_sim_indices(sim_th[idx], 0.94):
                    h_item = new_holdout[hj]
                    if t_has_hist != bool(h_item.get("historySnippet")):
                        continue
                    sim = float(sim_th[idx][hj])
                    if t_item["mode"] == h_item["mode"] and set(t_item["tools"]) == set(h_item["tools"]):
                        if sim >= 0.945:
                            leak_reason = f"cross_split_onnx_leakage(sim={sim:.3f} vs holdout '{h_item['id']}')"
                            break
                    elif set(t_item["domains"]) == set(h_item["domains"]) and t_item["mode"] == h_item["mode"] and set(t_item["tools"]) != set(h_item["tools"]):
                        inconsistency_reason = f"onnx_label_inconsistency_vs_holdout(sim={sim:.3f} vs '{h_item['id']}')"
                        break
            if leak_reason:
                cross_onnx_moved += 1
                added_disputed.append({**t_item, "origSplit": orig_split_map.get(t_item["id"], ""), "verdict": "DISPUTED", "validationIssues": [leak_reason]})
                continue
            if inconsistency_reason:
                onnx_consistency_flagged += 1
                added_disputed.append({**t_item, "origSplit": orig_split_map.get(t_item["id"], ""), "verdict": "DISPUTED", "validationIssues": [inconsistency_reason]})
                continue
            if sim_tt is not None and accepted_t_idxs:
                for pj in _high_sim_indices(sim_tt[idx], 0.94):
                    if pj not in accepted_t_set:
                        continue
                    prev_item = new_train[pj]
                    if t_has_hist != bool(prev_item.get("historySnippet")):
                        continue
                    sim = float(sim_tt[idx][pj])
                    if set(t_item["domains"]) == set(prev_item["domains"]) and t_item["mode"] == prev_item["mode"] and set(t_item["tools"]) != set(prev_item["tools"]):
                        onnx_consistency_flagged += 1
                        added_disputed.append({
                            **t_item,
                            "origSplit": orig_split_map.get(t_item["id"], ""),
                            "verdict": "DISPUTED",
                            "validationIssues": [f"onnx_label_inconsistency(sim={sim:.3f} vs '{prev_item['id']}')"],
                        })
                        leak_reason = "consistency"
                        break
            if leak_reason:
                continue
            accepted_t_idxs.append(idx)
            accepted_t_set.add(idx)
            filtered_train.append(t_item)
        new_train = filtered_train

    assert len(new_train) + len(new_holdout) + len(added_disputed) == len(candidates), "Conservation check failed!"
    train_ids = {x["id"] for x in new_train}
    holdout_ids = {x["id"] for x in new_holdout}
    assert train_ids.isdisjoint(holdout_ids), "Train/Holdout ID overlap detected!"
    assert {_norm_q(x["query"]) for x in new_train}.isdisjoint({_norm_q(x["query"]) for x in new_holdout}), "Train/Holdout query overlap detected!"

    seen_disp_ids = {str(x.get("id") or "") for x in existing_disputed}
    merged_disputed = list(existing_disputed)
    for x in added_disputed:
        xid = str(x.get("id") or "")
        if xid and xid in seen_disp_ids:
            continue
        if xid:
            seen_disp_ids.add(xid)
        merged_disputed.append(x)

    _write_jsonl_atomic(TRAIN_GOLD_PATH, new_train)
    _write_jsonl_atomic(HOLDOUT_TEST_PATH, new_holdout)
    _write_jsonl_atomic(DISPUTED_PATH, merged_disputed)

    committed = new_train + new_holdout
    tool_cnt = Counter(t for x in committed for t in x["tools"])
    stats = {
        "cycle": cycle_name,
        "conservation": {
            "candidatesInput": len(candidates),
            "committedTrain": len(new_train),
            "committedHoldout": len(new_holdout),
            "movedToDisputed": len(added_disputed),
            "sumMatchesInput": len(new_train) + len(new_holdout) + len(added_disputed) == len(candidates),
        },
        "totalPerSplit": {"train": len(new_train), "holdout": len(new_holdout), "disputedAdded": len(added_disputed), "disputedTotal": len(merged_disputed)},
        "crossSplitLeakageMoved": cross_onnx_moved,
        "onnxConsistencyFlagged": onnx_consistency_flagged,
        "modeDistribution": dict(Counter(x["mode"] for x in committed)),
        "domainDistribution": dict(Counter(d for x in committed for d in x["domains"])),
        "toolDistribution": dict(tool_cnt.most_common()),
        "screenDistribution": dict(Counter(x["currentScreen"] for x in committed)),
        "missingTools": sorted(valid_tools - set(tool_cnt.keys())),
    }
    (REPORTS_DIR / f"{cycle_name}_commit_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


def _is_repair_candidate_gold(row: Dict[str, Any]) -> bool:
    tools = [str(t).strip() for t in (row.get("tools") or []) if str(t).strip()]
    doms = [str(d).strip() for d in (row.get("domains") or []) if str(d).strip()]
    hist = str(row.get("historySnippet") or "").strip()
    if bool(row.get("needsHistory")) and not hist:
        return True
    if tools == ["ui.openView"] and len(doms) >= 3:
        return True
    if set(tools).issubset({"billing.read", "account.manage"}) and "billing_support" in doms and "general" in doms and len(doms) >= 2:
        return True
    if tools == ["doc.list"] and "general" in doms:
        return True
    return False


_RECOVERABLE_ISSUE_PREFIXES: Tuple[str, ...] = (
    "rejected_unrealistic",
    "action_command_missing_tools",
    "readonly_qa_missing_tools",
    "needs_history_missing_snippet",
    "domain_drift_general",
    "redundant_general_drift",
    "ui_openview_domain_sprawl",
    "tool doc.searchRag requires",
)
_UNRECOVERABLE_ISSUE_PREFIXES: Tuple[str, ...] = (
    "cross_split_",
    "onnx_label_inconsistency",
    "duplicate_within_",
)


def _is_recoverable_disputed_row(row: Dict[str, Any], source_cycle: str) -> bool:
    if source_cycle and str(row.get("cycle") or "") != source_cycle:
        return False
    if not source_cycle and "origSplit" not in row:
        return False
    issues = [str(x) for x in (row.get("validationIssues") or [])]
    if not issues:
        return False
    if any(iss.startswith(_UNRECOVERABLE_ISSUE_PREFIXES) for iss in issues):
        return False
    return all(any(iss.startswith(p) for p in _RECOVERABLE_ISSUE_PREFIXES) for iss in issues)


def cmd_prepare_audit_repair(cycle_name: str, num_slices: int, fresh: bool, source_cycle: str = "") -> None:
    """Gom nhóm mẫu biên từ train/holdout/disputed cần hậu kiểm & sửa lỗi nhẹ mà không chạy lại toàn bộ 4.4k dòng."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    train_rows = _read_jsonl(TRAIN_GOLD_PATH)
    holdout_rows = _read_jsonl(HOLDOUT_TEST_PATH)
    disputed_rows = _read_jsonl(DISPUTED_PATH)

    repair_items: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    counts = {"fromTrain": 0, "fromHoldout": 0, "fromDisputed": 0}

    for split_name, key_name, rows in (("train", "fromTrain", train_rows), ("holdout", "fromHoldout", holdout_rows)):
        for r in rows:
            if not _is_repair_candidate_gold(r):
                continue
            rid = str(r.get("id") or "")
            if not rid or rid in seen_ids:
                continue
            seen_ids.add(rid)
            counts[key_name] += 1
            repair_items.append({
                "id": rid,
                "origId": rid,
                "origSplit": split_name,
                "origSource": str(r.get("source") or ""),
                "origCycle": str(r.get("cycle") or ""),
                "repairOrigin": split_name,
                "source": str(r.get("source") or "repair"),
                "query": re.sub(r"\s+", " ", str(r.get("query") or "")).strip(),
                "currentScreen": str(r.get("currentScreen") or "dashboard").strip().lower() or "dashboard",
                "historySnippet": str(r.get("historySnippet") or "").strip(),
            })

    for r in disputed_rows:
        if not _is_recoverable_disputed_row(r, source_cycle):
            continue
        rid = str(r.get("id") or "")
        if not rid or rid in seen_ids:
            continue
        seen_ids.add(rid)
        counts["fromDisputed"] += 1
        repair_items.append({
            "id": rid,
            "origId": rid,
            "origSplit": str(r.get("origSplit") or "").strip().lower(),
            "origSource": str(r.get("source") or ""),
            "origCycle": str(r.get("cycle") or ""),
            "repairOrigin": "disputed",
            "source": str(r.get("source") or "repair"),
            "query": re.sub(r"\s+", " ", str(r.get("query") or "")).strip(),
            "currentScreen": str(r.get("currentScreen") or "dashboard").strip().lower() or "dashboard",
            "historySnippet": str(r.get("historySnippet") or "").strip(),
        })

    if fresh:
        shutil.rmtree(REPORTS_DIR / f"{cycle_name}_triage", ignore_errors=True)
    sdir = REPORTS_DIR / f"{cycle_name}_slices"
    sdir.mkdir(parents=True, exist_ok=True)
    for old_f in sdir.glob("slice_*.json"):
        old_f.unlink(missing_ok=True)

    k_slices = max(1, num_slices)
    sz = max(1, (len(repair_items) + k_slices - 1) // k_slices) if repair_items else 1
    for k in range(k_slices):
        chunk = repair_items[k * sz : (k + 1) * sz]
        if chunk:
            (sdir / f"slice_{k:02d}.json").write_text(json.dumps(chunk, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {"cycle": cycle_name, "totalRepairCandidates": len(repair_items), **counts, "slicesDir": str(sdir)}
    (REPORTS_DIR / f"{cycle_name}_repair_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


def cmd_commit_repair(input_path: Path, cycle_name: str, require_onnx: bool, holdout_ratio: float) -> None:
    """Áp dụng bản sửa từ `prepare-audit-repair` vào đúng split gốc trong train/holdout/disputed với kiểm ONNX & bảo toàn 100%."""
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    valid_tools, valid_domains = set(contract["tools"].keys()), set(contract["domains"])
    valid_modes, valid_zones = set(contract["modes"].keys()), set(contract["lecturerZones"].keys())

    repaired_rows = _read_jsonl(input_path)
    if not repaired_rows:
        raise RuntimeError(f"Input repair adjudicated file rong: {input_path}")

    old_train = _read_jsonl(TRAIN_GOLD_PATH)
    old_holdout = _read_jsonl(HOLDOUT_TEST_PATH)
    old_disputed = _read_jsonl(DISPUTED_PATH)

    rep_by_id = {str(r.get("origId") or r.get("id") or ""): r for r in repaired_rows if str(r.get("origId") or r.get("id") or "")}
    updated_train, updated_holdout, updated_disputed = [], [], []
    promoted_from_disputed = demoted_to_disputed = updated_in_place = 0

    for split_name, rows, target_list in (("train", old_train, updated_train), ("holdout", old_holdout, updated_holdout)):
        for r in rows:
            rid = str(r.get("id") or "")
            rep = rep_by_id.pop(rid, None)
            if rep is None:
                target_list.append(r)
                continue
            rec, errs = _validate_v33_record({**rep, "cycle": r.get("cycle") or cycle_name}, contract, valid_tools, valid_domains, valid_modes, valid_zones)
            if errs:
                demoted_to_disputed += 1
                updated_disputed.append({**rec, "origSplit": split_name, "verdict": "DISPUTED", "validationIssues": errs})
            else:
                updated_in_place += 1
                target_list.append(rec)

    seen_t_norms = {_norm_q(x["query"]) for x in updated_train}
    seen_h_norms = {_norm_q(x["query"]) for x in updated_holdout}
    for r in old_disputed:
        rid = str(r.get("id") or "")
        rep = rep_by_id.pop(rid, None)
        if rep is None:
            updated_disputed.append(r)
            continue
        orig_split = str(rep.get("origSplit") or r.get("origSplit") or "").strip().lower()
        rec, errs = _validate_v33_record({**rep, "cycle": r.get("cycle") or cycle_name}, contract, valid_tools, valid_domains, valid_modes, valid_zones)
        if errs:
            updated_disputed.append({**rec, "origSplit": orig_split, "verdict": "DISPUTED", "validationIssues": errs})
            continue
        nq = _norm_q(rec["query"])
        target_split = orig_split or ("holdout" if (int(hashlib.md5(rec["id"].encode("utf-8")).hexdigest()[:4], 16) % 100) < int(round(holdout_ratio * 100)) else "train")
        if target_split == "holdout":
            if nq in seen_t_norms or nq in seen_h_norms:
                updated_disputed.append({**rec, "origSplit": orig_split, "verdict": "DISPUTED", "validationIssues": ["repair_cross_or_dup_collision"]})
            else:
                seen_h_norms.add(nq)
                updated_holdout.append(rec)
                promoted_from_disputed += 1
        else:
            if nq in seen_h_norms or nq in seen_t_norms:
                updated_disputed.append({**rec, "origSplit": orig_split, "verdict": "DISPUTED", "validationIssues": ["repair_cross_or_dup_collision"]})
            else:
                seen_t_norms.add(nq)
                updated_train.append(rec)
                promoted_from_disputed += 1

    if require_onnx and (updated_holdout or updated_train):
        all_c = updated_holdout + updated_train
        vecs: List[List[float]] = []
        for s in range(0, len(all_c), 64):
            ch = _embed_via_rag([x["query"] for x in all_c[s : s + 64]])
            if ch is None:
                raise RuntimeError("ONNX embed service khong kha dung trong khi --require-onnx duoc bat.")
            vecs.extend(ch)
        h_n = len(updated_holdout)
        sim_th = _compute_sim_matrix(vecs[h_n:], vecs[:h_n]) if (h_n and len(vecs) > h_n) else None
        if sim_th is not None:
            clean_train: List[Dict[str, Any]] = []
            for idx, ti in enumerate(updated_train):
                leak = None
                for hj in _high_sim_indices(sim_th[idx], 0.945):
                    hi = updated_holdout[hj]
                    if bool(ti.get("historySnippet")) == bool(hi.get("historySnippet")) and ti["mode"] == hi["mode"] and set(ti["tools"]) == set(hi["tools"]):
                        leak = f"cross_split_onnx_leakage(sim={float(sim_th[idx][hj]):.3f} vs holdout '{hi['id']}')"
                        break
                if leak:
                    demoted_to_disputed += 1
                    updated_disputed.append({**ti, "origSplit": "train", "verdict": "DISPUTED", "validationIssues": [leak]})
                else:
                    clean_train.append(ti)
            updated_train = clean_train

    assert len(updated_train) + len(updated_holdout) + len(updated_disputed) == len(old_train) + len(old_holdout) + len(old_disputed), "Repair conservation failed!"
    assert {_norm_q(x["query"]) for x in updated_train}.isdisjoint({_norm_q(x["query"]) for x in updated_holdout}), "Train/Holdout overlap after repair!"

    _write_jsonl_atomic(TRAIN_GOLD_PATH, updated_train)
    _write_jsonl_atomic(HOLDOUT_TEST_PATH, updated_holdout)
    _write_jsonl_atomic(DISPUTED_PATH, updated_disputed)
    stats = {
        "cycle": cycle_name,
        "updatedInPlace": updated_in_place,
        "promotedFromDisputed": promoted_from_disputed,
        "demotedToDisputed": demoted_to_disputed,
        "totals": {"train": len(updated_train), "holdout": len(updated_holdout), "disputed": len(updated_disputed)},
    }
    (REPORTS_DIR / f"{cycle_name}_repair_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


def cmd_sanitize_gold(require_onnx: bool) -> None:
    """Quét làm sạch train_gold + holdout_test: loại nhiễu hệ thống, nắn action_command toàn read-only -> readonly_qa, kiểm ONNX."""
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    old_train = _read_jsonl(TRAIN_GOLD_PATH)
    old_holdout = _read_jsonl(HOLDOUT_TEST_PATH)
    old_disputed = _read_jsonl(DISPUTED_PATH)

    new_train: List[Dict[str, Any]] = []
    new_holdout: List[Dict[str, Any]] = []
    moved_disputed: List[Dict[str, Any]] = []
    noise_moved = fixed_ro_mode = cross_onnx_moved = onnx_consistency_flagged = 0

    for split_name, rows, dst in (("train", old_train, new_train), ("holdout", old_holdout, new_holdout)):
        for r in rows:
            q = re.sub(r"\s+", " ", str(r.get("query") or "")).strip()
            if not q or any(pat.search(q) for pat in SYSTEM_NOISE_PATTERNS):
                noise_moved += 1
                moved_disputed.append({**r, "origSplit": split_name, "verdict": "REJECT_UNREALISTIC", "validationIssues": ["sanitized_system_noise"]})
                continue
            tools = [str(t).strip() for t in (r.get("tools") or []) if str(t).strip()]
            if r.get("mode") == "action_command" and tools and all(bool(contract["tools"].get(t, {}).get("readOnly")) for t in tools):
                fixed_ro_mode += 1
                prev_sum = str(r.get("debateSummary") or "").strip()
                r = {**r, "mode": "readonly_qa", "debateSummary": f"{prev_sum} | Sanitized[ro_mode]".strip(" |")}
            dst.append(r)

    all_c = new_holdout + new_train
    vecs_all: List[List[float]] = []
    if all_c:
        for s in range(0, len(all_c), 64):
            ch = _embed_via_rag([x["query"] for x in all_c[s : s + 64]])
            if ch is None:
                if require_onnx:
                    raise RuntimeError("ONNX embed service khong kha dung trong khi --require-onnx duoc bat.")
                vecs_all = []
                break
            vecs_all.extend(ch)

    if vecs_all and len(vecs_all) == len(all_c):
        h_n = len(new_holdout)
        h_vecs, t_vecs = vecs_all[:h_n], vecs_all[h_n:]
        sim_th = _compute_sim_matrix(t_vecs, h_vecs) if (t_vecs and h_vecs) else None
        sim_tt = _compute_sim_matrix(t_vecs, t_vecs) if t_vecs else None
        filtered_train: List[Dict[str, Any]] = []
        accepted_set: set[int] = set()
        for idx, t_item in enumerate(new_train):
            t_hist = bool(t_item.get("historySnippet"))
            bad_issue = None
            if sim_th is not None:
                for hj in _high_sim_indices(sim_th[idx], 0.94):
                    h_item = new_holdout[hj]
                    if t_hist != bool(h_item.get("historySnippet")):
                        continue
                    sim = float(sim_th[idx][hj])
                    if t_item["mode"] == h_item["mode"] and set(t_item["tools"]) == set(h_item["tools"]):
                        if sim >= 0.945:
                            cross_onnx_moved += 1
                            bad_issue = f"cross_split_onnx_leakage(sim={sim:.3f} vs holdout '{h_item['id']}')"
                            break
                    elif set(t_item["domains"]) == set(h_item["domains"]) and t_item["mode"] == h_item["mode"] and set(t_item["tools"]) != set(h_item["tools"]):
                        onnx_consistency_flagged += 1
                        bad_issue = f"onnx_label_inconsistency_vs_holdout(sim={sim:.3f} vs '{h_item['id']}')"
                        break
            if not bad_issue and sim_tt is not None and accepted_set:
                for pj in _high_sim_indices(sim_tt[idx], 0.94):
                    if pj not in accepted_set:
                        continue
                    prev_item = new_train[pj]
                    if t_hist != bool(prev_item.get("historySnippet")):
                        continue
                    sim = float(sim_tt[idx][pj])
                    if set(t_item["domains"]) == set(prev_item["domains"]) and t_item["mode"] == prev_item["mode"] and set(t_item["tools"]) != set(prev_item["tools"]):
                        onnx_consistency_flagged += 1
                        bad_issue = f"onnx_label_inconsistency(sim={sim:.3f} vs '{prev_item['id']}')"
                        break
            if bad_issue:
                moved_disputed.append({**t_item, "origSplit": "train", "verdict": "DISPUTED", "validationIssues": [bad_issue]})
                continue
            accepted_set.add(idx)
            filtered_train.append(t_item)
        new_train = filtered_train

    assert len(new_train) + len(new_holdout) + len(moved_disputed) == len(old_train) + len(old_holdout), "Sanitize conservation failed!"
    assert {x["id"] for x in new_train}.isdisjoint({x["id"] for x in new_holdout}), "Train/Holdout ID overlap!"
    assert {_norm_q(x["query"]) for x in new_train}.isdisjoint({_norm_q(x["query"]) for x in new_holdout}), "Train/Holdout query overlap!"

    seen_disp_ids = {str(x.get("id") or "") for x in old_disputed}
    merged_disputed = list(old_disputed)
    for x in moved_disputed:
        xid = str(x.get("id") or "")
        if xid and xid in seen_disp_ids:
            continue
        if xid:
            seen_disp_ids.add(xid)
        merged_disputed.append(x)

    _write_jsonl_atomic(TRAIN_GOLD_PATH, new_train)
    _write_jsonl_atomic(HOLDOUT_TEST_PATH, new_holdout)
    _write_jsonl_atomic(DISPUTED_PATH, merged_disputed)
    stats = {
        "noiseMoved": noise_moved,
        "fixedReadonlyMode": fixed_ro_mode,
        "crossSplitOnnxMoved": cross_onnx_moved,
        "onnxConsistencyFlagged": onnx_consistency_flagged,
        "totals": {"train": len(new_train), "holdout": len(new_holdout), "disputed": len(merged_disputed)},
    }
    (REPORTS_DIR / "sanitize_gold_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


def cmd_prepare_next_cycle(cycle_name: str, db_limit: int, sim_count: int, seed: int, num_slices: int) -> None:
    unseen_db: List[Dict[str, Any]] = []
    if db_limit > 0:
        db_pool = _read_jsonl(REPORTS_DIR / "db_unique_pool.jsonl")
        processed_norms = _read_jsonl_existing_norms()
        for adj_file in REPORTS_DIR.glob("*_adjudicated.jsonl"):
            for r in _read_jsonl(adj_file):
                processed_norms.add(_norm_q(r.get("query") or ""))

        for row in db_pool:
            q = str(row.get("query") or "").strip()
            if not q or _norm_q(q) in processed_norms or (len(q.split()) <= 2 and not str(row.get("historySnippet") or "").strip()):
                continue
            unseen_db.append(row)
            if len(unseen_db) >= db_limit:
                break

    from quanta_router_pool_triage import run_parallel_blind_sim

    sim_rows = run_parallel_blind_sim(
        keys=_load_gemini_keys(), personas=BLIND_PERSONAS, priority_hints=_build_underrepresented_blind_hints(),
        seen_q=_read_jsonl_existing_norms(), forbidden_re=FORBIDDEN_TECH_LEAK_RE, contextless_re=CONTEXTLESS_ACK_RE,
        norm_fn=_norm_q, qid_fn=_qid, reports_dir=REPORTS_DIR, count=sim_count, seed=seed,
        output_name=f"{cycle_name}_blind_sim.jsonl",
    )
    combined: List[Dict[str, Any]] = []
    for i in range(max(len(unseen_db), len(sim_rows))):
        if i < len(unseen_db):
            combined.append(unseen_db[i])
        if i < len(sim_rows):
            combined.append(sim_rows[i])

    sdir = REPORTS_DIR / f"{cycle_name}_slices"
    sdir.mkdir(parents=True, exist_ok=True)
    for old_f in sdir.glob("slice_*.json"):
        old_f.unlink(missing_ok=True)
    k_slices = max(1, num_slices)
    sz = max(1, (len(combined) + k_slices - 1) // k_slices)
    for k in range(k_slices):
        chunk = combined[k * sz : (k + 1) * sz]
        if chunk:
            (sdir / f"slice_{k:02d}.json").write_text(json.dumps(chunk, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Prepared {cycle_name}: {len(unseen_db)} unseen DB + {len(sim_rows)} targeted Blind Sim = {len(combined)} items across {k_slices} slices -> {sdir}")


def _call_triage_fn_with_fresh(fn: Any, *, fresh: bool, ckpt_dirs: List[Path], **kwargs: Any) -> Any:
    if "fresh" in inspect.signature(fn).parameters:
        kwargs["fresh"] = fresh
    elif fresh:
        for d in ckpt_dirs:
            shutil.rmtree(d, ignore_errors=True)
    return fn(**kwargs)


def main() -> None:
    parser = argparse.ArgumentParser(description="Quanta Router Gold Dataset Pipeline (v3.3)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-contract")

    p_db = sub.add_parser("extract-db")
    p_db.add_argument("--limit", type=int, default=500)
    p_db.add_argument("--pg-container", default="quizgen-postgres")
    p_db.add_argument("--db-url", default="")
    p_db.add_argument("--from-jsonl", default="")
    p_db.add_argument("--include-copilot-messages", dest="include_copilot_messages", action="store_true", default=True)
    p_db.add_argument("--no-include-copilot-messages", dest="include_copilot_messages", action="store_false")
    p_db.add_argument("--no-mask-pii", action="store_true", default=False)

    p_sim = sub.add_parser("generate-blind-sim")
    p_sim.add_argument("--count", type=int, default=120)
    p_sim.add_argument("--seed", type=int, default=1)

    p_prep = sub.add_parser("prepare-next-cycle")
    p_prep.add_argument("--cycle", required=True)
    p_prep.add_argument("--db-limit", type=int, default=110)
    p_prep.add_argument("--sim-count", type=int, default=340)
    p_prep.add_argument("--seed", type=int, default=3)
    p_prep.add_argument("--slices", type=int, default=6)

    p_rel = sub.add_parser("prepare-relabel")
    p_rel.add_argument("--cycle", required=True)
    p_rel.add_argument("--include-unseen-db", action="store_true", default=False)
    p_rel.add_argument("--slices", type=int, default=8)
    p_rel.add_argument("--fresh", action="store_true", default=False)

    p_pool = sub.add_parser("pool-debate-triage")
    p_pool.add_argument("--cycle", required=True)
    p_pool.add_argument("--batch-size", type=int, default=32)
    p_pool.add_argument("--fresh", action="store_true", default=False)

    p_adj = sub.add_parser("roundtable-adjudicate")
    p_adj.add_argument("--cycle", required=True)
    p_adj.add_argument("--fresh", action="store_true", default=False)

    p_post = sub.add_parser("post-audit")
    p_post.add_argument("--batch-size", type=int, default=24)

    p_val = sub.add_parser("validate-merge")
    p_val.add_argument("--input", required=True)
    p_val.add_argument("--cycle", required=True)
    p_val.add_argument("--holdout-ratio", type=float, default=0.12)

    p_com = sub.add_parser("commit-relabel")
    p_com.add_argument("--input", required=True)
    p_com.add_argument("--cycle", required=True)
    p_com.add_argument("--require-onnx", action="store_true", default=False)
    p_com.add_argument("--holdout-ratio", type=float, default=0.12)

    p_prep_rep = sub.add_parser("prepare-audit-repair")
    p_prep_rep.add_argument("--cycle", required=True)
    p_prep_rep.add_argument("--slices", type=int, default=6)
    p_prep_rep.add_argument("--fresh", action="store_true", default=False)
    p_prep_rep.add_argument("--source-cycle", default="")

    p_com_rep = sub.add_parser("commit-repair")
    p_com_rep.add_argument("--input", required=True)
    p_com_rep.add_argument("--cycle", required=True)
    p_com_rep.add_argument("--require-onnx", action="store_true", default=False)
    p_com_rep.add_argument("--holdout-ratio", type=float, default=0.12)

    p_san = sub.add_parser("sanitize-gold")
    p_san.add_argument("--require-onnx", action="store_true", default=False)

    args = parser.parse_args()
    if args.cmd == "init-contract":
        cmd_init_contract()
    elif args.cmd == "extract-db":
        cmd_extract_db(
            args.limit,
            pg_container=args.pg_container,
            db_url=args.db_url,
            from_jsonl=args.from_jsonl,
            include_copilot_messages=args.include_copilot_messages,
            mask_pii=not args.no_mask_pii,
        )
    elif args.cmd == "generate-blind-sim":
        cmd_generate_blind_sim(args.count, args.seed)
    elif args.cmd == "prepare-next-cycle":
        cmd_prepare_next_cycle(args.cycle, args.db_limit, args.sim_count, args.seed, args.slices)
    elif args.cmd == "prepare-relabel":
        cmd_prepare_relabel(args.cycle, args.include_unseen_db, args.slices, args.fresh)
    elif args.cmd == "pool-debate-triage":
        from quanta_router_pool_triage import run_pool_debate_triage
        _call_triage_fn_with_fresh(
            run_pool_debate_triage,
            fresh=args.fresh,
            ckpt_dirs=[REPORTS_DIR / f"{args.cycle}_triage" / "checkpoints"],
            keys=_load_gemini_keys(),
            contract_path=CONTRACT_PATH,
            dataset_dir=DATASET_DIR,
            reports_dir=REPORTS_DIR,
            cycle_name=args.cycle,
            batch_size=args.batch_size,
        )
    elif args.cmd == "roundtable-adjudicate":
        from quanta_router_pool_triage import run_pool_roundtable_adjudication
        tdir = REPORTS_DIR / f"{args.cycle}_triage"
        _call_triage_fn_with_fresh(
            run_pool_roundtable_adjudication,
            fresh=args.fresh,
            ckpt_dirs=[tdir / "audit_checkpoints", tdir / "judge_checkpoints"],
            keys=_load_gemini_keys(),
            contract_path=CONTRACT_PATH,
            dataset_dir=DATASET_DIR,
            reports_dir=REPORTS_DIR,
            cycle_name=args.cycle,
        )
    elif args.cmd == "post-audit":
        from quanta_router_pool_triage import run_post_audit_cleanup
        run_post_audit_cleanup(
            keys=_load_gemini_keys(),
            contract_path=CONTRACT_PATH,
            dataset_dir=DATASET_DIR,
            reports_dir=REPORTS_DIR,
            batch_size=args.batch_size,
        )
    elif args.cmd == "validate-merge":
        cmd_validate_merge(Path(args.input), args.cycle, args.holdout_ratio)
    elif args.cmd == "commit-relabel":
        cmd_commit_relabel(Path(args.input), args.cycle, args.require_onnx, args.holdout_ratio)
    elif args.cmd == "prepare-audit-repair":
        cmd_prepare_audit_repair(args.cycle, args.slices, args.fresh, args.source_cycle)
    elif args.cmd == "commit-repair":
        cmd_commit_repair(Path(args.input), args.cycle, args.require_onnx, args.holdout_ratio)
    elif args.cmd == "sanitize-gold":
        cmd_sanitize_gold(args.require_onnx)


if __name__ == "__main__":
    main()
