# -*- coding: utf-8 -*-
"""
Layer B — Hostile Arguments Contract Suite (`tests/backend/test_quanta_v3_hostile_args.py`):
Chạy trên 6 microservice FastAPI thật + SQLite/JSON cô lập (`QuantaRealServicesHarness`, 0 Gemini call).
Với mọi tool trong `WRITE_TOOL_NAMES` và mọi action/operation/mode trong enum, thử 3 loại đầu vào xấu:
  (a) missing_params: thiếu tham số bắt buộc
  (b) wrong_domain_id: ID sai miền (vd `qg-owned` vào `studyGroup.manage`, `sgrp-999` vào `qgroup.*`)
  (c) ambiguous_name: tên nhập nhằng (>= 2 ứng viên trùng một phần)
Xác nhận:
  1. Không văng ngoại lệ chưa bắt, luôn trả dict có khóa `ok`.
  2. Khi `ok=False`: mã lỗi có trong `INTERNAL_ERR_CODE_VI_MAP` (hoặc tiền tố `HTTP_`/`SERVICE_UNAVAILABLE`),
     `sanitize_user_facing_error` không lộ mã thô, và snapshot DB/JSON KHÔNG đổi.
  3. Khi `ok=True` và `alreadyExecutedByBackend=True`: dữ liệu thật trong kho phải thay đổi (chống báo thành công giả).
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
import unittest
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = REPO_ROOT / "services" / "ai-service"
TEST_DIR = Path(__file__).resolve().parent
for p in (str(TEST_DIR), str(REPO_ROOT), str(AI_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from _quanta_real_http_harness import QuantaRealServicesHarness  # noqa: E402
from src.quanta_v3.error_catalog import INTERNAL_ERR_CODE_VI_MAP, sanitize_user_facing_error  # noqa: E402
from src.quanta_v3 import execute_v3_tool  # noqa: E402
from src.quanta_v3.tools_catalog import V3_TOOLS, WRITE_TOOL_NAMES  # noqa: E402

_RAW_CODE_RE = re.compile(r"\b(?:MISSING|INVALID|UNKNOWN|AMBIGUOUS|FORBIDDEN|UNAUTHENTICATED|USE_QGROUP|ENTITY_NOT_FOUND|HTTP|SERVICE_UNAVAILABLE)[A-Z0-9_]*\b")

_PRIMARY_ACTION_KEYS: Tuple[str, ...] = ("action", "operation", "mode", "reviewAction", "actionType")

_NO_NAME_RESOLUTION_TOOLS = frozenset({"account.manage", "payment.manage", "support.prepareTicket", "ui.openView"})
_NO_NAME_RESOLUTION_ACTIONS: Dict[str, Tuple[str, ...]] = {
    "doc.manage": ("create",),
    "forum.managePost": ("create",),
    "qgroup.group": ("create", "join", "respond_invitation"),
    "qgroup.friend": ("respond_request", "cancel_request"),
    "qgroup.sendMessage": (),
    "studyGroup.manage": ("create_group", "join_group", "join_as_lecturer", "grade_manual", "lock_attempt"),
    "exam.generate": (),
}


def _snapshot_stores(harness: QuantaRealServicesHarness) -> str:
    """Tính SHA-256 tất định cho toàn bộ file JSON và bảng SQLite trong sandbox."""
    h = hashlib.sha256()
    doc_data = harness.tmp_dir / "doc_data"
    if doc_data.is_dir():
        for jf in sorted(doc_data.rglob("*.json")):
            h.update(str(jf.relative_to(harness.tmp_dir)).encode("utf-8"))
            h.update(jf.read_bytes())
    for db_name in ("auth.db", "docs.db", "exam.db", "payment.db", "support.db", "student.db"):
        dbp = harness.tmp_dir / db_name
        if not dbp.is_file():
            continue
        conn = sqlite3.connect(str(dbp))
        try:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()]
            for tbl in tables:
                rows = conn.execute(f'SELECT * FROM "{tbl}"').fetchall()
                h.update(f"{db_name}:{tbl}:".encode("utf-8"))
                h.update(json.dumps(rows, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8"))
        finally:
            conn.close()
    return h.hexdigest()


def _iter_tool_actions(tool_name: str) -> List[Tuple[Optional[str], Optional[str]]]:
    props = getattr(V3_TOOLS[tool_name].get("schema"), "properties", None) or {}
    for key in _PRIMARY_ACTION_KEYS:
        ps = props.get(key)
        enums = list(getattr(ps, "enum", None) or []) if ps is not None else []
        if enums:
            return [(key, str(v)) for v in enums]
    return [(None, None)]


def _build_hostile_args(tool_name: str, act_key: Optional[str], act_val: Optional[str], category: str) -> Tuple[Optional[Dict[str, Any]], str]:
    base: Dict[str, Any] = {act_key: act_val} if (act_key and act_val is not None) else {}
    if category == "missing_params":
        return base, ""

    if category == "wrong_domain_id":
        if tool_name == "studyGroup.manage":
            return {**base, "groupId": "qg-owned", "targetId": "qg-owned"}, ""
        if tool_name in ("qgroup.sendMessage", "qgroup.chatManage", "qgroup.group", "qgroup.friend"):
            extra = {"message": "test"} if tool_name == "qgroup.sendMessage" else {}
            if tool_name == "qgroup.chatManage" and act_val == "mute":
                extra["muted"] = True
            elif tool_name == "qgroup.chatManage" and act_val == "pin":
                extra["pinned"] = True
            elif tool_name == "qgroup.chatManage" and act_val == "hide_chat":
                extra["hidden"] = True
            return {**base, "targetId": "sgrp-999", "groupId": "sgrp-999", **extra}, ""
        if tool_name == "doc.manage":
            return {**base, "documentId": "qg-owned"}, ""
        if tool_name == "forum.managePost":
            return {**base, "postId": "sgrp-999", "content": "test"}, ""
        if tool_name == "exam.reviewAction":
            return {**base, "examId": "qg-owned", "questionId": "sgrp-999"}, ""
        if tool_name == "exam.export":
            return {**base, "examId": "qg-owned", "format": "docx"}, ""
        if tool_name == "exam.generate":
            return {**base, "bookId": "qg-owned", "questionCount": 5}, ""
        if tool_name == "support.prepareTicket":
            return {**base, "ticket_id": "qg-owned", "message": "test", "status": "OPEN", "rating": 3}, ""
        if tool_name == "payment.manage":
            return {**base, "order_id": "qg-owned", "plan_code": "INVALID_PLAN_XYZ", "code": "NO_SUCH_VOUCHER"}, ""
        if tool_name == "account.manage":
            return None, "no_entity_id_param"
        if tool_name == "ui.openView":
            return {**base, "targetScreen": "nonexistent_screen", "targetName": "nonexistent-btn-xyz"}, ""
        return None, "unclassified_tool"

    if category == "ambiguous_name":
        if tool_name in _NO_NAME_RESOLUTION_TOOLS:
            return None, "no_name_lookup_in_tool"
        if act_val and act_val in _NO_NAME_RESOLUTION_ACTIONS.get(tool_name, ()):
            return None, "action_does_not_resolve_entity_name"
        if tool_name == "studyGroup.manage":
            return {**base, "groupName": "Cơ học"}, ""
        if tool_name == "doc.manage":
            return {**base, "documentName": "Sức bền"}, ""
        if tool_name == "qgroup.friend":
            return {**base, "targetName": "Nguyễn Văn Tân"}, ""
        if tool_name == "qgroup.sendMessage":
            return {**base, "targetName": "Nhóm", "message": "xin chào"}, ""
        if tool_name in ("qgroup.chatManage", "qgroup.group"):
            extra = {}
            if tool_name == "qgroup.chatManage" and act_val == "mute":
                extra["muted"] = True
            elif tool_name == "qgroup.chatManage" and act_val == "pin":
                extra["pinned"] = True
            elif tool_name == "qgroup.chatManage" and act_val == "hide_chat":
                extra["hidden"] = True
            return {**base, "targetName": "Nhóm", "groupName": "Nhóm", **extra}, ""
        if tool_name == "forum.managePost":
            if act_val == "create":
                return None, "action_does_not_resolve_entity_name"
            return {**base, "postId": "fp-1", "content": "Bình luận"}, ""
        if tool_name == "exam.export":
            return {**base, "examTitle": "Đề", "format": "docx"}, ""
        if tool_name == "exam.reviewAction":
            return {**base, "examTitle": "Đề"}, ""
        if tool_name == "exam.generate":
            return None, "generates_draft_only"
        return None, "unclassified_tool"

    return None, "unknown_category"


def _is_already_executed(res: Dict[str, Any]) -> bool:
    v3c = res.get("v3_command") if isinstance(res.get("v3_command"), dict) else {}
    if bool((v3c.get("params") or {}).get("alreadyExecutedByBackend")):
        return True
    act = res.get("action") if isinstance(res.get("action"), dict) else {}
    adata = act.get("data") if isinstance(act.get("data"), dict) else {}
    return bool(adata.get("alreadyExecutedByBackend"))


class TestQuantaV3HostileArgs(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.harness = QuantaRealServicesHarness().start()
        # Seed extra ambiguous fixtures into isolated temp stores
        auth_db = sys.modules["real_auth_svc.database"]
        auth_models = sys.modules["real_auth_svc.models"]
        with auth_db.SessionLocal() as db:
            db.add_all([
                auth_models.UserDB(id="usr-lec-tan1", email="tan1@uth.edu.vn", password_hash="h", full_name="Nguyễn Văn Tân", role="lecturer", university="UTH", faculty="CNTT"),
                auth_models.UserDB(id="usr-lec-tan2", email="tan2@uth.edu.vn", password_hash="h", full_name="Nguyễn Văn Tân Cơ khí", role="lecturer", university="UTH", faculty="Cơ khí"),
            ])
            db.commit()

        stu_db = cls.harness.modules["stu_db"]
        stu_models = cls.harness.modules["stu_models"]
        with stu_db.SessionLocal() as db:
            db.add(
                stu_models.StudyGroupDB(
                    id="sg-amb-2", lecturer_id="usr-lec-001", lecturer_email="gv1@uth.edu.vn",
                    lecturer_name="TS. Hồ Anh Vũ", name="Lớp Cơ học nâng cao", subject="Cơ học",
                    join_code="CH2026", join_policy="approval", is_public=True,
                )
            )
            db.commit()

        doc_db = cls.harness.modules["doc_db"]
        doc_models = cls.harness.modules["doc_models"]
        pdf_path = str(cls.harness.tmp_dir / "doc_data" / "uploads" / "doc-ready_sucben.pdf")
        with doc_db.SessionLocal() as db:
            db.add(
                doc_models.DocumentDB(
                    id="doc-amb-2", user_id="usr-lec-001", name="Giáo trình Sức bền tập 2.pdf",
                    file_path=pdf_path, file_size="100 KB", total_pages=10, chapters_count=1,
                    status="ready", progress=100, is_shared=0, sharing_scope="private",
                )
            )
            db.commit()

        sh = cls.harness.modules["doc_sh"]
        posts = json.loads(sh.FORUM_POSTS_FILE.read_text(encoding="utf-8"))
        posts[0]["comments"].append(
            {"id": "cmt-2", "authorEmail": "gv1@uth.edu.vn", "authorName": "TS. Hồ Anh Vũ", "content": "Bình luận thứ hai"}
        )
        sh.FORUM_POSTS_FILE.write_text(json.dumps(posts, ensure_ascii=False), encoding="utf-8")

        qgroups = json.loads(sh.QGROUPS_FILE.read_text(encoding="utf-8"))
        qgroups.append({
            "id": "qg-amb-2", "code": "QGRP-AMB2", "name": "Nhóm Cơ học UTH", "department": "Cơ khí",
            "ownerEmail": "gv1@uth.edu.vn", "ownerName": "TS. Hồ Anh Vũ", "joinPolicy": "approval_required",
            "members": ["gv1@uth.edu.vn"], "pendingRequests": [], "messages": [], "isDirect": False,
        })
        sh.QGROUPS_FILE.write_text(json.dumps(qgroups, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.harness.stop()

    async def test_all_write_tools_hostile_args_matrix(self) -> None:
        ctx = {
            "userId": "usr-lec-001",
            "userEmail": "gv1@uth.edu.vn",
            "userName": "TS. Hồ Anh Vũ",
            "userRole": "head_of_department",
            "currentScreen": "dashboard",
        }
        covered = 0
        skipped = 0
        skip_reasons: Counter = Counter()
        failures: List[str] = []
        false_success_suspects: List[str] = []
        ok_false_count = 0
        ok_true_be_count = 0
        ok_true_fe_count = 0

        for tool_name in sorted(WRITE_TOOL_NAMES):
            for act_key, act_val in _iter_tool_actions(tool_name):
                for category in ("missing_params", "wrong_domain_id", "ambiguous_name"):
                    args, skip_reason = _build_hostile_args(tool_name, act_key, act_val, category)
                    if args is None:
                        skipped += 1
                        skip_reasons[skip_reason] += 1
                        continue
                    covered += 1
                    label = f"{tool_name}({act_key}={act_val})[{category}]"
                    before_snap = _snapshot_stores(self.harness)
                    try:
                        res = await execute_v3_tool(tool_name, args, dict(ctx), f"hostile {label}")
                    except Exception as exc:
                        failures.append(f"{label}: UNHANDLED_EXCEPTION {type(exc).__name__}: {exc}")
                        continue
                    if not isinstance(res, dict) or "ok" not in res:
                        failures.append(f"{label}: INVALID_RETURN_TYPE {type(res).__name__}")
                        continue
                    after_snap = _snapshot_stores(self.harness)

                    if res["ok"] is False:
                        ok_false_count += 1
                        err_code = str(res.get("error") or "").strip()
                        base_code = err_code.split(":", 1)[0].strip()
                        if not err_code:
                            failures.append(f"{label}: EMPTY_ERROR_CODE")
                        elif (
                            base_code not in INTERNAL_ERR_CODE_VI_MAP
                            and not base_code.startswith("HTTP_")
                            and not base_code.startswith("SERVICE_UNAVAILABLE")
                        ):
                            failures.append(f"{label}: UNMAPPED_ERROR_CODE '{err_code}'")
                        sanitized = sanitize_user_facing_error(err_code)
                        if _RAW_CODE_RE.search(sanitized):
                            failures.append(f"{label}: RAW_ERROR_LEAK '{err_code}' -> '{sanitized}'")
                        if after_snap != before_snap:
                            failures.append(f"{label}: MUTATED_DB_ON_OK_FALSE err={err_code}")
                    else:
                        if _is_already_executed(res):
                            ok_true_be_count += 1
                            if after_snap == before_snap:
                                false_success_suspects.append(f"{label}: ok=True & alreadyExecutedByBackend=True but store unchanged!")
                        else:
                            ok_true_fe_count += 1

        print(
            f"[LAYER-B] covered={covered} skipped={skipped} total_slots={covered + skipped} "
            f"ok_false={ok_false_count} ok_true_be={ok_true_be_count} ok_true_fe={ok_true_fe_count} "
            f"skip_reasons={dict(skip_reasons)}"
        )
        if false_success_suspects:
            print(f"[LAYER-B] FALSE_SUCCESS_SUSPECTS={false_success_suspects}")
        self.assertEqual(false_success_suspects, [], f"False-success BE executions detected: {false_success_suspects}")
        self.assertEqual(failures, [], f"Hostile args contract failures ({len(failures)}):\n" + "\n".join(failures[:30]))


if __name__ == "__main__":
    unittest.main()
